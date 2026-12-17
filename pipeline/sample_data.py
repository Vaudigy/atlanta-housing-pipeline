"""Synthetic sample files in the same format as the real sources.

Used by tests, CI and `make sample` so the whole pipeline runs without
network access. The numbers are generated, not real market data. Every
chart built from them is labeled SAMPLE DATA.

The files copy the real Redfin Data Center format closely enough to exercise
the parser: spaced upper-case headers with units, percent values in percent
units, "NA" for missing values, extra regions and an unused column that must be
dropped, seasonally adjusted rows with no price, and a newest month where only
prices have been published yet.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pandas as pd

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
    if region == "DeKalb County, GA":
        # A thin-sales month: real county medians can more than double year over year (seen live: +111%).
        i = MONTHS.get_loc(pd.Timestamp("2024-03-01"))
        price[i] = round(price[i - 12] * 2.11 / 500) * 500
    # Listings dry up through the 2020-22 boom, then rebuild after rates jump (smooth curves + noise).
    t = np.arange(len(MONTHS))
    squeeze = 1 / (1 + np.exp(-(t - 17) / 2.5)) - 1 / (1 + np.exp(-(t - 44) / 3))
    rebuild = 0.55 / (1 + np.exp(-(t - 52) / 5))
    tightness = (1 - 0.55 * squeeze + rebuild) * rng.uniform(0.96, 1.04, len(MONTHS))
    inventory = (900 * scale * tightness * (1 + 0.12 * (season - 1) / 0.03)).round()
    sold = (600 * scale * (1.08 - 0.22 * rebuild / 0.55) * season * rng.uniform(0.93, 1.07, len(MONTHS))).round()
    rows = []
    for i, m in enumerate(MONTHS):
        yoy = (price[i] / price[i - 12] - 1) * 100 if i >= 12 else None
        end = (m + pd.offsets.MonthEnd(0)).date()
        mos = inventory[i] / sold[i]
        newest = i == len(MONTHS) - 1  # Redfin publishes price first; other metrics follow later
        na = lambda v: "NA" if newest else v  # noqa: E731
        row = {
            "LAST UPDATED": "2026-11-15",
            "FREQUENCY": "Monthly",
            "PERIOD BEGIN": m.date().isoformat(),
            "PERIOD END": end.isoformat(),
            "REGION ID": str(abs(hash(region)) % 100000),
            "REGION TYPE": level.title(),
            "REGION NAME": region,
            "IS SEASONALLY ADJUSTED": "false",
            "HOMES SOLD": na(f"{sold[i]:.0f}"),
            "MEDIAN SALE PRICE NSA ($)": f"{price[i]:.0f}",
            "MEDIAN SALE PRICE NSA YOY (%)": f"{yoy:.2f}" if yoy is not None else "NA",
            "MEDIAN DAYS ON MARKET (DAYS)": na(f"{max(6, 12 * mos + rng.normal(0, 3)):.0f}"),
            "AVERAGE SALE TO LIST RATIO (%)": na(f"{100 * (1.0 + 0.012 * (2.5 - mos)) + rng.normal(0, 0.2):.2f}"),
            "NEW LISTINGS": na(f"{sold[i] * 1.1:.0f}"),
            "ACTIVE LISTINGS": na(f"{inventory[i] * 1.05:.0f}"),
            "INVENTORY": na(f"{inventory[i]:.0f}"),
            "PENDING SALES": na(f"{sold[i] * 1.05:.0f}"),
            "MEDIAN NEW LISTING PRICE ($)": na(f"{price[i] * 1.02:.0f}"),
            "MEDIAN SALE PRICE PER SQ.FT. ($)": na(f"{price[i] / 1900:.0f}"),
            "MONTHS OF SUPPLY": na(f"{mos:.1f}"),
            "SHARE SOLD ABOVE LIST (%)": na(f"{100 * min(0.7, max(0.05, 0.25 + 0.12 * (2.5 - mos))):.2f}"),
            "AGE OF INVENTORY (DAYS)": na(f"{40 + 10 * mos:.0f}"),  # unused column the extract must drop
        }
        if level == "county":
            row["METRO"] = "Atlanta, GA metro area" if state == "GA" else ""
        rows.append(row)
        # seasonally adjusted rows carry no NSA price; staging must drop them
        rows.append({**row, "IS SEASONALLY ADJUSTED": "true", "MEDIAN SALE PRICE NSA ($)": "NA"})
    return rows


def _write_csv(rows: list[dict], dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with open(dest, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, restval="NA")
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
        "metro": _write_csv(metro_rows, folder / "top_50_metros.csv"),
        "county": _write_csv(county_rows, folder / "counties_in_top_50_metros.csv"),
        "fred": fred,
    }
