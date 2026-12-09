"""Files in data/: what is written where. Everything is committed by the workflow.

    data/catalog.csv                     games we track (one row per appid, stable columns)
    data/catalog_excluded.csv            notable games left out, with the rule that left them out
    data/catalog_summary.json            counts per rule for the last catalog build
    data/tags.csv                        Steam tag id -> name
    data/players/dt=YYYY-MM-DD/HHMM.parquet   one file per 6-hourly run, never rewritten
    data/reviews/dt=YYYY-MM-DD.parquet   store review counts, one file per day
    data/runs.csv                        one line per run: how many games, how many failed

Parquet files are immutable once written, so git stores each one once; DuckDB reads them all
with a glob and the dt= folders become a column (hive partitioning).
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import duckdb

from horror_radar.catalog import CatalogResult, Decision

CATALOG_FIELDS = [
    "appid",
    "name",
    "release_date",
    "reason",
    "horror_rank",
    "horror_tag",
    "top_tags",
    "in_steamspy",
    "first_seen",
    "image",
]
EXCLUDED_FIELDS = ["appid", "name", "reason", "horror_rank", "reviews_total", "in_steamspy"]
RUN_FIELDS = ["started_utc", "kind", "expected", "ok", "no_data", "failed", "seconds"]


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def config(self) -> Path:
        return self.root / "config"

    @property
    def catalog(self) -> Path:
        return self.data / "catalog.csv"

    @property
    def excluded(self) -> Path:
        return self.data / "catalog_excluded.csv"

    @property
    def summary(self) -> Path:
        return self.data / "catalog_summary.json"

    @property
    def tags(self) -> Path:
        return self.data / "tags.csv"

    @property
    def runs(self) -> Path:
        return self.data / "runs.csv"

    def players_file(self, ts: datetime) -> Path:
        return self.data / "players" / f"dt={ts:%Y-%m-%d}" / f"{ts:%H%M}.parquet"

    def reviews_file(self, ts: datetime) -> Path:
        return self.data / "reviews" / f"dt={ts:%Y-%m-%d}.parquet"


def read_catalog(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _tags_str(d: Decision, tag_names: dict[int, str]) -> str:
    return "|".join(tag_names.get(t, str(t)) for t in d.top_tags)


def write_catalog(
    paths: Paths,
    result: CatalogResult,
    tag_names: dict[int, str],
    today: str,
    min_reviews: int,
) -> None:
    previous = {r["appid"]: r.get("first_seen") or today for r in read_catalog(paths.catalog)}
    paths.data.mkdir(parents=True, exist_ok=True)
    with paths.catalog.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CATALOG_FIELDS, lineterminator="\n")
        w.writeheader()
        for d in result.included:
            w.writerow(
                {
                    "appid": d.appid,
                    "name": d.name,
                    "release_date": d.release_date or "",
                    "reason": d.reason,
                    "horror_rank": d.horror_rank or "",
                    "horror_tag": tag_names.get(d.horror_tag, "") if d.horror_tag else "",
                    "top_tags": _tags_str(d, tag_names),
                    "in_steamspy": int(d.in_steamspy),
                    "first_seen": previous.get(str(d.appid), today),
                    "image": d.image,
                }
            )

    # The full excluded list is ~20k games, mostly tiny or not really horror. Keep the ones
    # worth a second look: anything SteamSpy calls horror, and big games a rule turned away.
    notable = [
        d
        for d in result.excluded
        if d.in_steamspy
        or (d.reason not in ("below_size_floor",) and (d.reviews_total or 0) >= min_reviews)
    ]
    notable.sort(key=lambda d: (d.reason, -(d.reviews_total or 0)))
    with paths.excluded.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=EXCLUDED_FIELDS, lineterminator="\n")
        w.writeheader()
        for d in notable:
            w.writerow(
                {
                    "appid": d.appid,
                    "name": d.name,
                    "reason": d.reason,
                    "horror_rank": d.horror_rank or "",
                    "reviews_total": d.reviews_total if d.reviews_total is not None else "",
                    "in_steamspy": int(d.in_steamspy),
                }
            )
        for s in result.steamspy_not_in_store:
            w.writerow(
                {
                    "appid": s.appid,
                    "name": s.name,
                    "reason": "steamspy_only",
                    "horror_rank": "",
                    "reviews_total": "",
                    "in_steamspy": 1,
                }
            )

    summary = {
        "built_on": today,
        "store_rows": result.store_rows,
        "store_unique_apps": result.store_unique,
        "store_duplicate_rows": result.duplicates,
        "steamspy_rows": result.steamspy_rows,
        "steamspy_rows_included": result.steamspy_included,
        "included": len(result.included),
        "included_by_reason": dict(sorted((k, v) for k, v in _by_reason(result.included).items())),
        "excluded_by_reason": dict(sorted((k, v) for k, v in _by_reason(result.excluded).items()))
        | {"steamspy_only": len(result.steamspy_not_in_store)},
        "allowlist_missing_from_store": result.allowlist_missing,
    }
    paths.summary.write_text(json.dumps(summary, indent=2) + "\n")


def _by_reason(ds: list[Decision]) -> dict[str, int]:
    out: dict[str, int] = {}
    for d in ds:
        out[d.reason] = out.get(d.reason, 0) + 1
    return out


def write_tags(paths: Paths, tag_names: dict[int, str]) -> None:
    paths.data.mkdir(parents=True, exist_ok=True)
    with paths.tags.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["tagid", "name"])
        for k in sorted(tag_names):
            w.writerow([k, tag_names[k]])


def read_tags(paths: Paths) -> dict[int, str]:
    if not paths.tags.exists():
        return {}
    with paths.tags.open(newline="") as f:
        return {int(r["tagid"]): r["name"] for r in csv.DictReader(f)}


def write_parquet(path: Path, schema: str, rows: list[tuple]) -> None:
    """Write rows to a new Parquet file through an in-memory DuckDB table."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    con = duckdb.connect()
    try:
        con.execute(f"CREATE TABLE t ({schema})")
        if rows:
            marks = ", ".join("?" for _ in rows[0])
            con.executemany(f"INSERT INTO t VALUES ({marks})", rows)
        con.execute(
            f"COPY (SELECT * FROM t ORDER BY 2) TO '{tmp.as_posix()}' "
            "(FORMAT parquet, COMPRESSION zstd)"
        )
    finally:
        con.close()
    tmp.replace(path)


def append_run(paths: Paths, row: dict) -> None:
    new = not paths.runs.exists()
    paths.data.mkdir(parents=True, exist_ok=True)
    with paths.runs.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RUN_FIELDS, lineterminator="\n")
        if new:
            w.writeheader()
        w.writerow(row)


def read_runs(paths: Paths) -> list[dict]:
    if not paths.runs.exists():
        return []
    with paths.runs.open(newline="") as f:
        return list(csv.DictReader(f))
