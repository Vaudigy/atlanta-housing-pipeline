# Atlanta Housing Market Pipeline

An end-to-end ELT pipeline that pulls public housing and mortgage-rate data every month, loads it into a DuckDB warehouse, models and tests it with dbt, and publishes charts and an interactive dashboard. Everything runs automatically on GitHub Actions.

**Question it answers:** how is the Atlanta housing market moving compared with peer Sun Belt metros, and what does the median home actually cost a buyer each month at current rates?

**[Open the interactive dashboard →](https://Vaudigy.github.io/atlanta-housing-pipeline/)**

![Atlanta price growth vs peer metros](docs/img/price_growth_vs_peers.png)

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        R[Redfin Data Center<br/>Housing Market Tracker<br/>monthly CSV, metro + county]
        F[Freddie Mac PMMS<br/>FRED as fallback<br/>30-yr fixed rate, weekly CSV]
    end
    subgraph Extract["Extract (Python)"]
        D[Streaming download<br/>retries, atomic writes]
        X[Chunked filter<br/>schema contract check]
    end
    subgraph Warehouse["DuckDB warehouse"]
        RAW[(raw<br/>+ load_audit)]
        STG[staging views<br/>typed, cleaned]
        INT[intermediate<br/>monthly rates]
        MART[(marts<br/>fact + affordability + snapshot)]
    end
    subgraph Output
        PNG[README charts]
        HTML[Plotly dashboard<br/>GitHub Pages]
    end
    R --> D
    F --> D
    D --> X --> RAW
    RAW -->|dbt| STG --> INT --> MART
    MART --> PNG
    MART --> HTML
```

| Layer | Tool | What happens |
|---|---|---|
| Extract | Python, `requests`, `pandas` | Streams Redfin's large regional CSVs to disk, then filters them in 250K-row chunks so memory stays flat. Maps Redfin's spaced headers (`MEDIAN SALE PRICE NSA ($)`) to warehouse names and checks that required columns exist before loading anything. |
| Load | DuckDB | Replaces the raw tables in one transaction and writes a row per table to `raw.load_audit` (run id, row count, mode, timestamp). Refuses to continue on a 0-row load. |
| Transform | dbt (dbt-duckdb) | Staging → intermediate → marts, with the tracked regions kept in a dbt seed that the extractor also reads, so the two can never drift apart. |
| Test | dbt tests, pytest | Data tests on every build; Python tests for each step, a preflight source check, and end-to-end runs on both sample data and real Redfin rows. |
| Orchestrate | GitHub Actions | CI on every push (lint, tests, full pipeline on sample data). Monthly scheduled refresh on real data that commits the new charts. |
| Serve | Matplotlib, Plotly | Static charts for this README and a self-contained HTML dashboard. |

## Data model

| Model | Grain | Purpose |
|---|---|---|
| `stg_redfin__market_tracker` | region × month | Casts Redfin's text columns to types, turns `NA` into null, converts percent units to fractions, and keeps the non-seasonally-adjusted monthly series. |
| `stg_fred__mortgage_rates` | week | Drops FRED's `.` placeholders for missing weeks. |
| `int_mortgage_rates__monthly` | month | Averages weekly rates into months and adds the year-ago rate. |
| `fct_market_monthly` | region × month | Main fact table: price, sales, inventory, months of supply, days on market, sale-to-list, and a market-condition label. |
| `mart_affordability_monthly` | region × month | Monthly principal + interest on the median home (10% down, 30-year fixed), plus what the same loan would have cost at last year's rate. |
| `mart_market_snapshot` | region | Latest *complete* month per region for the dashboard table. Redfin publishes the newest month's prices before its supply metrics. |

## Data quality

Every build runs these checks. A failing test stops the monthly refresh before any chart is published.

- **Grain:** `region × month` is unique in staging and every mart.
- **Reconciliation:** the year-over-year price change computed in dbt must match the YoY figure Redfin publishes (within 0.5 points). This proves the month alignment and window logic.
- **Known answer:** the amortization macro must return $2,275.44 for a $360,000 loan at 6.5% over 30 years.
- **Coverage:** every region in the seed must appear in the fact table, so a renamed region fails loudly instead of silently disappearing from a chart.
- **Ranges:** prices, rates, payments, months of supply and sale-to-list ratios must fall in sane ranges (catches unit mistakes).
- **Gaps and freshness (warnings):** flags skipped months and data more than 100 days old. Year-over-year math returns null across a gap instead of a wrong number.
- **Schema contract (Python):** extract stops with a clear error if Redfin or FRED rename a required column.

This contract paid off once already. In mid-2026 Redfin retired its old `redfin_market_tracker/*.tsv000.gz` files (they now return HTTP 403) and moved to a new Data Center layout with different file paths, header names and units. The first live run failed loudly at extract instead of publishing stale or wrong charts. The fix was a header map and unit conversions in staging, and the reconciliation test confirmed the result: computed YoY matches Redfin's published YoY exactly on the new files.

The tests were checked by breaking the logic on purpose: shifting the year-over-year comparison by one month makes the reconciliation test fail (731 rows on the bundled sample data), reverting to the old "12 rows back" logic fails the missing-month unit test, and a wrong rate divisor fails the known-answer test.

An independent AI review of the repo (three passes) found more issues. All are fixed and logged with their guards in [docs/INCIDENTS.md](docs/INCIDENTS.md) (incidents 6–20).

## Incidents and guards

Every failure gets a permanent check that would catch it next time. See [docs/INCIDENTS.md](docs/INCIDENTS.md). A test fails the build if a listed guard is missing, switched off, asserts nothing, or doesn't cite its incident. The code was also reviewed by an independent AI in three passes; everything it confirmed is logged there too. Failed runs publish the failing test and the exact rows (region and month) as GitHub annotations.

## Charts

| | |
|---|---|
| ![County prices](docs/img/county_median_prices.png) | ![Payment by region](docs/img/payment_by_region.png) |
| ![Affordability](docs/img/atlanta_affordability.png) | ![Supply](docs/img/atlanta_supply.png) |

If a chart's footer says **SAMPLE DATA**, it was rendered from the synthetic test data. The monthly workflow replaces it with real data.

## Run it locally

```bash
git clone https://github.com/Vaudigy/atlanta-housing-pipeline.git
cd atlanta-housing-pipeline
python -m venv .venv && source .venv/bin/activate
make install

make sample transform charts   # offline: synthetic data, same code path
make all                       # real data: live extract + transform + charts
make test                      # unit + end-to-end tests
```

Open `docs/index.html` for the dashboard. To track a different metro or county, add a row to `transform/seeds/target_regions.csv`. Nothing else needs to change.

## Project structure

```
pipeline/            extract + load (Python package, `python -m pipeline run`)
  config.py          sources, paths, required columns
  extract.py         streaming download, chunked filter, schema checks
  load.py            DuckDB raw layer + load audit
  sample_data.py     synthetic files in the real format, for tests and CI
transform/           dbt project (staging → intermediate → marts, macros, tests, seed)
viz/                 charts and dashboard built from the marts
tests/               pytest: extract unit tests + end-to-end run
.github/workflows/   CI on push, monthly real-data refresh
docs/                rendered charts and dashboard (served by GitHub Pages)
```

## Design decisions

- **ELT, not ETL.** Raw rows land untouched (as text) so every transformation is in version-controlled SQL and can be re-run without re-downloading.
- **DuckDB as the warehouse.** No server and no cost, and the SQL carries over to Snowflake or BigQuery with minor changes.
- **Filter during extract.** The source files cover every metro or county, so the extractor keeps only the tracked regions before loading.
- **Sample-data mode.** CI runs the full pipeline offline on generated files that copy the real format (spaced headers with units, `NA` values, percent units, seasonally adjusted rows, extra regions to filter out), so the tests never depend on a third-party server being up.
- **Payment, not price, for affordability.** Principal + interest on the median home shows how rate moves and price moves combine for a buyer. Taxes and insurance are left out so the number isolates those two.
- **Same-month rate.** Each month's median *sale* price is paired with that month's average rate. Most buyers lock their rate 30–60 days before closing, so the payment line slightly lags real rate moves. That's a known simplification.
- **Comparisons use one month.** The payment-by-region chart compares every region at the newest month they all have data for, so rate and seasonal changes don't distort the ranking.

## Data sources

- **Redfin Data Center** Housing Market Tracker (`redfin_data_center/housing_market/monthly/`). Redfin allows non-commercial use with attribution to Redfin.
- **Freddie Mac Primary Mortgage Market Survey**, 30-year fixed, downloaded from Freddie Mac directly, with FRED (series `MORTGAGE30US`) as a fallback if Freddie Mac doesn't answer.

## Possible next steps

- Load to Snowflake with the same dbt models (switch the profile to `dbt-snowflake`).
- Add incremental models once history grows past a full reload.
- Add zip-code-level data for Cobb County.
