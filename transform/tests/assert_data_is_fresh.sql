{{ config(severity='warn') }}
-- Warn when the newest Redfin month is more than 100 days old (Redfin normally publishes monthly).
select max(month_start) as latest_month
from {{ ref('fct_market_monthly') }}
having max(month_start) < current_date - interval 100 day
