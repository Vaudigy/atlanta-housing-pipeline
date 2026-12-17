{{ config(severity='warn') }}
-- Warn when the newest Redfin month is more than 100 days old (Redfin normally publishes monthly).
select max(month_start) as latest_month
from {{ ref('fct_market_monthly') }}
having max(month_start) < cast('{{ var("as_of_date", run_started_at.strftime("%Y-%m-%d")) }}' as date) - interval 100 day
