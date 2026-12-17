"""Turn a failed run into GitHub annotations anyone can read, without opening the log.

    python scripts/report_failures.py dbt      # after a failed `dbt build`
    python scripts/report_failures.py log FILE # after a failed Python step (last error lines)

Annotations (::error lines) show on the run page and through the public GitHub API,
so a failure can be diagnosed without signing in or sending screenshots.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RUN_RESULTS = ROOT / "transform" / "target" / "run_results.json"


def _annotate(title: str, message: str) -> None:
    # GitHub reads one line per annotation; encode newlines the way the runner expects.
    message = message.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::error title={title}::{message}")


def report_dbt() -> int:
    if not RUN_RESULTS.exists():
        _annotate("dbt", "dbt produced no run_results.json (it failed before running any model).")
        return 1
    results = json.loads(RUN_RESULTS.read_text())["results"]
    bad = [r for r in results if r["status"] in ("fail", "error")]
    from pipeline import config

    con = duckdb.connect(str(config.WAREHOUSE_PATH), read_only=True) if config.WAREHOUSE_PATH.exists() else None
    for r in bad:
        name = r["unique_id"].split(".")[-2] if r["unique_id"].startswith("test.") else r["unique_id"]
        lines = [f"{r['status'].upper()}: {r.get('message') or ''}".strip()]
        relation = r.get("relation_name")
        if con is not None and relation:
            try:
                rows = con.execute(f"select * from {relation} limit 5").df()
                # Show where it broke (region, month) and the column the test name points at.
                keys = [c for c in ("region", "month_start") if c in rows.columns]
                named = [c for c in rows.columns if c not in keys and c in name]
                if keys and named:
                    rows = rows[keys + named[-1:]]
                lines.append("First failing rows:")
                lines.append(rows.to_string(index=False, max_colwidth=40))
            except duckdb.Error as exc:  # the failures table may not exist for errors
                lines.append(f"(could not read failing rows: {exc})")
        _annotate(f"dbt {name}", "\n".join(lines))
    print(f"{len(bad)} dbt node(s) failed")
    return 0


def report_log(path: str) -> int:
    text = Path(path).read_text(errors="replace").strip().splitlines() if Path(path).exists() else []
    tail = [line for line in text if line.strip()][-8:]
    _annotate("pipeline step failed", "\n".join(tail) or f"no log at {path}")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if sys.argv[1:2] == ["dbt"]:
        sys.exit(report_dbt())
    if sys.argv[1:2] == ["log"] and len(sys.argv) == 3:
        sys.exit(report_log(sys.argv[2]))
    sys.exit(__doc__)
