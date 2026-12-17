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


def test_payment_comparison_uses_one_month_for_every_region():
    """Incident 6: Atlanta (latest complete month Sep) was ranked against peers at Nov."""
    afford = pd.DataFrame(
        {
            "region": ["Atlanta", "Atlanta", "Atlanta", "Dallas", "Dallas", "Dallas"],
            "month_start": pd.to_datetime(["2026-09-01", "2026-10-01", "2026-11-01"] * 2),
            "monthly_payment": [2186, None, 2098, 2100, 2120, 2142],
        }
    )
    rows, month = charts.payments_at_common_month(afford)
    assert month == pd.Timestamp("2026-11-01")
    assert rows.month_start.nunique() == 1 and set(rows.region) == {"Atlanta", "Dallas"}

    afford.loc[2, "monthly_payment"] = None  # Atlanta now ends at Sep -> everyone compared at Sep
    rows, month = charts.payments_at_common_month(afford)
    assert month == pd.Timestamp("2026-09-01") and len(rows) == 2


def test_footer_names_the_rate_source_actually_used():
    """Review: the footer said 'Freddie Mac' even when the FRED fallback supplied the rates."""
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
    """Whatever is committed in docs/ must come from a real (live or local) run."""
    html = (charts.config.ROOT / "docs" / "index.html").read_text()
    assert "SAMPLE DATA" not in html
