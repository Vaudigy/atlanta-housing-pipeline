"""Enforces the rule in docs/INCIDENTS.md: every incident lists guards, and every guard exists."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs" / "INCIDENTS.md"


def _rows() -> list[list[str]]:
    rows = []
    for line in LOG.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 6 and cells[0].isdigit():
            rows.append(cells)
    return rows


def test_incident_numbers_are_unique_and_sequential():
    numbers = [int(r[0]) for r in _rows()]
    assert numbers == list(range(1, len(numbers) + 1))


def _guards(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def test_log_has_incidents_with_guards():
    rows = _rows()
    assert rows, "no incidents parsed from docs/INCIDENTS.md"
    for row in rows:
        assert _guards(row[5]), f"incident {row[0]} lists no guards"


def test_every_guard_exists():
    workflow = (ROOT / ".github" / "workflows" / "pipeline.yml").read_text()
    dbt_tests = {p.stem for p in (ROOT / "transform" / "tests").rglob("*.sql")}
    missing = []
    for row in _rows():
        for g in _guards(row[5]):
            if g.startswith("workflow:"):
                ok = f"name: {g.removeprefix('workflow:')}" in workflow
            elif g.startswith("dbt:"):
                ok = g.removeprefix("dbt:") in dbt_tests
            else:
                path, _, func = g.partition("::")
                f = ROOT / path
                if f.suffix == ".yml":  # dbt unit test
                    pattern = rf"^\s*- name: {re.escape(func)}\s*$"
                else:
                    pattern = rf"^def {re.escape(func)}\("
                ok = f.exists() and re.search(pattern, f.read_text(), re.M) is not None
            if not ok:
                missing.append(f"incident {row[0]}: {g}")
    assert not missing, "guards listed in docs/INCIDENTS.md that don't exist:\n" + "\n".join(missing)
