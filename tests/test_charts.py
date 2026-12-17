"""Chart helpers: the numbers a recruiter sees must be comparable and never print 'nan'."""

from __future__ import annotations

import pandas as pd

from viz import charts


def test_missing_values_show_a_dash_not_nan():
    """Incident 11: the dashboard printed '+nan%' for regions with no year-ago value."""
    assert charts.fmt(float("nan"), "+.1%") == "–"
    assert charts.fmt(None, ",.0f", "$") == "–"
    assert charts.fmt(0.0312, "+.1%") == "+3.1%"
    assert charts.fmt(2303.4, ",.0f", "$") == "$2,303"


def _afford(rows: dict[str, list[tuple[str, float | None]]]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"region": r, "month_start": pd.Timestamp(m), "monthly_payment": v} for r, ms in rows.items() for m, v in ms]
    )


def test_payment_comparison_uses_one_month_for_every_region():
    """Incident 6: Atlanta (latest complete month Sep) was ranked against peers at Nov."""
    afford = _afford(
        {
            "Atlanta": [("2026-09-01", 2186), ("2026-10-01", None), ("2026-11-01", 2098)],
            "Dallas": [("2026-09-01", 2100), ("2026-10-01", 2120), ("2026-11-01", 2142)],
        }
    )
    rows, month, stale = charts.payments_at_common_month(afford)
    assert month == pd.Timestamp("2026-11-01") and set(rows.region) == {"Atlanta", "Dallas"} and stale == []


def test_one_stale_region_cannot_drag_the_chart_back():
    """Incident 18: a region that stopped in 2023 pulled every region's comparison back to 2023."""
    afford = _afford(
        {
            "Atlanta": [("2026-10-01", 2100), ("2026-11-01", 2098)],
            "Dallas": [("2026-10-01", 2120), ("2026-11-01", 2142)],
            "Cobb": [("2023-05-01", 1900), ("2023-06-01", 1910)],
        }
    )
    rows, month, stale = charts.payments_at_common_month(afford)
    assert month == pd.Timestamp("2026-11-01") and stale == ["Cobb"] and set(rows.region) == {"Atlanta", "Dallas"}


def test_a_gap_never_silently_drops_a_region():
    """Incident 18: Tampa had no September row, so a September comparison quietly left it out."""
    afford = _afford(
        {
            "Atlanta": [("2026-08-01", 1), ("2026-09-01", 2), ("2026-11-01", 3)],
            "Dallas": [("2026-08-01", 1), ("2026-09-01", 2)],
            "Tampa": [("2026-08-01", 1), ("2026-10-01", 2)],
        }
    )
    rows, month, stale = charts.payments_at_common_month(afford)
    assert month == pd.Timestamp("2026-08-01") and stale == []
    assert set(rows.region) == {"Atlanta", "Dallas", "Tampa"}


def test_odd_histories_never_crash_the_chart():
    """Incident 20: no shared month, an all-NaN region, or an empty table crashed the refresh."""
    import pytest

    no_shared = _afford({"A": [("2026-10-01", 1), ("2026-11-01", 2)], "B": [("2026-09-01", 1)]})
    rows, month, stale = charts.payments_at_common_month(no_shared)
    assert len(rows) == 1 and stale and month in (pd.Timestamp("2026-11-01"), pd.Timestamp("2026-09-01"))

    all_nan = _afford({"A": [("2026-11-01", 2)], "B": [("2026-11-01", None)]})
    rows, month, stale = charts.payments_at_common_month(all_nan)
    assert set(rows.region) == {"A"} and stale == ["B"]  # B is named, not silently dropped

    with pytest.raises(ValueError, match="nothing to compare"):
        charts.payments_at_common_month(_afford({"A": [("2026-11-01", None)]}))


def test_footer_names_the_rate_source_actually_used():
    """Incident 14: the footer said 'Freddie Mac' even when the FRED fallback supplied the rates."""
    assert charts.rate_source_label(["https://fred.stlouisfed.org/graph/fredgraph.csv?id=MORTGAGE30US"]).endswith(
        "via FRED"
    )
    assert charts.rate_source_label(["https://www.freddiemac.com/pmms/docs/PMMS_history.csv"]) == "Freddie Mac PMMS"


def test_sample_charts_never_overwrite_published_docs(monkeypatch):
    """Incident 15: a local sample run replaced the real charts in docs/."""
    monkeypatch.delenv("DOCS_DIR", raising=False)
    assert charts.output_dir(sample=True) == charts.SAMPLE_DOCS_DIR
    assert "docs" not in charts.output_dir(sample=True).relative_to(charts.config.ROOT).parts[:1]
    assert charts.output_dir(sample=False) == charts.config.DOCS_DIR


def test_published_docs_are_not_sample_data():
    """Incident 15: whatever is committed in docs/ must come from a real (live or local) run."""
    html = (charts.config.ROOT / "docs" / "index.html").read_text()
    assert "SAMPLE DATA" not in html
