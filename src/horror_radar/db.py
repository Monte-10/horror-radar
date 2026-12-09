"""DuckDB over the committed files."""

from __future__ import annotations

from pathlib import Path

import duckdb


def connect(root: Path) -> duckdb.DuckDBPyConnection:
    """DuckDB with views over the committed files: catalog, players, reviews, runs, and
    history (our snapshots plus the one-off SteamCharts backfill, tagged by source)."""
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
            # union_by_name: files before 2026-12-10 have no discount column (null there).
            f"FROM read_parquet('{data}/reviews/*.parquet', filename = true, union_by_name = true)"
        )
    backfill = root / "data" / "backfill" / "steamcharts.parquet"
    if list((root / "data" / "players").glob("dt=*/*.parquet")):
        extra = (
            # Only before our first snapshot, and only the 6-hourly samples (see
            # sources/steamcharts.py), so the two sources never overlap.
            "UNION ALL SELECT ts, appid, players, 'steamcharts' "
            f"FROM read_parquet('{backfill.as_posix()}') "
            "WHERE kind = '6h' AND ts < (SELECT min(ts) FROM players)"
            if backfill.exists()
            else ""
        )
        con.execute(
            "CREATE VIEW history AS "
            f"SELECT ts, appid, players, 'snapshot' AS source FROM players {extra}"
        )
    return con
