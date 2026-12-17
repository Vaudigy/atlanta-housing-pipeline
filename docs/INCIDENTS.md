# Incident log

**Rule: every failure gets a guard.** When something breaks, the fix is not done until a check exists
that would catch the same problem next time. Each row below names its guards, and
`tests/test_incidents.py` fails the build if a guard listed here doesn't exist.

Guards are written as `path::test_name` (pytest), `dbt:test_name` (dbt data test), or
`workflow:step name` (a step in `.github/workflows/pipeline.yml`).

| # | Date | What failed | Root cause | Fix | Guards |
|---|---|---|---|---|---|
| 1 | 2026-12-16 | Live extract stopped with HTTP 403 | Redfin retired `redfin_market_tracker/*.tsv000.gz` and moved to `redfin_data_center/` with new headers, units and `NA` values | Header map in extract, unit conversion in staging, new file paths | `tests/test_check_sources.py::test_redfin_moved_gives_clear_hint`, `tests/test_check_sources.py::test_redfin_renamed_column_is_caught`, `workflow:Check sources are reachable and still in the expected format` |
| 2 | 2026-12-16 | Live extract hung for 13 minutes, then failed | FRED's CSV endpoint never answered requests from the GitHub runner; 2-minute timeouts × 5 retries | Freddie Mac (the original publisher) first, FRED as fallback; short timeouts | `tests/test_check_sources.py::test_rates_fall_back_when_first_source_hangs`, `tests/test_check_sources.py::test_download_timeouts_stay_short`, `tests/test_extract.py::test_download_first_falls_back` |
| 3 | 2026-12-16 | (Caught before it shipped) live runs would have crashed on a missing setting | An edit to `config.py` silently didn't apply; every test used sample mode, which skips that setting | Restored the setting | `tests/test_extract.py::test_live_run_wiring_without_network` |
| 4 | 2026-12-16 | Failures could only be diagnosed from phone screenshots | GitHub logs need a signed-in account; nothing summarized the error | Failures are published as annotations, with the failing rows | `tests/test_workflows.py::test_refresh_reports_failures`, `workflow:Report what failed (as readable annotations)` |
| 5 | 2026-12-17 | dbt range test failed on live data (YoY +111%) | The range was guessed from sample data; real thin-sales county months can more than double | Range set from real behavior; range failures now show region and month | `tests/test_end_to_end.py::test_pipeline_end_to_end`, `dbt:assert_yoy_matches_redfin` |

## Pattern to watch

Incidents 1, 3 and 5 share a cause: something was only ever tested against generated sample data.
The end-to-end test now also runs on real Redfin rows (`tests/fixtures/real/`), and the refresh workflow
runs on live data after every pipeline code change, not just once a month.
