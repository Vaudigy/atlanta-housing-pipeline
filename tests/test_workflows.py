"""Structural checks on the GitHub workflows, so CI safety nets can't be removed by accident."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REFRESH = (ROOT / ".github" / "workflows" / "pipeline.yml").read_text()


def test_refresh_reports_failures():
    """Incident 4: failures must be readable without the raw log."""
    assert "if: failure()" in REFRESH
    assert "scripts/report_failures.py dbt" in REFRESH
    assert "--store-failures" in (ROOT / "Makefile").read_text()


def test_refresh_preflight_runs_before_extract():
    assert REFRESH.index("scripts/check_sources.py") < REFRESH.index("make live")


def test_refresh_runs_after_pipeline_code_changes():
    for path in ('"pipeline/**"', '"transform/**"', '"viz/**"'):
        assert path in REFRESH


def _refresh() -> dict:
    return yaml.safe_load(REFRESH)


def test_steps_fail_when_piped_command_fails():
    """Incident 13: `cmd | tee log` hides cmd's failure without pipefail. Checked in parsed config, not text."""
    shell = _refresh()["jobs"]["refresh"]["defaults"]["run"]["shell"]
    assert "-o pipefail" in shell


def test_commit_step_only_runs_on_main():
    """Incident 13: a manual run from another branch must not rebase/push that branch."""
    step = next(s for s in _refresh()["jobs"]["refresh"]["steps"] if s.get("name") == "Commit refreshed charts")
    assert step.get("if") == "github.ref == 'refs/heads/main'"


def test_failure_report_covers_every_logged_step():
    """Incident 8: every step that writes a log must be included in the failure report."""
    steps = _refresh()["jobs"]["refresh"]["steps"]
    report = next(s for s in steps if s.get("if") == "failure()")["run"]
    for log in ("preflight.log", "extract.log", "charts.log"):
        assert log in report
