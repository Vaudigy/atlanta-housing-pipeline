"""Run the whole pipeline in a temp folder: extract -> load -> dbt build (every data test) -> charts.

Two inputs:
- sample: generated data covering 2019-2026 (exercises every chart and long-history logic)
- real:   real Redfin rows saved in tests/fixtures/real (exercises the real format and its quirks;
          added after real data broke assumptions the sample data never tested, see docs/INCIDENTS.md)

Each input is run once (module-scoped fixture); each test below checks one promise, so a guard
listed in docs/INCIDENTS.md names exactly what it checks.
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

# "Today" for each input, pinned just after its last month of data. dbt's freshness and
# recent-months checks then give the same answer whatever date the tests run on (incident 17).
AS_OF = {"sample": "2026-11-15", "real": "2026-12-16"}

pytestmark = pytest.mark.skipif(shutil.which("dbt") is None, reason="dbt not installed")


def _run(cmd, env, cwd=ROOT):
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-3000:]
    return result.stdout


@pytest.fixture(scope="module", params=["sample", "real"])
def run(request, tmp_path_factory):
    source = request.param
    tmp = tmp_path_factory.mktemp(source)
    env = {
        **os.environ,
        "DATA_DIR": str(tmp / "data"),
        "DUCKDB_PATH": str(tmp / "wh.duckdb"),
        "DOCS_DIR": str(tmp / "docs"),
    }
    if source == "sample":
        _run([sys.executable, "-m", "pipeline", "run", "--sample"], env)
    else:
        src = tmp / "src"
        shutil.copytree(REAL, src)
        # Rates come from the generated file; the real-format check here is about Redfin.
        shutil.copy(sample_data.write_landing_files(tmp / "gen")["fred"], src / "mortgage30.csv")
        _run([sys.executable, "-m", "pipeline", "run", "--from-dir", str(src)], env)

    dbt_out = _run(
        [
            "dbt", "build", "--profiles-dir", ".", "--target-path", str(tmp / "target"),
            "--vars", f"{{as_of_date: '{AS_OF[source]}'}}",
        ],
        env,
        cwd=ROOT / "transform",
    )  # fmt: skip
    charts_out = _run([sys.executable, "-m", "viz.charts"], env)
    con = duckdb.connect(env["DUCKDB_PATH"], read_only=True)
    yield {"source": source, "dbt": dbt_out, "charts": charts_out, "docs": tmp / "docs", "con": con}
    con.close()


def test_dbt_build_has_no_errors_or_warnings(run):
    """Incidents 13 and 17: warnings (gaps, freshness, source anomalies) were never asserted.

    "Today" is pinned per input (AS_OF), so this can't start failing on its own as the calendar moves.
    """
    assert "ERROR=0" in run["dbt"] and "WARN=0" in run["dbt"], run["dbt"][-1500:]


def test_every_region_reaches_the_marts(run):
    assert run["con"].execute("select count(*) from marts.mart_market_snapshot").fetchone()[0] == 11


def test_lookalike_regions_are_filtered_out(run):
    noise = (
        run["con"]
        .execute(
            "select count(*) from raw.redfin_market_tracker where region in "
            "('Charlottesville, VA metro area', 'Clayton County, GA', 'Cherokee County, TX', 'Boise, ID metro area')"
        )
        .fetchone()[0]
    )
    assert noise == 0


def test_payments_are_plausible(run):
    low, high = (
        run["con"]
        .execute("select min(monthly_payment), max(monthly_payment) from marts.mart_affordability_monthly")
        .fetchone()
    )
    assert 300 < low < high < 10_000


def test_load_mode_matches_input(run):
    """Incident 12: local files were labeled sample."""
    modes = run["con"].execute("select distinct mode from raw.load_audit").fetchall()
    assert modes == [("sample",)] if run["source"] == "sample" else modes == [("local",)]


def test_county_yoy_spike_passes_the_range_check(run):
    """Incidents 5 and 9: a real thin county month went +111% YoY. The sample data carries one."""
    if run["source"] != "sample":
        pytest.skip("real fixture's county rows are too short for YoY (see tests/fixtures/real/README.md)")
    spike = (
        run["con"]
        .execute(
            "select max(median_sale_price_yoy_computed) from marts.fct_market_monthly where region_level = 'county'"
        )
        .fetchone()[0]
    )
    assert spike > 1.0  # present, and the dbt build above passed with it


def test_charts_and_dashboard_render(run):
    """Incident 13: charts only ever ran in the live job."""
    assert len(list((run["docs"] / "img").glob("*.png"))) == 5
    assert (run["docs"] / "index.html").stat().st_size > 10_000


def test_dashboard_never_shows_nan(run):
    """Incident 11: the dashboard printed '+nan%' for missing values."""
    assert "nan" not in (run["docs"] / "index.html").read_text().lower()
