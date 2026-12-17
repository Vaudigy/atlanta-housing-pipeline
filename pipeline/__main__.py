"""Command line entry point.

python -m pipeline run            # live data: extract + load
python -m pipeline run --sample   # synthetic data, no network needed
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from pipeline import extract, load


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="extract sources and load them into DuckDB")
    run.add_argument("--sample", action="store_true", help="use synthetic sample data")
    run.add_argument("--force", action="store_true", help="re-download even if cached today")
    run.add_argument("--from-dir", type=Path, help="load already-downloaded source files from this folder")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    files = extract.run(sample=args.sample, force=args.force, from_dir=args.from_dir)
    load.run(files, mode="sample" if args.sample else "local" if args.from_dir else "live")
    return 0


if __name__ == "__main__":
    sys.exit(main())
