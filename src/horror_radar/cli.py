"""horror-radar command line: build the catalog, collect players, query the data."""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from horror_radar import health, storage
from horror_radar.catalog import Rules, build_catalog, load_id_list
from horror_radar.http import Client
from horror_radar.sources import steam_api, steam_store, steamspy

TAG_LIST_URL = "https://api.steampowered.com/IStoreService/GetTagList/v1/"


def log(msg: str) -> None:
    print(msg, flush=True)


def _now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def _fetch_tag_names(client: Client, paths: storage.Paths) -> dict[int, str]:
    try:
        data = client.get_json(TAG_LIST_URL, params={"language": "english"})
        tags = {int(t["tagid"]): t["name"] for t in data["response"]["tags"]}
        if tags:
            return tags
    except Exception as e:  # names are cosmetic: keep the last good list
        log(f"warning: tag list unavailable ({e}); keeping data/tags.csv")
    return storage.read_tags(paths)


def cmd_catalog(args) -> int:
    paths = storage.Paths(Path(args.root))
    started = _now()
    t0 = time.monotonic()
    rules = Rules.load(paths.config / "catalog.toml")
    allow = load_id_list(paths.config / "allowlist.csv")
    deny = load_id_list(paths.config / "denylist.csv")

    with Client() as client:
        tag_names = _fetch_tag_names(client, paths)
        log("store search: Horror tag, games only")
        store_rows = list(steam_store.crawl(client, max_pages=args.max_pages, log=log))
        log(f"store search: {len(store_rows)} rows")
        try:
            spy_rows = steamspy.fetch_tags(client, rules.steamspy_tags, log=log)
            log(f"steamspy: {len(spy_rows)} games across {len(rules.steamspy_tags)} tags")
        except Exception as e:
            # SteamSpy is the cross-check, not the source: note it and carry on.
            log(f"warning: SteamSpy unavailable ({e}); building without the cross-check")
            spy_rows = []

    result = build_catalog(store_rows, spy_rows, rules, allow, deny, started.date())

    if args.max_pages:
        log(f"partial crawl: {len(result.included)} games would be included; nothing written")
        log(str(dict(result.reasons)))
        return 0

    previous_size = len(storage.read_catalog(paths.catalog))
    problem = health.catalog_shrank(len(result.included), previous_size)
    storage.append_run(
        paths,
        {
            "started_utc": started.isoformat(),
            "kind": "catalog",
            "expected": previous_size,
            "ok": len(result.included),
            "no_data": 0,
            "failed": 0 if problem is None else 1,
            "seconds": round(time.monotonic() - t0),
        },
    )
    if problem:
        log(f"ALERT: {problem}")
        return 1

    if tag_names:
        storage.write_tags(paths, tag_names)
    storage.write_catalog(paths, result, tag_names, started.date().isoformat(), rules.min_reviews)

    spy = {s.appid: s for s in spy_rows}
    storage.write_parquet(
        paths.reviews_file(started),
        "appid INTEGER, reviews_total INTEGER, reviews_pct_positive SMALLINT, "
        "steamspy_positive INTEGER, steamspy_negative INTEGER",
        [
            (
                d.appid,
                d.reviews_total,
                d.reviews_pct_positive,
                spy[d.appid].positive if d.appid in spy else None,
                spy[d.appid].negative if d.appid in spy else None,
            )
            for d in result.included
        ],
    )
    log(json.dumps(json.loads(paths.summary.read_text()), indent=2))
    return 0


def cmd_players(args) -> int:
    paths = storage.Paths(Path(args.root))
    catalog = storage.read_catalog(paths.catalog)
    appids = [int(r["appid"]) for r in catalog]
    if args.limit:
        appids = appids[: args.limit]
    started = _now()
    t0 = time.monotonic()
    gap = health.hours_since_last(storage.read_runs(paths), "players", started)
    if args.min_gap_hours and gap is not None and gap < args.min_gap_hours:
        log(f"players: last snapshot is {gap:.1f} h old, under {args.min_gap_hours} h; skipping")
        return 0
    log(f"players: {len(appids)} games, {args.workers} workers")

    with Client() as client, ThreadPoolExecutor(max_workers=args.workers) as pool:
        counts = list(pool.map(lambda a: steam_api.fetch_players(client, a), appids))

    ok = [c for c in counts if c.players is not None]
    failed = [c for c in counts if c.error and c.error.startswith(("fetch", "malformed"))]
    no_data = len(counts) - len(ok) - len(failed)

    if args.limit:
        log(
            f"players (trial, nothing written): {len(ok)} with a count, {no_data} without data, "
            f"{len(failed)} failed"
        )
        return 0

    ts = started.replace(tzinfo=None)
    storage.write_parquet(
        paths.players_file(started),
        "ts TIMESTAMP, appid INTEGER, players INTEGER",
        [(ts, c.appid, c.players) for c in counts if not (c.error or "").startswith("fetch")],
    )
    previous_ok = [int(r["ok"]) for r in storage.read_runs(paths) if r["kind"] == "players"]
    storage.append_run(
        paths,
        {
            "started_utc": started.isoformat(),
            "kind": "players",
            "expected": len(appids),
            "ok": len(ok),
            "no_data": no_data,
            "failed": len(failed),
            "seconds": round(time.monotonic() - t0),
        },
    )
    log(
        f"players: {len(ok)} with a count, {no_data} without data, {len(failed)} failed, "
        f"{sum(c.players or 0 for c in ok):,} players in total"
    )
    for c in failed[:10]:
        log(f"  failed {c.appid}: {c.error}")

    problems = health.check_counts(len(ok), len(appids), len(failed), previous_ok)
    # A long gap before this run means scheduled runs went missing: worth knowing even
    # though this run itself is fine.
    if late := health.staleness(gap):
        problems.append(f"{late} before this run")
    for p in problems:
        log(f"ALERT: {p}")
    return 1 if problems else 0


def cmd_freshness(args) -> int:
    """Fail when the players snapshots have stopped, whatever the reason."""
    paths = storage.Paths(Path(args.root))
    gap = health.hours_since_last(storage.read_runs(paths), "players", _now())
    if gap is None:
        log("ALERT: no players snapshot recorded yet")
        return 1
    if problem := health.staleness(gap, args.max_hours):
        log(f"ALERT: {problem}")
        return 1
    log(f"freshness: last players snapshot {gap:.1f} h ago")
    return 0


def connect(root: Path) -> duckdb.DuckDBPyConnection:
    """DuckDB with views over the committed files: catalog, players, reviews, runs."""
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    data = (root / "data").as_posix()
    con.execute(f"CREATE VIEW catalog AS SELECT * FROM read_csv('{data}/catalog.csv')")
    con.execute(f"CREATE VIEW runs AS SELECT * FROM read_csv('{data}/runs.csv')")
    if list((root / "data" / "players").glob("dt=*/*.parquet")):
        con.execute(
            "CREATE VIEW players AS SELECT * "
            f"FROM read_parquet('{data}/players/*/*.parquet', hive_partitioning = true)"
        )
    if list((root / "data" / "reviews").glob("*.parquet")):
        con.execute(
            "CREATE VIEW reviews AS SELECT *, "
            "CAST(regexp_extract(filename, 'dt=([0-9-]+)', 1) AS DATE) AS dt "
            f"FROM read_parquet('{data}/reviews/*.parquet', filename = true)"
        )
    return con


def cmd_query(args) -> int:
    con = connect(Path(args.root))
    con.sql(args.sql).show(max_rows=args.max_rows, max_width=200)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="horror-radar", description=__doc__)
    p.add_argument("--root", default=".", help="repository root (default: current directory)")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("catalog", help="rebuild the catalog and snapshot review counts")
    c.add_argument(
        "--max-pages", type=int, help="crawl only N pages and write nothing (for trying it out)"
    )
    c.set_defaults(func=cmd_catalog)

    pl = sub.add_parser("players", help="snapshot current players for every catalog game")
    pl.add_argument("--workers", type=int, default=8)
    pl.add_argument(
        "--limit", type=int, help="only the first N games and write nothing (for trying it out)"
    )
    pl.add_argument(
        "--min-gap-hours",
        type=float,
        help="skip when the last snapshot is more recent than this (for an hourly schedule)",
    )
    pl.set_defaults(func=cmd_players)

    fr = sub.add_parser("freshness", help="fail when the last players snapshot is too old")
    fr.add_argument("--max-hours", type=float, default=health.MAX_GAP_HOURS)
    fr.set_defaults(func=cmd_freshness)

    q = sub.add_parser("query", help="run SQL over catalog, players, reviews and runs")
    q.add_argument("sql")
    q.add_argument("--max-rows", type=int, default=40)
    q.set_defaults(func=cmd_query)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
