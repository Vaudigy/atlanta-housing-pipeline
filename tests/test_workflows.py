"""Structural checks on the GitHub workflows, so CI safety nets can't be removed by accident."""

from __future__ import annotations

from pathlib import Path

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


def test_steps_fail_when_piped_command_fails():
    """`cmd | tee log` would hide cmd's failure without pipefail."""
    assert "pipefail" in REFRESH
