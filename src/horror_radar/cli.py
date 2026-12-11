"""horror-radar command line: build the catalog, collect players, query the data."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from horror_radar import health, storage
from horror_radar.catalog import Rules, build_catalog, load_id_list
from horror_radar.db import connect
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
        "steamspy_positive INTEGER, steamspy_negative INTEGER, discount SMALLINT, "
        "steamspy_ccu INTEGER",
        [
            (
                d.appid,
                d.reviews_total,
                d.reviews_pct_positive,
                spy[d.appid].positive if d.appid in spy else None,
                spy[d.appid].negative if d.appid in spy else None,
                d.discount,
                # SteamSpy's peak concurrent players the day before (no history kept there)
                spy[d.appid].ccu if d.appid in spy else None,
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


def cmd_backfill(args) -> int:
    """One-off: fetch SteamCharts history for every catalog game (cached), then write it."""
    from horror_radar.sources import steamcharts

    paths = storage.Paths(Path(args.root))
    cache = Path(args.root) / ".cache" / "steamcharts"
    cache.mkdir(parents=True, exist_ok=True)
    appids = [int(r["appid"]) for r in storage.read_catalog(paths.catalog)]
    if args.limit:
        appids = appids[: args.limit]
    todo = [a for a in appids if not (cache / f"{a}.json").exists()]
    log(f"steamcharts: {len(appids)} games, {len(appids) - len(todo)} cached, {len(todo)} to fetch")
    with Client() as client:
        for i, appid in enumerate(todo, 1):
            try:
                data = client.get_json(steamcharts.CHART_URL.format(appid=appid), accept=(200, 404))
            except Exception as e:  # keep going; a rerun retries what is missing
                log(f"  {appid}: {e}")
                continue
            (cache / f"{appid}.json").write_text(json.dumps(data if isinstance(data, list) else []))
            if i % 200 == 0:
                log(f"  steamcharts: {i}/{len(todo)}")

    now = _now().replace(tzinfo=None)
    rows = []
    for appid in appids:
        f = cache / f"{appid}.json"
        if f.exists():
            for p in steamcharts.parse_chart(json.loads(f.read_text()), now):
                rows.append((p.ts, appid, p.players, p.kind))
    out = paths.data / "backfill" / "steamcharts.parquet"
    storage.write_parquet(out, "ts TIMESTAMP, appid INTEGER, players INTEGER, kind VARCHAR", rows)
    with_data = len({r[1] for r in rows})
    log(f"steamcharts: {len(rows):,} points for {with_data} of {len(appids)} games -> {out}")
    return 0


def cmd_export_site(args) -> int:
    from horror_radar.site_export import export_site

    summary = export_site(Path(args.root), Path(args.out))
    log(
        f"site data: {summary['games']} games, {summary['snapshots']} snapshots, "
        f"{len(summary['lists']['moving'])} moving -> {args.out}"
    )
    return 0


def cmd_rising(args) -> int:
    """Games taking off against their own recent normal, with the numbers behind each."""
    from horror_radar.signal import Params, evaluate
    from horror_radar.site_export import daily_series

    con = connect(Path(args.root))
    latest = con.sql("SELECT max(ts) FROM players").fetchall()[0][0]
    p = Params(
        window=args.window,
        baseline_days=args.baseline_days,
        min_players=args.min_players,
        min_ratio=args.min_ratio,
    )
    names = dict(con.sql("SELECT appid, name FROM catalog").fetchall())
    kinds = dict(con.sql("SELECT appid, reason FROM catalog").fetchall())
    rows = []
    for appid, days in daily_series(con, latest).items():
        if appid not in names or (args.new and kinds[appid] != "new_release"):
            continue
        r = evaluate(days, p)
        if r and r.passes(p):
            rows.append((r.ratio, r.recent, appid, r))
    rows.sort(reverse=True)
    print(
        f"{len(rows)} games: mean of the last {p.window} d >= {p.min_players} players and "
        f">= x{p.min_ratio} the same weekdays in the {p.baseline_days // 7} weeks before "
        f"(latest {latest:%Y-%m-%d %H:%M} UTC)"
    )
    for i, (_, _, appid, r) in enumerate(rows[: args.top], 1):
        note = "  (little history)" if r.young else ""
        print(
            f"{i:>3}. x{r.ratio:<5.2f} {r.baseline:>8,.0f} -> {r.recent:>8,.0f}  "
            f"{names[appid]} [{appid}]{note}"
        )
    return 0


def cmd_backtest(args) -> int:
    """Replay the signal over the stored history: how many games pass each day, and whether
    the take-offs it flagged held a week later."""
    from datetime import timedelta

    from horror_radar.signal import Params, replay
    from horror_radar.site_export import SERIES_DAYS, daily_series

    con = connect(Path(args.root))
    latest = con.sql("SELECT max(ts) FROM players").fetchall()[0][0]
    names = dict(con.sql("SELECT appid, name FROM catalog").fetchall())
    p = Params(
        window=args.window,
        baseline_days=args.baseline_days,
        min_players=args.min_players,
        min_ratio=args.min_ratio,
    )
    series = {a: d for a, d in daily_series(con, latest, SERIES_DAYS).items() if a in names}
    counts, flags = replay(series, p, follow=args.follow)

    def day(i: int) -> str:
        return f"{latest - timedelta(days=SERIES_DAYS - 1 - i):%m-%d}"

    first = p.window + p.baseline_days - 1
    print(
        f"window {p.window} d vs same weekdays over {p.baseline_days // 7} wk, "
        f">= {p.min_players} players, "
        f">= x{p.min_ratio}; held = mean of the next {args.follow} d >= x{args.held} the baseline"
    )
    print(
        "games passing per day: " + ", ".join(f"{day(first + i)} {n}" for i, n in enumerate(counts))
    )
    seen = [f for f in flags if f.after is not None]
    held = [f for f in seen if f.after >= args.held * f.result.baseline]
    share = f"{len(held) / len(seen):.0%}" if seen else "n/a"
    print(
        f"{len(flags)} take-offs flagged; {len(seen)} with {args.follow} days after: "
        f"{len(held)} held ({share})"
    )
    for f in sorted(flags, key=lambda f: (f.day, -f.result.ratio)):
        if f.after is None:
            verdict = "too recent"
        else:
            verdict = (
                f"{'held' if f in held else 'faded'} (x{f.after / max(f.result.baseline, 1):.1f})"
            )
        print(
            f"  {day(f.day)}  x{f.result.ratio:<5.2f} {f.result.baseline:>7,.0f} -> "
            f"{f.result.recent:>7,.0f}  {verdict:<17} {names[f.appid]} [{f.appid}]"
        )
    return 0


def _env_key(name: str, root: Path) -> str:
    """A secret from the environment, or from a local .env file (never printed)."""
    import os

    if os.environ.get(name):
        return os.environ[name]
    env = root / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == name:
                return v.strip().strip('"').strip("'")
    return ""


def youtube_candidates(con, limit: int) -> list[tuple[int, str]]:
    """Games worth a YouTube search: those taking off first, then the most-played recent
    releases, then the most-played games overall."""
    from horror_radar.signal import Params, rank
    from horror_radar.site_export import daily_series

    latest = con.sql("SELECT max(ts) FROM players").fetchall()[0][0]
    names = dict(con.sql("SELECT appid, name FROM catalog").fetchall())
    rising = rank({a: d for a, d in daily_series(con, latest).items() if a in names}, Params())
    by_players = con.execute(
        "SELECT c.appid, c.reason FROM catalog c JOIN players p USING (appid) "
        "WHERE p.ts = ? AND p.players IS NOT NULL ORDER BY p.players DESC",
        [latest],
    ).fetchall()
    new = [a for a, reason in by_players if reason == "new_release"]
    played = [a for a, _ in by_players]
    order: list[int] = []
    for a in rising + new[:30] + played:
        if a not in order:
            order.append(a)
    return [(a, names[a]) for a in order[:limit]]


def cmd_youtube(args) -> int:
    """Most-viewed recent YouTube videos for the games worth watching. The result is a JSON
    file for the website, never committed (YouTube data may be kept 30 days at most)."""
    from horror_radar.sources import youtube

    root = Path(args.root)
    key = _env_key("YOUTUBE_API_KEY", root)
    if not key:
        log("YOUTUBE_API_KEY is not set (environment or .env)")
        return 1
    budget = youtube.DAILY_QUOTA - args.reserve
    per_game = youtube.SEARCH_COST + youtube.VIDEOS_COST
    limit = min(args.limit, budget // per_game)
    con = connect(root)
    games = youtube_candidates(con, limit)
    catalog_names = [r[0] for r in con.sql("SELECT name FROM catalog").fetchall()]
    queries = {
        int(r["appid"]): r["query"]
        for r in csv.DictReader((root / "config" / "youtube_queries.csv").open())
        if r.get("query")
    }
    now = _now().replace(microsecond=0)
    out: dict = {
        "fetched": now.isoformat(),
        "days": 7,
        "searched": [],
        "games": {},
        "partial": False,
    }
    failed = 0
    with Client() as client:
        for appid, name in games:
            try:
                videos = youtube.recent_videos(
                    client,
                    key,
                    name,
                    now,
                    queries.get(appid),
                    exclude=youtube.longer_names(name, catalog_names),
                )
            except youtube.QuotaExceeded as e:
                log(f"youtube: quota exceeded after {len(out['searched'])} games ({e})")
                out["partial"] = True
                break
            except Exception as e:  # one bad answer should not lose the rest
                log(f"  youtube {appid} {name}: {e}")
                failed += 1
                continue
            out["searched"].append(appid)
            if videos:
                out["games"][str(appid)] = [
                    {
                        "id": v.id,
                        "t": v.title,
                        "ch": v.channel,
                        "cid": v.channel_id,
                        "pub": v.published,
                        "v": v.views,
                    }
                    for v in videos
                ]
    dest = Path(args.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    log(
        f"youtube: searched {len(out['searched'])} of {len(games)} games, "
        f"{len(out['games'])} with recent videos, {failed} failed -> {dest}"
    )
    return 1 if out["partial"] or failed > len(games) // 10 else 0


def cmd_ask(args) -> int:
    """Ask the local agent a question (needs Ollama running: scripts/with_ollama.sh)."""
    from horror_radar.agent.agent import Agent, write_trace
    from horror_radar.agent.context import Context
    from horror_radar.agent.llm import LLM, load_profile

    root = Path(args.root)
    agent = Agent(LLM(load_profile(args.profile)), lambda: Context(root, youtube=args.youtube))

    def show(step) -> None:
        if step.kind == "tool":
            err = f"  error: {step.detail['error']}" if step.detail.get("error") else ""
            call = json.dumps(step.detail["args"], ensure_ascii=False)
            log(f"  -> {step.detail['name']}({call}){err}")

    answer = agent.ask(args.question, on_step=show)
    print(answer.text)
    for w in answer.warnings:
        log(f"warning: {w}")
    secs = answer.total_ms / 1000
    log(f"({secs:.0f} s, {answer.input_tokens} tokens in, {answer.output_tokens} out)")
    if args.trace:
        write_trace(answer)
    return 0 if answer.stopped_reason == "answered" else 1


def cmd_eval(args) -> int:
    """Run the eval bank (needs Ollama: scripts/with_ollama.sh)."""
    from horror_radar.agent import evals
    from horror_radar.agent.agent import Agent
    from horror_radar.agent.llm import LLM, load_profile

    questions = evals.load_questions()
    if args.only:
        keep = set(args.only.split(","))
        questions = [q for q in questions if q.id in keep or q.category in keep]
    out = Path(args.out)
    if args.rescore:
        traces = [json.loads(line) for line in Path(args.rescore).read_text().splitlines()]
        results = evals.rescore(traces, questions)
        profile, model = traces[0]["profile"], traces[0]["model"]
    else:
        llm = LLM(load_profile(args.profile))
        profile, model = llm.profile.name, llm.profile.model
        agent = Agent(llm, evals.eval_context)

        def show(r) -> None:
            mark = "ok " if r.passed else "BAD"
            log(f"{mark} {r.id} #{r.run} {r.total_ms / 1000:.0f}s {'; '.join(r.failures)}")

        results = evals.run(agent, questions, args.repeats, out / "traces", show)
    report = evals.summarize(results, profile, model, args.repeats)
    path = evals.save(results, report, out, profile)
    print(report)
    log(f"saved {path}")
    return 0


def cmd_judge(args) -> int:
    """Calibrate the LLM judge on hand-labelled cases, or judge a saved eval run."""
    from horror_radar.agent import evals, judge
    from horror_radar.agent.llm import LLM, load_profile

    llm = LLM(load_profile(args.profile))
    p = llm.profile
    ctx = evals.eval_context()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now(UTC):%Y%m%d-%H%M}"
    if args.results:
        questions = {q.id: q for q in evals.load_questions()}
        rows = judge.judge_results(
            llm,
            ctx,
            json.loads(Path(args.results).read_text()),
            questions,
            lambda r: log(f"{r['id']} #{r['run']}: {r['good']} {r['reason'] or r['error']}"),
        )
        report = judge.results_report(rows, args.results, p.name, p.model)
        path = out / f"{stem}-judged-{p.name}.md"
    else:
        rows = judge.calibrate(
            llm,
            ctx,
            judge.load_cases(),
            lambda r: log(f"{r['id']}: expected {r['expected']}, judged {r['judged']}"),
        )
        report = judge.calibration_report(rows, p.name, p.model)
        path = out / f"{stem}-judge-calibration-{p.name}.md"
    path.with_suffix(".json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    path.write_text(report)
    print(report)
    log(f"saved {path}")
    return 0


def cmd_weekly(args) -> int:
    """Write this week's report to data/reports/<week>.json (summary needs Ollama)."""
    from horror_radar.agent import weekly
    from horror_radar.agent.context import Context
    from horror_radar.agent.llm import LLM, load_profile

    llm = None if args.no_summary else LLM(load_profile(args.profile))
    report = weekly.build(Context(Path(args.root), youtube=""), llm)
    path = weekly.write(report, Path(args.root) / args.out)
    for note in report["notes"]:
        log(f"warning: {note}")
    for lang, text in report["summary"].items():
        log(f"[{lang}] {text}")
    log(f"wrote {path}")
    return 0


def cmd_freeze(args) -> int:
    from horror_radar.agent.snapshot import freeze

    copied = freeze(Path(args.root), Path(args.out))
    log(f"froze {len(copied)} data files and folders into {args.out}")
    return 0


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

    bf = sub.add_parser("backfill", help="one-off: player history from SteamCharts")
    bf.add_argument("--limit", type=int, help="only the first N catalog games")
    bf.set_defaults(func=cmd_backfill)

    ex = sub.add_parser("export-site", help="write the JSON files the website reads")
    ex.add_argument("--out", default="web/public/data")
    ex.set_defaults(func=cmd_export_site)

    from horror_radar.signal import Params

    d = Params()
    ri = sub.add_parser("rising", help="games taking off against their own recent normal")
    ri.add_argument(
        "--window", type=int, default=d.window, help="days compared (default %(default)s)"
    )
    ri.add_argument("--baseline-days", type=int, default=d.baseline_days)
    ri.add_argument("--min-players", type=int, default=d.min_players)
    ri.add_argument("--min-ratio", type=float, default=d.min_ratio)
    ri.add_argument("--new", action="store_true", help="only new releases")
    ri.add_argument("--top", type=int, default=20)
    ri.set_defaults(func=cmd_rising)

    bt = sub.add_parser("backtest", help="replay the rising signal over the stored history")
    bt.add_argument("--window", type=int, default=d.window)
    bt.add_argument("--baseline-days", type=int, default=d.baseline_days)
    bt.add_argument("--min-players", type=int, default=d.min_players)
    bt.add_argument("--min-ratio", type=float, default=d.min_ratio)
    bt.add_argument("--follow", type=int, default=7, help="days after a flag to check")
    bt.add_argument("--held", type=float, default=1.25, help="held if still >= this x baseline")
    bt.set_defaults(func=cmd_backtest)

    yt = sub.add_parser("youtube", help="recent YouTube videos for the games worth watching")
    yt.add_argument("--out", default="web/public/data/youtube.json")
    yt.add_argument("--limit", type=int, default=80, help="games to search (100 units each)")
    yt.add_argument("--reserve", type=int, default=1000, help="quota units left unused")
    yt.set_defaults(func=cmd_youtube)

    from horror_radar.agent.context import LIVE_YOUTUBE

    ask = sub.add_parser("ask", help="ask the local agent (Ollama) a question")
    ask.add_argument("question")
    ask.add_argument("--profile", help="model profile from models.toml")
    ask.add_argument("--youtube", default=LIVE_YOUTUBE, help="YouTube results: URL or file")
    ask.add_argument("--trace", action="store_true", help="append the run to traces/")
    ask.set_defaults(func=cmd_ask)

    ev = sub.add_parser("eval", help="run the agent's question bank")
    ev.add_argument("--profile")
    ev.add_argument("--repeats", type=int, default=1)
    ev.add_argument("--only", help="comma-separated question ids or categories")
    ev.add_argument("--out", default="evals/results")
    ev.add_argument("--rescore", help="score a saved traces .jsonl again, without the model")
    ev.set_defaults(func=cmd_eval)

    jd = sub.add_parser("judge", help="calibrate the LLM judge, or judge a saved eval run")
    jd.add_argument("--profile")
    jd.add_argument("--results", help="an eval results .json to judge")
    jd.add_argument("--out", default="evals/results/judge")
    jd.set_defaults(func=cmd_judge)

    wk = sub.add_parser("weekly", help="write this week's report")
    wk.add_argument("--profile")
    wk.add_argument("--out", default="data/reports")
    wk.add_argument("--no-summary", action="store_true", help="facts only, no model")
    wk.set_defaults(func=cmd_weekly)

    fz = sub.add_parser("freeze", help="copy the data the agent reads, for evals")
    fz.add_argument("--out", default="evals/snapshot")
    fz.set_defaults(func=cmd_freeze)

    q = sub.add_parser("query", help="run SQL over catalog, players, reviews and runs")
    q.add_argument("sql")
    q.add_argument("--max-rows", type=int, default=40)
    q.set_defaults(func=cmd_query)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
