"""Central configuration for the pipeline.

Every source, path and filter lives here so the extract, load and chart steps
never hard-code them.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))
LANDING_DIR = DATA_DIR / "landing"  # raw files exactly as downloaded
RAW_DIR = DATA_DIR / "raw"  # filtered, typed-as-text parquet ready to load
WAREHOUSE_PATH = Path(os.getenv("DUCKDB_PATH", ROOT / "warehouse" / "housing.duckdb"))
DOCS_DIR = ROOT / "docs"

REDFIN_BASE = os.getenv(
    "REDFIN_BASE_URL",
    "https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_market_tracker",
)
FRED_URL = os.getenv("FRED_URL", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MORTGAGE30US")


@dataclass(frozen=True)
class RedfinSource:
    name: str  # short name used for files and tables
    file_name: str  # file name inside the Redfin bucket
    region_type: str  # value of REGION_TYPE in the file
    regions: tuple[str, ...]  # REGION values to keep

    @property
    def url(self) -> str:
        return f"{REDFIN_BASE}/{self.file_name}"


# The regions to track live in one place, the dbt seed, so the extract filter
# and the warehouse's reference table can never disagree.
REGIONS_SEED = ROOT / "transform" / "seeds" / "target_regions.csv"


def _regions(level: str) -> tuple[str, ...]:
    with open(REGIONS_SEED, newline="") as fh:
        return tuple(row["region"] for row in csv.DictReader(fh) if row["region_level"] == level)


METROS = _regions("metro")  # Atlanta plus five Sun Belt peers
COUNTIES = _regions("county")  # core counties of metro Atlanta

REDFIN_SOURCES = (
    RedfinSource("metro", "redfin_metro_market_tracker.tsv000.gz", "metro", METROS),
    RedfinSource("county", "county_market_tracker.tsv000.gz", "county", COUNTIES),
)

# Only these columns are kept from Redfin's ~60-column files.
REDFIN_COLUMNS = (
    "period_begin",
    "period_end",
    "period_duration",
    "region_type",
    "region",
    "state_code",
    "property_type",
    "is_seasonally_adjusted",
    "median_sale_price",
    "median_sale_price_yoy",
    "median_list_price",
    "median_ppsf",
    "homes_sold",
    "pending_sales",
    "new_listings",
    "inventory",
    "months_of_supply",
    "median_dom",
    "avg_sale_to_list",
    "sold_above_list",
    "price_drops",
    "last_updated",
)

# Columns the pipeline cannot run without. If Redfin renames one, extract stops
# with a clear error instead of loading bad data.
REQUIRED_COLUMNS = (
    "period_begin",
    "period_end",
    "region_type",
    "region",
    "property_type",
    "median_sale_price",
    "homes_sold",
    "inventory",
)

PROPERTY_TYPE = "All Residential"
CHUNK_ROWS = 250_000
