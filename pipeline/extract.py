"""Extract: download source files and keep only the rows this project uses.

Redfin's Data Center files are large CSVs covering every region of a given
type, so they are downloaded to disk once and then filtered in chunks. Memory
use stays flat no matter how big the file gets.
"""

from __future__ import annotations

import io
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from pipeline import config

log = logging.getLogger(__name__)


class SchemaError(RuntimeError):
    """Raised when a source file no longer has the columns the pipeline needs."""


def _session() -> requests.Session:
    retry = Retry(total=5, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = "atlanta-housing-pipeline (portfolio project)"
    return session


def download(url: str, dest: Path, force: bool = False) -> Path:
    """Stream a file to disk. Skips the download if today's copy already exists."""
    if dest.exists() and not force:
        log.info("Using cached %s", dest)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    log.info("Downloading %s", url)
    with _session().get(url, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        with open(tmp, "wb") as fh:
            for block in resp.iter_content(chunk_size=1 << 20):
                fh.write(block)
    tmp.replace(dest)  # atomic: a half-written file never looks complete
    log.info("Saved %s (%.1f MB)", dest, dest.stat().st_size / 1e6)
    return dest


def normalize_columns(columns: list[str]) -> list[str]:
    """Map Redfin's spaced headers to warehouse names: 'MEDIAN SALE PRICE NSA ($)' -> median_sale_price.

    Matching ignores case, surrounding quotes and repeated spaces. Headers this
    project doesn't use are kept in a cleaned form and dropped later.
    """
    lookup = {" ".join(k.split()).upper(): v for k, v in config.COLUMN_MAP.items()}
    out = []
    for c in columns:
        key = " ".join(c.strip().strip('"').split()).upper()
        out.append(lookup.get(key, key.lower()))
    return out


def filter_redfin(path: Path, source: config.RedfinSource) -> pd.DataFrame:
    """Read a Redfin Data Center file in chunks and keep the configured regions only."""
    wanted = set(source.regions)
    kept: list[pd.DataFrame] = []
    rows_scanned = 0
    reader = pd.read_csv(
        path,
        sep=",",
        compression="infer",
        dtype=str,
        chunksize=config.CHUNK_ROWS,
        keep_default_na=False,
    )
    for i, chunk in enumerate(reader):
        chunk.columns = normalize_columns(list(chunk.columns))
        if i == 0:
            missing = [c for c in config.REQUIRED_COLUMNS if c not in chunk.columns]
            if missing:
                raise SchemaError(f"{path.name} is missing required columns: {missing}")
        rows_scanned += len(chunk)
        mask = chunk["region_type"].str.lower().eq(source.region_type) & chunk["region"].isin(wanted)
        if mask.any():
            cols = [c for c in config.REDFIN_COLUMNS if c in chunk.columns]
            kept.append(chunk.loc[mask, cols])

    df = pd.concat(kept, ignore_index=True) if kept else pd.DataFrame(columns=config.REDFIN_COLUMNS)
    for col in config.REDFIN_COLUMNS:  # optional columns Redfin may drop become empty
        if col not in df.columns:
            df[col] = ""
    df = df[list(config.REDFIN_COLUMNS)]

    found = set(df["region"].unique())
    not_found = sorted(wanted - found)
    if not_found:
        log.warning("%s: no rows for %s (check the region names in config.py)", source.name, not_found)
    log.info("%s: scanned %s rows, kept %s", source.name, f"{rows_scanned:,}", f"{len(df):,}")
    return df


def parse_fred(text: str) -> pd.DataFrame:
    """FRED CSVs name the date column either DATE or observation_date."""
    df = pd.read_csv(io.StringIO(text), dtype=str)
    df.columns = [c.strip().lower() for c in df.columns]
    date_col = "observation_date" if "observation_date" in df.columns else "date"
    value_col = "mortgage30us"
    if date_col not in df.columns or value_col not in df.columns:
        raise SchemaError(f"Unexpected FRED columns: {list(df.columns)}")
    return df.rename(columns={date_col: "observation_date", value_col: "rate_pct"})[["observation_date", "rate_pct"]]


def _stamp(df: pd.DataFrame, source_url: str, run_ts: str) -> pd.DataFrame:
    df = df.copy()
    df["_source_url"] = source_url
    df["_extracted_at"] = run_ts
    return df


def run(sample: bool = False, force: bool = False) -> dict[str, Path]:
    """Extract every source and write filtered parquet files to data/raw/."""
    run_ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    today = run_ts[:10]
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, Path] = {}

    if sample:
        from pipeline import sample_data

        files = sample_data.write_landing_files(config.LANDING_DIR / "sample")
    else:
        files = {}
        for src in config.REDFIN_SOURCES:
            dest = config.LANDING_DIR / "redfin" / today / src.file_name.replace("/", "_")
            files[src.name] = download(src.url, dest, force=force)
        files["fred"] = download(config.FRED_URL, config.LANDING_DIR / "fred" / today / "MORTGAGE30US.csv", force)

    redfin_frames = []
    for src in config.REDFIN_SOURCES:
        df = filter_redfin(files[src.name], src)
        redfin_frames.append(_stamp(df, "sample" if sample else src.url, run_ts))
    redfin = pd.concat(redfin_frames, ignore_index=True)
    outputs["redfin_market_tracker"] = config.RAW_DIR / "redfin_market_tracker.parquet"
    redfin.to_parquet(outputs["redfin_market_tracker"], index=False)

    fred = parse_fred(Path(files["fred"]).read_text())
    fred = _stamp(fred, "sample" if sample else config.FRED_URL, run_ts)
    outputs["fred_mortgage30"] = config.RAW_DIR / "fred_mortgage30.parquet"
    fred.to_parquet(outputs["fred_mortgage30"], index=False)

    log.info("Extract finished: %s Redfin rows, %s FRED rows", len(redfin), len(fred))
    return outputs
