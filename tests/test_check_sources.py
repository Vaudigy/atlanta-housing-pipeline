"""Preflight checks: each failure mode gives a clear, actionable message (see docs/INCIDENTS.md)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import requests

from pipeline import config, sample_data

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_sources", ROOT / "scripts" / "check_sources.py")
check_sources = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_sources)


class FakeResp:
    def __init__(self, status: int, body: bytes = b""):
        self.status_code, self.content = status, body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")


class FakeSession:
    def __init__(self, routes):
        self.routes = routes

    def get(self, url, **kwargs):
        r = self.routes[url]
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(scope="module")
def landing(tmp_path_factory):
    return sample_data.write_landing_files(tmp_path_factory.mktemp("src"))


def test_redfin_ok(landing):
    src = config.REDFIN_SOURCES[0]
    s = FakeSession({src.url: FakeResp(206, landing[src.name].read_bytes()[:4000])})
    assert check_sources.check_redfin(src, s).startswith("OK")


def test_redfin_moved_gives_clear_hint():
    """Incident 1: the old files started returning 403."""
    src = config.REDFIN_SOURCES[0]
    with pytest.raises(check_sources.SourceProblem, match="may have moved"):
        check_sources.check_redfin(src, FakeSession({src.url: FakeResp(403)}))


def test_redfin_renamed_column_is_caught():
    """Incident 1 (format half): headers changed under us."""
    src = config.REDFIN_SOURCES[0]
    body = b"PERIOD BEGIN,PERIOD END,REGION TYPE,REGION NAME,SOMETHING NEW\n2026-01-01,2026-01-31,Metro,x,1\n"
    with pytest.raises(check_sources.SourceProblem, match="missing required columns"):
        check_sources.check_redfin(src, FakeSession({src.url: FakeResp(206, body)}))


def test_rates_fall_back_when_first_source_hangs():
    """Incident 2: FRED hung until timeout; the second source must still pass."""
    first, second = config.RATE_SOURCES
    s = FakeSession(
        {
            first: requests.ReadTimeout("read timed out"),
            second: FakeResp(206, b"observation_date,MORTGAGE30US\n2026-12-10,7.23\n2026-12-17,7.2"),
        }
    )
    assert second in check_sources.check_rates(s)


def test_rates_all_down_is_reported():
    s = FakeSession({u: requests.ConnectionError("down") for u in config.RATE_SOURCES})
    with pytest.raises(check_sources.SourceProblem, match="No mortgage-rate source"):
        check_sources.check_rates(s)


def test_download_timeouts_stay_short():
    """Incident 2: a hung server once held the run for 13 minutes. Keep every timeout bounded."""
    src = (ROOT / "pipeline" / "extract.py").read_text()
    assert "timeout=(15, 60)" in src and "read=1" in src
