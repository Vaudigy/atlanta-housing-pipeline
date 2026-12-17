"""Preflight: confirm every source is reachable and still has the expected columns.

Reads only the first 64 KB of each file (an HTTP Range request), so it takes seconds,
and fails with a plain-English reason before the full download starts.

    python scripts/check_sources.py

Guards against incidents 1 and 2 in docs/INCIDENTS.md (Redfin moving its files; a rate
source hanging). Exit code 1 if any Redfin file fails, or if every rate source fails.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import config, extract  # noqa: E402

HINT_MOVED = (
    "Redfin may have moved or renamed its files again. Check "
    "https://www.redfin.com/news/data-center/downloads/ and "
    f"{config.REDFIN_BASE}/index.json, then update REDFIN_SOURCES in pipeline/config.py."
)


def fetch_head(url: str, session: requests.Session | None = None, nbytes: int = 65536) -> str:
    """First ~64 KB of a file as text (decompressed if the server gzips it)."""
    s = session or extract._session()
    resp = s.get(url, headers={"Range": f"bytes=0-{nbytes - 1}"}, timeout=(15, 30))
    if resp.status_code in (403, 404):
        raise SourceProblem(f"HTTP {resp.status_code} for {url}. {HINT_MOVED}")
    resp.raise_for_status()
    return resp.content.decode("utf-8", errors="replace")


class SourceProblem(RuntimeError):
    pass


def check_redfin(src: config.RedfinSource, session=None) -> str:
    text = fetch_head(src.url, session)
    header = pd.read_csv(io.StringIO(text.splitlines()[0] + "\n"), nrows=0).columns
    cols = extract.normalize_columns(list(header))
    missing = [c for c in config.REQUIRED_COLUMNS if c not in cols]
    if missing:
        raise SourceProblem(f"{src.url} is missing required columns {missing}. {HINT_MOVED}")
    return f"OK  {src.name}: {len(cols)} columns, required columns present"


def check_rates(session=None) -> str:
    errors = []
    for url in config.RATE_SOURCES:
        try:
            text = fetch_head(url, session, nbytes=8192)
            lines = text.splitlines()
            extract.parse_rates("\n".join(lines[:-1]) + "\n")  # drop a possibly cut-off last line
            return f"OK  rates: {url}"
        except (requests.RequestException, SourceProblem, extract.SchemaError, ValueError) as exc:
            errors.append(f"{url}: {exc}")
    raise SourceProblem("No mortgage-rate source answered with the expected format:\n  " + "\n  ".join(errors))


def main() -> int:
    problems = []
    for src in config.REDFIN_SOURCES:
        try:
            print(check_redfin(src))
        except (requests.RequestException, SourceProblem) as exc:
            problems.append(f"FAIL {src.name}: {exc}")
    try:
        print(check_rates())
    except SourceProblem as exc:
        problems.append(f"FAIL {exc}")
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
