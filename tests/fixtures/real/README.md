Real rows from Redfin's Data Center Housing Market Tracker (monthly), taken on 2026-12-16 from
`redfin_data_center/housing_market/monthly/all_metros.csv` and `all_counties.csv`, kept to the
tracked regions plus two look-alikes (Charlottesville, VA; Cherokee County, TX; Clayton County, GA)
that the extract must filter out. Used by `tests/test_end_to_end.py` so the full pipeline is tested
on the real format, quirks included, and not only on generated sample data.

Data provided by Redfin, a national real estate brokerage (non-commercial use, with attribution).
