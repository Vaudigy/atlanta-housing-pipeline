"""Run the whole pipeline in a temp folder: extract -> load -> dbt build (every data test).

Two inputs:
- sample: generated data covering 2019-2026 (exercises every chart and long-history logic)
- real:   real Redfin rows saved in tests/fixtures/real (exercises the real format and its quirks;
          added after real data broke assumptions the sample data never tested, see docs/INCIDENTS.md)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from pipeline import sample_data

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "tests" / "fixtures" / "real"


def _run(cmd, env, cwd=ROOT):
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    return result.stdout


@pytest.mark.skipif(shutil.which("dbt") is None, reason="dbt not installed")
@pytest.mark.parametrize("source", ["sample", "real"])
def test_pipeline_end_to_end(tmp_path, source):
    env = {
        **os.environ,
        "DATA_DIR": str(tmp_path / "data"),
        "DUCKDB_PATH": str(tmp_path / "wh.duckdb"),
        "DOCS_DIR": str(tmp_path / "docs"),
    }
    if source == "sample":
        _run([sys.executable, "-m", "pipeline", "run", "--sample"], env)
    else:
        src = tmp_path / "src"
        shutil.copytree(REAL, src)
        # Rates come from the generated file; the real-format check here is about Redfin.
        shutil.copy(sample_data.write_landing_files(tmp_path / "gen")["fred"], src / "mortgage30.csv")
        _run([sys.executable, "-m", "pipeline", "run", "--from-dir", str(src)], env)

    out = _run(
        ["dbt", "build", "--profiles-dir", ".", "--target-path", str(tmp_path / "target")], env, cwd=ROOT / "transform"
    )
    assert "ERROR=0" in out

    with duckdb.connect(env["DUCKDB_PATH"], read_only=True) as con:
        regions = con.execute("select count(*) from marts.mart_market_snapshot").fetchone()[0]
        payments = con.execute(
            "select min(monthly_payment), max(monthly_payment) from marts.mart_affordability_monthly"
        ).fetchone()
        noise = con.execute(
            "select count(*) from raw.redfin_market_tracker where region in "
            "('Charlottesville, VA metro area', 'Clayton County, GA', 'Cherokee County, TX')"
        ).fetchone()[0]
        county_spike = con.execute(
            "select max(median_sale_price_yoy_computed) from marts.fct_market_monthly where region_level = 'county'"
        ).fetchone()[0]
        mode = con.execute("select distinct mode from raw.load_audit").fetchall()
    assert regions == 11
    assert 500 < payments[0] < payments[1] < 10_000
    assert noise == 0
    assert mode == [("sample",)] if source == "sample" else mode == [("local",)]
    if source == "sample":
        # Incident 5/9: a real thin county month went +111% YoY; the sample data carries one so the
        # county range test is exercised on every run (the real fixture's county rows are too short).
        assert county_spike > 1.0
