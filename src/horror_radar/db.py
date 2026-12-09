"""DuckDB over the committed files."""

from __future__ import annotations

from pathlib import Path

import duckdb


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
