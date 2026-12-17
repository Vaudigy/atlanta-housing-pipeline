# Incident log

**Rule: every failure gets a guard.** When something breaks, the fix is not done until a check exists
that would catch the same problem next time. Each row below names its guards, and
`tests/test_incidents.py` fails the build if a guard listed here doesn't exist.

Guards are written as `path::test_name` (pytest, or a dbt unit test in a `.yml` file), `dbt:test_name`
(a dbt data test), or `workflow:step name` (a step in `.github/workflows/pipeline.yml`).

| # | Date | What failed | Root cause | Fix | Guards |
|---|---|---|---|---|---|
| 1 | 2026-12-16 | Live extract stopped with HTTP 403 | Redfin retired `redfin_market_tracker/*.tsv000.gz` and moved to `redfin_data_center/` with new headers, units and `NA` values | Header map in extract, unit conversion in staging, new file paths | `tests/test_check_sources.py::test_redfin_moved_gives_clear_hint`, `tests/test_check_sources.py::test_redfin_renamed_column_is_caught`, `workflow:Check sources are reachable and still in the expected format` |
| 2 | 2026-12-16 | Live extract hung for 13 minutes, then failed | FRED's CSV endpoint never answered requests from the GitHub runner; 2-minute timeouts × 5 retries | Freddie Mac (the original publisher) first, FRED as fallback; short timeouts | `tests/test_check_sources.py::test_rates_fall_back_when_first_source_hangs`, `tests/test_extract.py::test_fetch_rates_falls_back_on_network_error` |
| 3 | 2026-12-16 | (Caught before it shipped) live runs would have crashed on a missing setting | An edit to `config.py` silently didn't apply; every test used sample mode, which skips that setting | Restored the setting | `tests/test_extract.py::test_live_run_wiring_without_network` |
| 4 | 2026-12-16 | Failures could only be diagnosed from phone screenshots | GitHub logs need a signed-in account; nothing summarized the error | Failures are published as annotations, with the failing rows | `tests/test_workflows.py::test_refresh_reports_failures`, `workflow:Report what failed (as readable annotations)` |
| 5 | 2026-12-17 | dbt range test failed on live data (YoY +111%) | The range was guessed from sample data; real thin-sales county months can more than double | Range set from real behavior; range failures now show region and month; sample data now carries a +111% county month | `tests/test_end_to_end.py::test_county_yoy_spike_passes_the_range_check`, `dbt:assert_yoy_matches_redfin`, `dbt:in_range` |

### Found by the independent AI review (2026-12-17)

A second AI that hadn't written the code reviewed the repo cold. Everything it confirmed is logged here
the same way, because a bug found in review is a failure that just hadn't happened yet.

| # | Date | What failed | Root cause | Fix | Guards |
|---|---|---|---|---|---|
| 6 | 2026-12-17 | Payment chart ranked Atlanta at September against peers at November | Snapshot used each region's latest *complete* month; Atlanta's newest months had prices but no supply data | Payment chart uses the newest month every region has a payment for | `tests/test_charts.py::test_payment_comparison_uses_one_month_for_every_region` |
| 7 | 2026-12-17 | A 200 "access denied" page from Freddie Mac would end the run without trying FRED | Fallback only reacted to network errors, not to wrong content | Each source must download *and* parse before it's accepted | `tests/test_extract.py::test_fetch_rates_falls_back_on_wrong_content`, `tests/test_extract.py::test_fetch_rates_reports_every_failure` |
| 8 | 2026-12-17 | Preflight failures were never published as annotations | The log filter looked for "error/failed", but the preflight prints "FAIL ..." | One tested pattern decides what counts as a failure | `tests/test_report_failures.py::test_preflight_fail_lines_are_reported`, `tests/test_report_failures.py::test_preflight_messages_match`, `tests/test_workflows.py::test_failure_report_covers_every_logged_step` |
| 9 | 2026-12-17 | Incident 5's guard never exercised a county YoY | The real fixture's county rows span 5 months, so county YoY was always null | Sample data carries a +111% county month; the end-to-end test asserts it's present and passes | `tests/test_end_to_end.py::test_county_yoy_spike_passes_the_range_check` |
| 10 | 2026-12-17 | One missing month nulled up to 11 later YoY values | YoY compared to "12 rows back" instead of the same month a year earlier | Join on the calendar month; fall back to Redfin's published YoY for display | `dbt:assert_yoy_matches_redfin`, `transform/models/marts/_marts.yml::yoy_survives_a_missing_month` |
| 11 | 2026-12-17 | Dashboard could print "+nan%" | Missing values were formatted directly | One formatter that shows "–" for missing values; end-to-end test rejects "nan" in the dashboard | `tests/test_charts.py::test_missing_values_show_a_dash_not_nan`, `tests/test_end_to_end.py::test_dashboard_never_shows_nan` |
| 12 | 2026-12-17 | Real files loaded with `--from-dir` were stamped SAMPLE DATA | Load only knew "sample" or "live" | Third mode, `local` | `tests/test_extract.py::test_from_dir_is_labeled_local_not_sample` |
| 13 | 2026-12-17 | Some tests could pass while the thing they guard was broken | `pipefail` checked by text search (a comment would pass); timeouts checked by text search (a slow drip still hangs); dbt warnings never asserted; charts never rendered in tests | Parse the workflow YAML; overall per-file download deadline with a behavioral test; end-to-end asserts `WARN=0` and renders charts | `tests/test_workflows.py::test_steps_fail_when_piped_command_fails`, `tests/test_extract.py::test_download_stops_a_slow_drip`, `tests/test_workflows.py::test_commit_step_only_runs_on_main`, `tests/test_end_to_end.py::test_dbt_build_has_no_errors_or_warnings`, `tests/test_end_to_end.py::test_charts_and_dashboard_render` |
| 14 | 2026-12-17 | Docs said things the code didn't back up | Fixture README named the wrong files; README quoted a mutation result without saying which data; chart footer named Freddie Mac even when FRED was used | Corrected the docs; footer names the source actually loaded | `tests/test_charts.py::test_footer_names_the_rate_source_actually_used` |
| 15 | 2026-12-17 | A local run replaced the real published charts with sample-data charts | Chart output always went to `docs/`, whatever the data mode | Sample-data charts go to a git-ignored scratch folder; a test fails if `docs/` ever contains sample charts | `tests/test_charts.py::test_sample_charts_never_overwrite_published_docs`, `tests/test_charts.py::test_published_docs_are_not_sample_data` |
| 16 | 2026-12-17 | Live run failed: charted YoY of +365% / −84% (Nashville, 2012) | A review fix filled missing YoY with Redfin's published value, which our checks can't verify and which is noisy in Redfin's earliest months | Charts show only YoY we compute and reconcile; Redfin's value is kept for the reconciliation test, with a warning (recent months only) for anomalies | `transform/models/marts/_marts.yml::yoy_survives_a_missing_month`, `dbt:assert_yoy_matches_redfin` |
| 17 | 2026-12-17 | The log claimed end-to-end checks (no warnings, charts render, no "nan") that didn't exist | An edit script's find-and-replace silently matched nothing (the same failure as incident 3); the guard checker only checked that a test *name* existed; once added, `WARN=0` would also have started failing on its own in January as the fixed test data aged | End-to-end test rewritten as one test per promise; checker now requires each pytest guard to cite its incident and parses dbt unit tests from YAML; tests pin "today" (`as_of_date`) so date-based checks don't drift | `tests/test_incidents.py::test_checker_rejects_fake_guards`, `tests/test_end_to_end.py::test_dbt_build_has_no_errors_or_warnings` |
| 18 | 2026-12-17 | The payment chart could jump back years, or drop a region silently | Common month was "the oldest of each region's newest month" (one dead region drags everyone back), and a region with a gap at that month vanished | Regions more than 3 months behind are left out and named on the chart; the month is the newest one where every remaining region has data; a dbt warning flags stale regions | `tests/test_charts.py::test_one_stale_region_cannot_drag_the_chart_back`, `tests/test_charts.py::test_a_gap_never_silently_drops_a_region`, `dbt:assert_every_region_is_current` |
| 19 | 2026-12-17 | (Caught in review) a handled rate-source fallback would add a misleading error annotation next to a real failure | The failure pattern matched any word ending in "Error", including inside a WARNING line; also `pyyaml` was used by tests but not pinned | Pattern only matches real failure markers at the start of a line; `pyyaml` pinned | `tests/test_report_failures.py::test_fallback_warning_is_not_a_failure` |

Incident 16 was caught by the live run that now follows every code change (added after incident 5):
the bad values never reached a published chart. Incidents 17 and 18 were caught by a second pass of the
independent AI review, which checked the fixes for incidents 6–14.

## Pattern to watch

Incidents 1, 3 and 5 share a cause: something was only ever tested against generated sample data.
The end-to-end test now also runs on real Redfin rows (`tests/fixtures/real/`), and the refresh workflow
runs on live data after every pipeline code change, not just once a month.
