{{ config(severity='warn') }}
-- Warn when a region's newest price is more than 3 months behind the newest overall
-- (Redfin dropped or renamed it). The payment chart leaves such regions out and says so (incident 18).
with latest as (
    select region, max(month_start) as latest_month
    from {{ ref('fct_market_monthly') }}
    where median_sale_price is not null
    group by region
)
select region, latest_month
from latest
where latest_month < (select max(latest_month) from latest) - interval 3 month
