-- Latest month for each region with the headline numbers, for the dashboard's summary table.

with latest as (
    select *
    from {{ ref('fct_market_monthly') }}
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
