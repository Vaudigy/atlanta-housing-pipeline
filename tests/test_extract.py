"""Unit tests for the extract step, run against the synthetic sample files."""

from __future__ import annotations

from pathlib import Path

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


def _fake_downloads(monkeypatch, bodies: dict):
    """Stub extract.download: each URL returns its body, or raises it if it's an exception."""

    def fake_download(url, dest, force=False):
        body = bodies[url]
        if isinstance(body, Exception):
            raise body
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body)
        return dest

    monkeypatch.setattr(extract, "download", fake_download)


def test_fetch_rates_falls_back_on_network_error(monkeypatch, tmp_path):
    """Incident 2: the first source hung."""
    _fake_downloads(
        monkeypatch,
        {
            "https://a": extract.requests.ConnectionError("timed out"),
            "https://b": "DATE,MORTGAGE30US\n2026-12-10,7.23\n",
        },
    )
    df, used = extract.fetch_rates(("https://a", "https://b"), tmp_path)
    assert used == "https://b" and df["rate_pct"].tolist() == ["7.23"]


def test_fetch_rates_falls_back_on_wrong_content(monkeypatch, tmp_path):
    """Incident 7: a 200 'access denied' page must not end the run when a backup exists."""
    _fake_downloads(
        monkeypatch,
        {"https://a": "<html>access denied</html>", "https://b": "date,pmms30\n12/10/2026,7.23\n"},
    )
    df, used = extract.fetch_rates(("https://a", "https://b"), tmp_path)
    assert used == "https://b" and df["observation_date"].tolist() == ["2026-12-10"]


def test_fetch_rates_reports_every_failure(monkeypatch, tmp_path):
    """Incident 7: when every source is unusable, the error names each one and why."""
    _fake_downloads(monkeypatch, {"https://a": "<html/>", "https://b": extract.requests.ConnectionError("down")})
    with pytest.raises(RuntimeError, match="(?s)https://a.*https://b"):
        extract.fetch_rates(("https://a", "https://b"), tmp_path)


def test_download_stops_a_slow_drip(monkeypatch, tmp_path):
    """Incident 13: per-read timeouts reset on every chunk; the overall cap must still stop the download."""
    import time

    class SlowResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size):
            while True:
                time.sleep(0.02)
                yield b"x"

    class SlowSession:
        def get(self, *a, **k):
            return SlowResp()

    monkeypatch.setattr(extract, "_session", lambda: SlowSession())
    with pytest.raises(extract.requests.Timeout, match="in total"):
        extract.download("https://slow", tmp_path / "f.csv", max_seconds=0.1)
    assert not (tmp_path / "f.csv").exists() and not (tmp_path / "f.csv.part").exists()


def test_live_run_wiring_without_network(monkeypatch, tmp_path):
    """Incident 3: exercise the live code path (not --sample), with downloads stubbed to local files."""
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


def test_from_dir_is_labeled_local_not_sample(monkeypatch, tmp_path):
    """Incident 12: real files loaded with --from-dir were stamped SAMPLE DATA."""
    import duckdb

    from pipeline import __main__ as cli

    src = tmp_path / "src"
    landing = sample_data.write_landing_files(src)
    for s_ in config.REDFIN_SOURCES:
        landing[s_.name].rename(src / Path(s_.file_name).name)
    landing["fred"].rename(src / "mortgage30.csv")
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(config, "WAREHOUSE_PATH", tmp_path / "wh.duckdb")
    assert cli.main(["run", "--from-dir", str(src)]) == 0
    with duckdb.connect(str(tmp_path / "wh.duckdb"), read_only=True) as con:
        assert {m for (m,) in con.execute("select distinct mode from raw.load_audit").fetchall()} == {"local"}
