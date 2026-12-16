-- Latest complete month for each region, for the dashboard's summary table.
-- Redfin publishes the newest month's prices before its supply and speed metrics,
-- so "complete" means price, months of supply, days on market and sale-to-list are all present.

with latest as (
    select *
    from {{ ref('fct_market_monthly') }}
    where median_sale_price is not null
      and months_of_supply is not null
      and median_days_on_market is not null
      and avg_sale_to_list is not null
    qualify row_number() over (partition by region order by month_start desc) = 1
)

select
    l.month_start         as as_of_month,
    l.region,
    l.display_name,
    l.region_level,
    l.median_sale_price,
    l.median_sale_price_yoy,
    l.inventory,
    l.months_of_supply,
    l.median_days_on_market,
    l.avg_sale_to_list,
    l.market_condition,
    a.avg_rate_pct,
    a.monthly_payment
from latest l
left join {{ ref('mart_affordability_monthly') }} a
    on a.region = l.region and a.month_start = l.month_start
