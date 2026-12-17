"""The failure reporter must recognize every failure message the pipeline actually prints."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("report_failures", ROOT / "scripts" / "report_failures.py")
rf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rf)


def test_preflight_fail_lines_are_reported():
    """Incident 8: 'FAIL metro: HTTP 403 ... may have moved' was never annotated."""
    assert rf.log_shows_failure("OK  county: 22 columns\nFAIL metro: HTTP 403 for https://x. Redfin may have moved")
    assert rf.log_shows_failure("FAIL No mortgage-rate source answered with the expected format:")


def test_python_and_make_errors_are_reported():
    assert rf.log_shows_failure("Traceback (most recent call last):\n  ...\nrequests.exceptions.HTTPError: 403")
    assert rf.log_shows_failure("make: *** [Makefile:17: live] Error 1")


def test_clean_logs_are_not_reported():
    assert not rf.log_shows_failure("OK  metro: 86 columns, required columns present\nOK  rates: https://x")
    assert not rf.log_shows_failure("INFO pipeline.extract: metro: scanned 41,000 rows, kept 1,128")


def test_preflight_messages_match(capsys, tmp_path):
    log = tmp_path / "preflight.log"
    log.write_text("OK  county: fine\nFAIL metro: https://x is missing required columns ['region']\n")
    rf.report_logs([str(log), str(tmp_path / "absent.log")])
    out = capsys.readouterr().out
    assert out.startswith("::error title=preflight failed::FAIL metro") and "absent" not in out
