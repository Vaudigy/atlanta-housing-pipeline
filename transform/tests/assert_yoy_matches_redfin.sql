-- Our computed year-over-year price change must match the YoY figure Redfin publishes
-- (within 0.5 percentage points). Proves the month alignment and window logic are right.
select region, month_start, median_sale_price_yoy_computed, median_sale_price_yoy_reported
from {{ ref('fct_market_monthly') }}
where median_sale_price_yoy_computed is not null
  and median_sale_price_yoy_reported is not null
  and abs(median_sale_price_yoy_computed - median_sale_price_yoy_reported) > 0.005
