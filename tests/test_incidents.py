"""Enforces the rule in docs/INCIDENTS.md: every incident lists guards, and every guard is real.

"Real" means more than "a function with that name exists" (incident 17: an edit silently didn't
apply, and the log described checks a test didn't make):
- pytest guards must exist AND mention the incident number they guard, so the test was written or
  updated for that incident;
- dbt unit-test guards must be entries under `unit_tests:` in the YAML (not any `- name:`);
- dbt data-test guards must be a singular test file or a generic test definition;
- workflow guards must be a step name in the refresh workflow.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "docs" / "INCIDENTS.md"


def _rows() -> list[list[str]]:
    rows = []
    for line in LOG.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 6 and cells[0].isdigit():
            rows.append(cells)
    return rows


def _guards(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def _pytest_body(path: Path, func: str) -> str | None:
    """Source of a top-level test function (or None if it doesn't exist)."""
    text = path.read_text()
    m = re.search(rf"^def {re.escape(func)}\(.*?(?=^\S|\Z)", text, re.M | re.S)
    return m.group(0) if m else None


def _mentions_incident(text: str, number: int) -> bool:
    # "Incident 7", "incidents 5 and 9", "Incidents 6, 7 and 18" ...
    for m in re.finditer(r"[Ii]ncidents? ((?:\d+(?:, | and | ?/ ?)?)+)", text):
        if number in {int(n) for n in re.findall(r"\d+", m.group(1))}:
            return True
    return False


def test_incident_numbers_are_unique_and_sequential():
    numbers = [int(r[0]) for r in _rows()]
    assert numbers == list(range(1, len(numbers) + 1))


def test_log_has_incidents_with_guards():
    rows = _rows()
    assert rows, "no incidents parsed from docs/INCIDENTS.md"
    for row in rows:
        assert _guards(row[5]), f"incident {row[0]} lists no guards"


def check_guard(guard: str, incident: int) -> str | None:
    """Return a problem description, or None if the guard is real."""
    if guard.startswith("workflow:"):
        workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "pipeline.yml").read_text())
        names = {s.get("name") for s in workflow["jobs"]["refresh"]["steps"]}
        return None if guard.removeprefix("workflow:") in names else "no such workflow step"
    if guard.startswith("dbt:"):
        name = guard.removeprefix("dbt:")
        tests = ROOT / "transform" / "tests"
        found = (tests / f"{name}.sql").exists() or (tests / "generic" / f"{name}.sql").exists()
        return None if found else "no such dbt test"
    path, _, func = guard.partition("::")
    f = ROOT / path
    if not f.exists():
        return "file not found"
    if f.suffix == ".yml":
        unit_tests = {u["name"]: u for u in (yaml.safe_load(f.read_text()) or {}).get("unit_tests", [])}
        if func not in unit_tests:
            return "no such dbt unit test"
        return None if _mentions_incident(unit_tests[func].get("description", ""), incident) else "doesn't cite it"
    body = _pytest_body(f, func)
    if body is None:
        return "no such test function"
    # A switched-off or assertion-free test guards nothing (incident 20).
    lines = f.read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"def {func}("))
    decorators = []
    for line in reversed(lines[:start]):
        if not line.startswith("@"):
            break
        decorators.append(line)
    if any(re.search(r"\.(skip|skipif|xfail)\b", d) for d in decorators):
        return "is skipped or xfail"
    if not re.search(r"\bassert\b|pytest\.raises|pytest\.fail", body):
        return "asserts nothing"
    return None if _mentions_incident(body, incident) else "doesn't mention this incident"


def test_every_guard_exists_and_cites_its_incident():
    problems = [
        f"incident {row[0]}: {g} -> {problem}"
        for row in _rows()
        for g in _guards(row[5])
        if (problem := check_guard(g, int(row[0])))
    ]
    assert not problems, "guards in docs/INCIDENTS.md that aren't real:\n" + "\n".join(problems)


def test_checker_rejects_fake_guards():
    """Incident 17: the checker itself must fail on the mistakes it exists to catch."""
    assert check_guard("transform/models/marts/_marts.yml::median_sale_price", 10) == "no such dbt unit test"
    assert check_guard("tests/test_charts.py::test_does_not_exist", 6) == "no such test function"
    assert check_guard("tests/test_charts.py::test_missing_values_show_a_dash_not_nan", 2) is not None
    assert check_guard("dbt:not_a_test", 1) == "no such dbt test"
    assert check_guard("workflow:Not a step", 1) == "no such workflow step"
    assert check_guard("tests/test_charts.py::test_missing_values_show_a_dash_not_nan", 11) is None


def test_checker_rejects_disabled_or_empty_guards(tmp_path, monkeypatch):
    """Incident 20: a skipped test, or one that asserts nothing, passed as a guard."""
    fake = ROOT / "tests" / "_tmp_fake_guards.py"
    fake.write_text(
        "import pytest\n\n\n"
        "@pytest.mark.skip\n"
        "def test_skipped():\n"
        '    """Incident 7."""\n'
        "    assert True\n\n\n"
        "def test_no_assert():\n"
        '    x = "see incident 7"\n'
    )
    try:
        assert check_guard("tests/_tmp_fake_guards.py::test_skipped", 7) == "is skipped or xfail"
        assert check_guard("tests/_tmp_fake_guards.py::test_no_assert", 7) == "asserts nothing"
    finally:
        fake.unlink()
