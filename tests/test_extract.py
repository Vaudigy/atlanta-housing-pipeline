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
def test_parse_rates_reads_fred(header):
    df = extract.parse_rates(f"{header}\n2024-01-04,6.62\n2024-01-11,.\n")
    assert df.to_dict("list") == {"observation_date": ["2024-01-04", "2024-01-11"], "rate_pct": ["6.62", "."]}


def test_parse_rates_reads_freddie_mac():
    text = "date,pmms30,pmms30p,pmms15\n4/2/1971,7.33, ,\n12/10/2026,7.23,,6.51\n"
    df = extract.parse_rates(text)
    assert df.to_dict("list") == {"observation_date": ["1971-04-02", "2026-12-10"], "rate_pct": ["7.33", "7.23"]}


def test_parse_rates_rejects_unknown_columns():
    with pytest.raises(extract.SchemaError):
        extract.parse_rates("when,value\n2024-01-04,6.62\n")


def test_download_first_falls_back(monkeypatch, tmp_path):
    calls = []

    def fake_download(url, dest, force=False):
        calls.append(url)
        if "first" in url:
            raise extract.requests.ConnectionError("timed out")
        dest.write_text("ok")
        return dest

    monkeypatch.setattr(extract, "download", fake_download)
    path, used = extract.download_first(("https://first", "https://second"), tmp_path / "r.csv")
    assert used == "https://second" and calls == ["https://first", "https://second"]


def test_live_run_wiring_without_network(monkeypatch, tmp_path):
    """Exercise the live code path (not --sample) with downloads stubbed to local sample files."""
    landing = sample_data.write_landing_files(tmp_path / "src")
    freddie = tmp_path / "src" / "freddie.csv"
    freddie.write_text("date,pmms30,pmms15\n1/4/2024,6.62,5.89\n1/11/2024,6.66,5.87\n")
    by_name = {src.url: landing[src.name] for src in config.REDFIN_SOURCES}
    by_name[config.RATE_SOURCES[0]] = freddie

    def fake_download(url, dest, force=False):
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(by_name[url].read_bytes())
        return dest

    monkeypatch.setattr(extract, "download", fake_download)
    monkeypatch.setattr(config, "LANDING_DIR", tmp_path / "landing")
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "raw")
    out = extract.run(sample=False)
    rates = pd.read_parquet(out["fred_mortgage30"])
    assert rates["observation_date"].tolist() == ["2024-01-04", "2024-01-11"]
    assert rates["_source_url"].iloc[0] == config.RATE_SOURCES[0]
    assert len(pd.read_parquet(out["redfin_market_tracker"])) > 0
