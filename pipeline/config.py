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
DOCS_DIR = Path(os.getenv("DOCS_DIR", ROOT / "docs"))

# Redfin moved its downloads to the "Data Center" layout in mid-2026. The old
# redfin_market_tracker/*.tsv000.gz files stopped updating and now return 403.
REDFIN_BASE = os.getenv(
    "REDFIN_BASE_URL",
    "https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_data_center",
)
# 30-year fixed mortgage rate, weekly. Freddie Mac publishes the survey itself;
# FRED mirrors it. Tried in order until one answers.
RATE_SOURCES = (
    os.getenv("FREDDIE_MAC_URL", "https://www.freddiemac.com/pmms/docs/PMMS_history.csv"),
    os.getenv("FRED_URL", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MORTGAGE30US"),
)


@dataclass(frozen=True)
class RedfinSource:
    name: str  # short name used for files and tables
    file_name: str  # path inside the Redfin bucket
    region_type: str  # value of REGION TYPE in the file (compared case-insensitively)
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
    RedfinSource("metro", "housing_market/monthly/top_50_metros.csv", "metro", METROS),
    RedfinSource("county", "housing_market/monthly/counties_in_top_50_metros.csv", "county", COUNTIES),
)

# Redfin header -> column name used in the warehouse. Only these are kept from
# the ~86 published columns. Percent columns stay in Redfin's units (2.5 = 2.5%)
# here and are converted to fractions in dbt staging.
COLUMN_MAP = {
    "PERIOD BEGIN": "period_begin",
    "PERIOD END": "period_end",
    "FREQUENCY": "frequency",
    "REGION TYPE": "region_type",
    "REGION NAME": "region",
    "IS SEASONALLY ADJUSTED": "is_seasonally_adjusted",
    "MEDIAN SALE PRICE NSA ($)": "median_sale_price",
    "MEDIAN SALE PRICE NSA YOY (%)": "median_sale_price_yoy_pct",
    "MEDIAN NEW LISTING PRICE ($)": "median_new_listing_price",
    "MEDIAN SALE PRICE PER SQ.FT. ($)": "median_ppsf",
    "HOMES SOLD": "homes_sold",
    "PENDING SALES": "pending_sales",
    "NEW LISTINGS": "new_listings",
    "ACTIVE LISTINGS": "active_listings",
    "INVENTORY": "inventory",
    "MONTHS OF SUPPLY": "months_of_supply",
    "MEDIAN DAYS ON MARKET (DAYS)": "median_dom",
    "AVERAGE SALE TO LIST RATIO (%)": "avg_sale_to_list_pct",
    "SHARE SOLD ABOVE LIST (%)": "sold_above_list_pct",
    "LAST UPDATED": "last_updated",
}
REDFIN_COLUMNS = tuple(COLUMN_MAP.values())

# Columns the pipeline cannot run without. If Redfin renames one, extract stops
# with a clear error instead of loading bad data.
REQUIRED_COLUMNS = (
    "period_begin",
    "period_end",
    "region_type",
    "region",
    "is_seasonally_adjusted",
    "median_sale_price",
    "homes_sold",
    "inventory",
)

CHUNK_ROWS = 250_000
