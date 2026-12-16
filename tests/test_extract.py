"""Unit tests for the extract step, run against the synthetic sample files."""

from __future__ import annotations

import pandas as pd
import pytest

from pipeline import config, extract, sample_data


@pytest.fixture(scope="module")
def landing(tmp_path_factory):
    return sample_data.write_landing_files(tmp_path_factory.mktemp("landing"))


def test_normalize_columns_maps_redfin_headers():
    assert extract.normalize_columns(
        ['"PERIOD BEGIN"', "Median Sale Price NSA ($)", "MEDIAN  DAYS ON MARKET (DAYS)", "AGE OF INVENTORY (DAYS)"]
    ) == ["period_begin", "median_sale_price", "median_dom", "age of inventory (days)"]


@pytest.mark.parametrize("source", config.REDFIN_SOURCES, ids=lambda s: s.name)
def test_filter_keeps_only_configured_regions(landing, source):
    df = extract.filter_redfin(landing[source.name], source)
    assert set(df["region"]) == set(source.regions)  # noise regions dropped, none missing
    assert list(df.columns) == list(config.REDFIN_COLUMNS)  # unused columns dropped
    assert (df["median_sale_price"] == "NA").any()  # "NA" survives extract; dbt staging nulls it


def test_filter_handles_small_chunks(landing, monkeypatch):
    """Rows that straddle chunk boundaries must not be lost."""
    src = config.REDFIN_SOURCES[0]
    full = extract.filter_redfin(landing[src.name], src)
    monkeypatch.setattr(config, "CHUNK_ROWS", 37)
    chunked = extract.filter_redfin(landing[src.name], src)
    pd.testing.assert_frame_equal(full.reset_index(drop=True), chunked.reset_index(drop=True))


def test_missing_required_column_raises(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text('PERIOD BEGIN,REGION NAME\n2024-01-01,"Atlanta, GA metro area"\n')
    with pytest.raises(extract.SchemaError, match="missing required columns"):
        extract.filter_redfin(bad, config.REDFIN_SOURCES[0])


@pytest.mark.parametrize("header", ["observation_date,MORTGAGE30US", "DATE,MORTGAGE30US"])
def test_parse_fred_accepts_both_header_styles(header):
    df = extract.parse_fred(f"{header}\n2024-01-04,6.62\n2024-01-11,.\n")
    assert list(df.columns) == ["observation_date", "rate_pct"]
    assert df["rate_pct"].tolist() == ["6.62", "."]  # "." is kept here and dropped in dbt staging


def test_parse_fred_rejects_unknown_columns():
    with pytest.raises(extract.SchemaError):
        extract.parse_fred("when,value\n2024-01-04,6.62\n")
