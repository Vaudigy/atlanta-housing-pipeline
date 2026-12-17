Real rows from Redfin's Data Center Housing Market Tracker (monthly), taken on 2026-12-16 from
`redfin_data_center/housing_market/monthly/all_metros.csv` and `all_counties.csv` (the first 400
matching rows of each), kept to the tracked regions plus look-alikes (Charlottesville, VA; Cherokee County, TX; Clayton County, GA)
that the extract must filter out. The pipeline itself downloads the smaller `top_50_metros.csv` and `counties_in_top_50_metros.csv`,
which have the same columns, so the rows are saved under those names for `--from-dir`.
Used by `tests/test_end_to_end.py` so the full pipeline is tested
on the real format, quirks included, and not only on generated sample data.

Data provided by Redfin, a national real estate brokerage (non-commercial use, with attribution).

Limits: metro rows cover 2024-05 to 2026-11; county rows only 2026-07 to 2026-11, so county
year-over-year is exercised by the sample data instead (see docs/INCIDENTS.md, incident 9).
