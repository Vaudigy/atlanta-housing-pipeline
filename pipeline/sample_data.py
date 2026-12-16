"""Synthetic sample files in the same format as the real sources.

Used by tests, CI and `make sample` so the whole pipeline runs without
network access. The numbers are generated, not real market data. Every
chart built from them is labeled SAMPLE DATA.

The files mimic the real ones closely enough to exercise the parser: quoted
upper-case headers, extra regions and property types that must be filtered
out, and seasonally adjusted duplicates.
"""

from __future__ import annotations

import csv
import gzip
from pathlib import Path

import numpy as np
import pandas as pd

from pipeline import config

SEED = 7
MONTHS = pd.date_range("2019-01-01", "2026-10-01", freq="MS")

# region -> (starting median price, state code)
BASE = {
    "Atlanta, GA metro area": (255_000, "GA"),
    "Charlotte, NC metro area": (260_000, "NC"),
    "Dallas, TX metro area": (285_000, "TX"),
    "Nashville, TN metro area": (300_000, "TN"),
    "Phoenix, AZ metro area": (290_000, "AZ"),
    "Tampa, FL metro area": (240_000, "FL"),
    "Cobb County, GA": (300_000, "GA"),
    "Fulton County, GA": (345_000, "GA"),
    "DeKalb County, GA": (265_000, "GA"),
    "Gwinnett County, GA": (280_000, "GA"),
    "Cherokee County, GA": (320_000, "GA"),
    # noise regions the extract step must drop
    "Boise, ID metro area": (310_000, "ID"),
    "Clayton County, GA": (170_000, "GA"),
}


def _growth_path(rng: np.random.Generator) -> np.ndarray:
    """Monthly price growth: steady, then a 2020-22 surge, then a flat 2023-26."""
    g = []
    for m in MONTHS:
        if m < pd.Timestamp("2020-06-01"):
            mu = 0.004
        elif m < pd.Timestamp("2022-07-01"):
            mu = 0.014
        elif m < pd.Timestamp("2023-02-01"):
            mu = -0.006
        else:
            mu = 0.002
        g.append(mu + rng.normal(0, 0.004))
    return np.array(g)


def _region_rows(region: str, rng: np.random.Generator) -> list[dict]:
    base, state = BASE[region]
    level = "metro" if region.endswith("metro area") else "county"
    scale = 9.0 if level == "metro" else 1.5  # metros are bigger than counties
    season = 1 + 0.03 * np.sin((MONTHS.month.values - 3) / 12 * 2 * np.pi)
    price = base * np.cumprod(1 + _growth_path(rng)) * season
    price = np.round(price / 500) * 500
    # Listings dry up through the 2020-22 boom, then rebuild after rates jump (smooth curves + noise).
    t = np.arange(len(MONTHS))
    squeeze = 1 / (1 + np.exp(-(t - 17) / 2.5)) - 1 / (1 + np.exp(-(t - 44) / 3))
    rebuild = 0.55 / (1 + np.exp(-(t - 52) / 5))
    tightness = (1 - 0.55 * squeeze + rebuild) * rng.uniform(0.96, 1.04, len(MONTHS))
    inventory = (900 * scale * tightness * (1 + 0.12 * (season - 1) / 0.03)).round()
    sold = (600 * scale * (1.08 - 0.22 * rebuild / 0.55) * season * rng.uniform(0.93, 1.07, len(MONTHS))).round()
    rows = []
    for i, m in enumerate(MONTHS):
        yoy = price[i] / price[i - 12] - 1 if i >= 12 else ""
        end = (m + pd.offsets.MonthEnd(0)).date()
        mos = inventory[i] / sold[i]
        row = {
            "PERIOD_BEGIN": m.date().isoformat(),
            "PERIOD_END": end.isoformat(),
            "PERIOD_DURATION": "30",
            "REGION_TYPE": level,
            "REGION": region,
            "STATE_CODE": state,
            "PROPERTY_TYPE": config.PROPERTY_TYPE,
            "IS_SEASONALLY_ADJUSTED": "false",
            "MEDIAN_SALE_PRICE": f"{price[i]:.0f}",
            "MEDIAN_SALE_PRICE_YOY": f"{yoy:.6f}" if yoy != "" else "",
            "MEDIAN_LIST_PRICE": f"{price[i] * 1.02:.0f}",
            "MEDIAN_PPSF": f"{price[i] / 1900:.1f}",
            "HOMES_SOLD": f"{sold[i]:.0f}",
            "PENDING_SALES": f"{sold[i] * 1.05:.0f}",
            "NEW_LISTINGS": f"{sold[i] * 1.1:.0f}",
            "INVENTORY": f"{inventory[i]:.0f}",
            "MONTHS_OF_SUPPLY": f"{mos:.1f}",
            "MEDIAN_DOM": f"{max(6, 12 * mos + rng.normal(0, 3)):.0f}",
            "AVG_SALE_TO_LIST": f"{1.0 + 0.012 * (2.5 - mos) + rng.normal(0, 0.002):.4f}",
            "SOLD_ABOVE_LIST": f"{min(0.7, max(0.05, 0.25 + 0.12 * (2.5 - mos))):.4f}",
            "PRICE_DROPS": f"{min(0.45, max(0.03, 0.05 + 0.05 * mos)):.4f}",
            "LAST_UPDATED": "2026-11-15 00:00:00",
            "PARENT_METRO_REGION": "",
        }
        rows.append(row)
        # rows the extract step must ignore
        rows.append({**row, "PROPERTY_TYPE": "Townhouse", "MEDIAN_SALE_PRICE": f"{price[i] * 0.8:.0f}"})
        rows.append({**row, "IS_SEASONALLY_ADJUSTED": "true"})
    return rows


def _write_tsv_gz(rows: list[dict], dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(dest, "wt", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), delimiter="\t", quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)
    return dest


def _fred_rows() -> str:
    """Weekly 30-year rate path shaped like 2019-2026 (synthetic)."""
    weeks = pd.date_range("2019-01-03", "2026-11-26", freq="W-THU")
    anchors = pd.Series(
        [4.5, 3.7, 3.0, 2.7, 3.1, 5.3, 7.0, 6.3, 7.6, 6.6, 6.9, 6.1, 6.6, 6.3],
        index=pd.to_datetime(
            [
                "2019-01-01",
                "2019-09-01",
                "2020-07-01",
                "2021-01-01",
                "2021-12-01",
                "2022-06-01",
                "2022-11-01",
                "2023-02-01",
                "2023-10-25",
                "2024-01-15",
                "2024-05-01",
                "2024-09-20",
                "2025-06-01",
                "2026-11-30",
            ]
        ),
    )
    rates = anchors.reindex(anchors.index.union(weeks)).interpolate("time").reindex(weeks)
    rng = np.random.default_rng(SEED)
    rates = (rates + rng.normal(0, 0.04, len(rates))).round(2)
    lines = ["observation_date,MORTGAGE30US"] + [f"{d.date()},{r}" for d, r in rates.items()]
    return "\n".join(lines) + "\n"


def write_landing_files(folder: Path) -> dict[str, Path]:
    rng = np.random.default_rng(SEED)
    metro_rows, county_rows = [], []
    for region in BASE:
        target = metro_rows if region.endswith("metro area") else county_rows
        target.extend(_region_rows(region, rng))
    fred = folder / "MORTGAGE30US.csv"
    fred.parent.mkdir(parents=True, exist_ok=True)
    fred.write_text(_fred_rows())
    return {
        "metro": _write_tsv_gz(metro_rows, folder / "redfin_metro_market_tracker.tsv000.gz"),
        "county": _write_tsv_gz(county_rows, folder / "county_market_tracker.tsv000.gz"),
        "fred": fred,
    }
