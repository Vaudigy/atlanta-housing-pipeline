"""Build the README charts (PNG) and the interactive dashboard (HTML) from the marts.

    python -m viz.charts

Reads only from the marts schema, so the charts can never show numbers that
skipped the dbt tests. When the last load used sample data, every chart is
stamped SAMPLE DATA.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mtick  # noqa: E402
import pandas as pd  # noqa: E402

from pipeline import config  # noqa: E402

SAMPLE_DOCS_DIR = config.ROOT / "data" / "sample_docs"  # git-ignored; see output_dir()


def output_dir(sample: bool) -> Path:
    """Where charts go. Sample-data charts never land in the published docs/ folder.

    Incident 15: a local sample run overwrote the real charts committed by the live refresh.
    An explicit DOCS_DIR (tests) is always respected.
    """
    if sample and "DOCS_DIR" not in os.environ:
        return SAMPLE_DOCS_DIR
    return config.DOCS_DIR


# Reference palette (validated categorical order) + text and grid inks.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
FOCUS = SERIES[0]
CONTEXT = "#b9b9b9"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.edgecolor": GRID,
        "axes.labelcolor": TEXT_2,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.titlepad": 24,
        "axes.titlecolor": TEXT,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "axes.grid.axis": "y",
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": TEXT_2,
        "ytick.color": TEXT_2,
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "legend.frameon": False,
        "figure.dpi": 150,
        "savefig.bbox": "tight",
        "savefig.facecolor": "white",
    }
)


def load() -> dict[str, pd.DataFrame]:
    with duckdb.connect(str(config.WAREHOUSE_PATH), read_only=True) as con:
        q = lambda sql: con.execute(sql).df()  # noqa: E731
        return {
            "market": q("select * from marts.fct_market_monthly order by region, month_start"),
            "afford": q("select * from marts.mart_affordability_monthly order by region, month_start"),
            "snapshot": q("select * from marts.mart_market_snapshot"),
            "mode": q("select mode from raw.load_audit order by loaded_at desc limit 1"),
            "rate_source": q("select distinct _source_url from raw.fred_mortgage30"),
        }


OUT_DIR = config.DOCS_DIR  # set in main() via output_dir()
RATE_LABEL = "Freddie Mac PMMS"  # set in main() from the source the rates were actually loaded from


def rate_source_label(urls: list[str]) -> str:
    """Name the rate source that was really used (Freddie Mac directly, or the FRED fallback)."""
    if any("stlouisfed" in u for u in urls):
        return "Freddie Mac PMMS via FRED"
    return "Freddie Mac PMMS"


def fmt(value, spec: str, prefix: str = "") -> str:
    """Format a number for display; missing values show as an en dash, never 'nan'."""
    if value is None or pd.isna(value):
        return "–"
    return f"{prefix}{value:{spec}}"


def payments_at_common_month(
    afford: pd.DataFrame, max_lag_months: int = 3
) -> tuple[pd.DataFrame, pd.Timestamp, list[str]]:
    """One row per region, all at the same month, for a fair comparison.

    1. Regions whose newest payment is more than max_lag_months behind the newest overall are left
       out and returned as `stale`, so one dead region can't drag the chart back years (incident 18).
    2. The month is the newest one where EVERY remaining region has a payment, so nobody is silently
       dropped by a gap (incident 18).
    Comparing regions at different months mixed in rate and seasonal changes (incident 6).
    """
    have = afford.dropna(subset=["monthly_payment"])
    if have.empty:
        raise ValueError("no region has a monthly payment; nothing to compare")
    newest = have.month_start.max()
    latest_by_region = have.groupby("region").month_start.max().reindex(afford.region.unique())
    cutoff = newest - pd.DateOffset(months=max_lag_months)
    # Regions with no payment at all (NaT) are stale too, and get named on the chart (incident 20).
    stale = sorted(r for r, m in latest_by_region.items() if pd.isna(m) or m < cutoff)
    current = have[~have.region.isin(stale)]
    while True:
        months = current.groupby("month_start").region.nunique()
        complete = months[months == current.region.nunique()]
        if not complete.empty:
            break
        # No month shared by every region: drop the region with the fewest months in common with the
        # others, name it, and retry, instead of crashing the refresh (incident 20).
        overlap = {
            r: current[current.month_start.isin(g.month_start)].region.nunique() for r, g in current.groupby("region")
        }
        worst = min(overlap, key=lambda r: (overlap[r], r))
        stale.append(worst)
        current = current[current.region != worst]
    common = complete.index.max()
    rows = current[current.month_start == common].copy()
    return rows, pd.Timestamp(common), sorted(stale)


def _footer(fig, sample: bool, as_of: pd.Timestamp) -> None:
    src = f"Sources: Redfin Data Center (redfin.com/news/data-center), data provided by Redfin; {RATE_LABEL}."
    note = f"Data through {as_of:%b %Y}."
    if sample:
        src = "SAMPLE DATA: synthetic numbers for testing the pipeline, not real market data."
    fig.text(0.01, -0.02, f"{src} {note}", fontsize=8, color="#c0392b" if sample else TEXT_2, ha="left")


def _end_labels(ax, items: list[tuple[str, float, str]], min_gap_frac: float = 0.05, bold: str | None = None) -> None:
    """Direct labels at the right end of lines, nudged apart so they never overlap."""
    lo, hi = ax.get_ylim()
    gap = (hi - lo) * min_gap_frac
    items = sorted(items, key=lambda t: t[1])
    placed: list[float] = []
    for _, y, _ in items:
        placed.append(max(y, placed[-1] + gap) if placed else y)
    over = placed[-1] - (hi - gap / 2) if placed else 0
    if over > 0:
        placed = [p - over for p in placed]
    x = ax.get_xlim()[1]
    for (label, _, color), y in zip(items, placed):
        ax.annotate(
            label,
            (x, y),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=9,
            color=TEXT,
            fontweight="bold" if label == bold else "normal",
        )


def _date_axis(ax, start=None, end=None) -> None:
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.margins(x=0)
    if start is not None:
        ax.set_xlim(start - pd.Timedelta(days=20), end + pd.Timedelta(days=20))


def chart_price_growth(d, sample) -> Path:
    """Atlanta's year-over-year price change against five peer metros (focus + context)."""
    m = d["market"]
    metros = m[(m.region_level == "metro") & m.median_sale_price_yoy.notna()]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for name, g in metros.groupby("display_name"):
        if name != "Atlanta":
            ax.plot(g.month_start, g.median_sale_price_yoy, color=CONTEXT, lw=1.2)
    atl = metros[metros.display_name == "Atlanta"]
    ax.plot(atl.month_start, atl.median_sale_price_yoy, color=FOCUS, lw=2.4)
    ax.axhline(0, color="#9c9c9c", lw=1)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
    _date_axis(ax)
    last = atl.iloc[-1]
    ax.set_title("Atlanta home prices vs. five peer metros")
    ax.text(
        0,
        1.02,
        "Median sale price, change from the same month a year earlier",
        transform=ax.transAxes,
        color=TEXT_2,
        fontsize=10,
    )
    lbl = f"Atlanta {last.median_sale_price_yoy:+.1%}"
    _end_labels(ax, [(lbl, last.median_sale_price_yoy, FOCUS)], bold=lbl)
    ax.plot([], [], color=CONTEXT, lw=1.2, label="Charlotte, Dallas, Nashville, Phoenix, Tampa")
    ax.legend(loc="upper right", fontsize=9)
    _footer(fig, sample, last.month_start)
    return _save(fig, "price_growth_vs_peers.png")


def chart_county_prices(d, sample) -> Path:
    m = d["market"]
    c = m[m.region_level == "county"]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    labels = []
    for i, name in enumerate(sorted(c.display_name.unique())):  # color follows the county, not its rank
        g = c[c.display_name == name]
        color = SERIES[i]
        ax.plot(g.month_start, g.median_sale_price, color=color, lw=2)
        labels.append((f"{name}  ${g.median_sale_price.iloc[-1] / 1000:,.0f}K", g.median_sale_price.iloc[-1], color))
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"${v / 1000:,.0f}K"))
    _date_axis(ax)
    ax.set_title("Median sale price in metro Atlanta's core counties")
    ax.text(
        0, 1.02, "All residential, monthly, not seasonally adjusted", transform=ax.transAxes, color=TEXT_2, fontsize=10
    )
    _end_labels(ax, labels)
    _footer(fig, sample, c.month_start.max())
    return _save(fig, "county_median_prices.png")


def chart_supply(d, sample) -> Path:
    """Inventory and months of supply for Atlanta: two measures, so two panels, not two y-axes."""
    m = d["market"]
    atl = m[m.display_name == "Atlanta"]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 6), sharex=True, gridspec_kw={"hspace": 0.35})
    a1.bar(atl.month_start, atl.inventory, width=22, color=FOCUS)
    a1.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v / 1000:g}K"))
    a1.set_title("Atlanta: homes for sale")
    a1.text(0, 1.03, "Active listings at month end", transform=a1.transAxes, color=TEXT_2, fontsize=10)
    a2.axhspan(0, 4, color="#f2f2f2", zorder=0)
    a2.axhspan(6, max(7.5, atl.months_of_supply.max() * 1.1), color="#f2f2f2", zorder=0)
    a2.plot(atl.month_start, atl.months_of_supply, color=FOCUS, lw=2)
    a2.set_ylim(0, max(7.5, atl.months_of_supply.max() * 1.1))
    # Band labels sit just outside the right edge so they never cover the line.
    top = max(7.5, atl.months_of_supply.max() * 1.1)
    for y, txt in ((2, "Favors\nsellers"), (5, "Balanced"), ((6 + top) / 2, "Favors\nbuyers")):
        a2.annotate(
            txt,
            (1, y),
            xycoords=("axes fraction", "data"),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=8,
            color=TEXT_2,
        )
    a2.set_title("Atlanta: months of supply")
    a2.text(
        0,
        1.03,
        "Months it would take to sell every listing at the current sales pace",
        transform=a2.transAxes,
        color=TEXT_2,
        fontsize=10,
    )
    _date_axis(a2, atl.month_start.min(), atl.month_start.max())
    _footer(fig, sample, atl.month_start.max())
    return _save(fig, "atlanta_supply.png")


def chart_affordability(d, sample) -> Path:
    """Monthly payment on the median home, and the rate behind it, in two stacked panels."""
    a = d["afford"]
    atl = a[a.display_name == "Atlanta"]
    fig, (a1, a2) = plt.subplots(
        2, 1, figsize=(9, 6), sharex=True, gridspec_kw={"height_ratios": [3, 2], "hspace": 0.35}
    )
    a1.plot(atl.month_start, atl.monthly_payment, color=FOCUS, lw=2.4)
    a1.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    first, last = atl.iloc[0], atl.iloc[-1]
    a1.set_title("What the median Atlanta home costs per month")
    a1.text(
        0,
        1.03,
        "Principal + interest, 10% down, 30-year fixed at that month's average rate",
        transform=a1.transAxes,
        color=TEXT_2,
        fontsize=10,
    )
    for row, ha in ((first, "left"), (last, "right")):
        a1.annotate(
            f"${row.monthly_payment:,.0f}",
            (row.month_start, row.monthly_payment),
            xytext=(0, 8),
            textcoords="offset points",
            ha=ha,
            fontsize=9,
            color=TEXT,
            fontweight="bold",
        )
    a1.set_ylim(0, atl.monthly_payment.max() * 1.15)
    a2.plot(atl.month_start, atl.avg_rate_pct / 100, color=TEXT_2, lw=1.8)
    a2.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
    a2.set_ylim(0, atl.avg_rate_pct.max() / 100 * 1.2)
    a2.set_title("30-year fixed mortgage rate")
    a2.text(
        0, 1.03, "Monthly average of Freddie Mac's weekly survey", transform=a2.transAxes, color=TEXT_2, fontsize=10
    )
    _date_axis(a2, atl.month_start.min(), atl.month_start.max())
    _footer(fig, sample, last.month_start)
    return _save(fig, "atlanta_affordability.png")


def chart_payment_by_region(d, sample) -> Path:
    s, as_of, stale = payments_at_common_month(d["afford"])
    s = s.sort_values("monthly_payment")
    fig, ax = plt.subplots(figsize=(9, 4.8))
    colors = [
        FOCUS if n in ("Atlanta",) else ("#84b9f3" if lvl == "county" else CONTEXT)
        for n, lvl in zip(s.display_name, s.region_level)
    ]
    names = [f"{n} (county)" if lvl == "county" else n for n, lvl in zip(s.display_name, s.region_level)]
    ax.barh(names, s.monthly_payment, color=colors, height=0.62)
    for y, v in enumerate(s.monthly_payment):
        ax.text(v, y, f"  ${v:,.0f}", va="center", fontsize=9, color=TEXT)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    ax.xaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    ax.set_xlim(0, s.monthly_payment.max() * 1.15)
    ax.set_title(f"Monthly payment on the median home, {as_of:%B %Y}")
    ax.text(
        0,
        1.02,
        "Metros in gray, Atlanta-area counties in light blue, Atlanta metro in blue"
        + (f". Not shown (no recent data): {', '.join(stale)}" if stale else ""),
        transform=ax.transAxes,
        color=TEXT_2,
        fontsize=10,
    )
    _footer(fig, sample, as_of)
    return _save(fig, "payment_by_region.png")


def _save(fig, name: str) -> Path:
    img = OUT_DIR / "img"
    img.mkdir(parents=True, exist_ok=True)
    path = img / name
    fig.savefig(path)
    plt.close(fig)
    return path


def build_dashboard(d, sample) -> Path:
    """One self-contained HTML page with interactive Plotly charts and a data table."""
    import plotly.graph_objects as go

    m, a, s = d["market"], d["afford"], d["snapshot"]
    layout = dict(
        template="simple_white",
        hovermode="x unified",
        height=420,
        margin=dict(l=60, r=30, t=30, b=40),
        font=dict(family="Inter, Arial, sans-serif", size=13),
        legend=dict(orientation="h", y=-0.15),
    )
    figs = {}

    f = go.Figure()
    metros = m[m.region_level == "metro"]
    for i, name in enumerate(sorted(metros.display_name.unique())):
        g = metros[metros.display_name == name]
        f.add_scatter(
            x=g.month_start,
            y=g.median_sale_price_yoy,
            name=name,
            mode="lines",
            line=dict(color=SERIES[i], width=3 if name == "Atlanta" else 1.6),
            hovertemplate="%{y:.1%}",
        )
    f.update_layout(**layout, yaxis=dict(tickformat=".0%", title="YoY change"))
    figs["growth"] = f

    f = go.Figure()
    counties = m[m.region_level == "county"]
    for i, name in enumerate(sorted(counties.display_name.unique())):
        g = counties[counties.display_name == name]
        f.add_scatter(
            x=g.month_start,
            y=g.median_sale_price,
            name=name,
            mode="lines",
            line=dict(color=SERIES[i], width=2),
            hovertemplate="$%{y:,.0f}",
        )
    f.update_layout(**layout, yaxis=dict(tickprefix="$", tickformat=",.0f", title="Median sale price"))
    figs["counties"] = f

    f = go.Figure()
    atl = a[a.display_name == "Atlanta"]
    f.add_scatter(
        x=atl.month_start,
        y=atl.monthly_payment,
        name="Monthly payment",
        mode="lines",
        line=dict(color=FOCUS, width=3),
        customdata=atl[["median_sale_price", "avg_rate_pct"]],
        hovertemplate=(
            "$%{y:,.0f}/mo<br>Median price $%{customdata[0]:,.0f}<br>Rate %{customdata[1]:.2f}%<extra></extra>"
        ),
    )
    f.update_layout(
        **layout, showlegend=False, yaxis=dict(tickprefix="$", tickformat=",.0f", title="Principal + interest")
    )
    figs["afford"] = f

    table = s.sort_values(["region_level", "display_name"], ascending=[False, True])
    rows = "".join(
        f"<tr><td>{r.display_name}{' (county)' if r.region_level == 'county' else ''}</td>"
        f"<td>{r.as_of_month:%b %Y}</td>"
        f"<td>{fmt(r.median_sale_price, ',.0f', '$')}</td><td>{fmt(r.median_sale_price_yoy, '+.1%')}</td>"
        f"<td>{fmt(r.months_of_supply, '.1f')}</td><td>{fmt(r.median_days_on_market, '.0f')}</td>"
        f"<td>{fmt(r.avg_sale_to_list, '.1%')}</td><td>{r.market_condition or '–'}</td>"
        f"<td>{fmt(r.monthly_payment, ',.0f', '$')}</td></tr>"
        for r in table.itertuples()
    )
    as_of = s.as_of_month.max()
    snapshot_note = (
        ""
        if s.as_of_month.nunique() == 1
        else (
            " Some regions' newest months are still missing supply data, so each row shows that region's"
            " latest complete month."
        )
    )
    banner = (
        (
            '<div class="banner">SAMPLE DATA: these are synthetic numbers used to test the pipeline, '
            "not real market data.</div>"
        )
        if sample
        else ""
    )
    payload = {k: json.loads(v.to_json()) for k, v in figs.items()}
    html = TEMPLATE.format(
        banner=banner, as_of=f"{as_of:%B %Y}", rows=rows, figs=json.dumps(payload), snapshot_note=snapshot_note
    )
    out = OUT_DIR / "index.html"
    out.write_text(html)
    return out


TEMPLATE = (Path(__file__).parent / "dashboard_template.html").read_text()


def main() -> None:
    d = load()
    sample = bool(len(d["mode"])) and d["mode"].iloc[0, 0] == "sample"
    global RATE_LABEL, OUT_DIR
    OUT_DIR = output_dir(sample)
    RATE_LABEL = rate_source_label(d["rate_source"].iloc[:, 0].astype(str).tolist())
    paths = [
        chart_price_growth(d, sample),
        chart_county_prices(d, sample),
        chart_supply(d, sample),
        chart_affordability(d, sample),
        chart_payment_by_region(d, sample),
        build_dashboard(d, sample),
    ]
    for p in paths:
        print(f"wrote {p}")


if __name__ == "__main__":
    main()
