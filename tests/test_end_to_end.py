"""Runs the whole pipeline on sample data in a temp folder: extract -> load -> dbt build -> charts."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("dbt") is None, reason="dbt not installed")
def test_pipeline_end_to_end(tmp_path):
    env = {**os.environ, "DATA_DIR": str(tmp_path / "data"), "DUCKDB_PATH": str(tmp_path / "wh.duckdb")}
    run = lambda *cmd, cwd=ROOT: subprocess.run(cmd, cwd=cwd, env=env, check=True, capture_output=True, text=True)  # noqa: E731

    run(sys.executable, "-m", "pipeline", "run", "--sample")
    result = run(
        "dbt", "build", "--profiles-dir", ".", "--target-path", str(tmp_path / "target"), cwd=ROOT / "transform"
    )
    assert "ERROR=0" in result.stdout  # dbt also exits non-zero on any failed test

    with duckdb.connect(env["DUCKDB_PATH"], read_only=True) as con:
        regions = con.execute("select count(*) from marts.mart_market_snapshot").fetchone()[0]
        payments = con.execute(
            "select min(monthly_payment), max(monthly_payment) from marts.mart_affordability_monthly"
        ).fetchone()
    assert regions == 11
    assert 500 < payments[0] < payments[1] < 10_000
