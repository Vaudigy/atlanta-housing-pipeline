"""Load: copy the filtered parquet files into the DuckDB warehouse's raw schema.

Each run replaces the raw tables in a single transaction (the sources are
full snapshots, not increments) and appends one row per table to raw.load_audit, so every load can
be traced.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from pipeline import config

log = logging.getLogger(__name__)

AUDIT_DDL = """
create table if not exists raw.load_audit (
    run_id      varchar,
    table_name  varchar,
    row_count   bigint,
    mode        varchar,
    loaded_at   timestamp
)
"""


def run(parquet_files: dict[str, Path], mode: str = "live") -> None:
    """mode: live (downloaded today), local (files from --from-dir), or sample (synthetic)."""
    if mode not in ("live", "local", "sample"):
        raise ValueError(f"unknown load mode {mode!r}")
    config.WAREHOUSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex[:12]
    loaded_at = datetime.now(timezone.utc).replace(tzinfo=None)

    with duckdb.connect(str(config.WAREHOUSE_PATH)) as con:
        con.execute("create schema if not exists raw")
        con.execute(AUDIT_DDL)
        con.begin()  # all tables load together or not at all
        for table, path in parquet_files.items():
            con.execute(
                f"create or replace table raw.{table} as select * from read_parquet(?)",
                [str(path)],
            )
            rows = con.execute(f"select count(*) from raw.{table}").fetchone()[0]
            if rows == 0:
                con.rollback()
                raise RuntimeError(f"raw.{table} loaded 0 rows; stopping before transforms")
            con.execute(
                "insert into raw.load_audit values (?, ?, ?, ?, ?)",
                [run_id, table, rows, mode, loaded_at],
            )
            log.info("Loaded raw.%s (%s rows)", table, f"{rows:,}")
        con.commit()
