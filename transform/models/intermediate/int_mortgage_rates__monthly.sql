-- Average weekly rates into months so they can be joined to Redfin's monthly data.

with monthly as (
    select
        date_trunc('month', week_date)::date  as month_start,
        avg(rate_pct)                         as avg_rate_pct,
        count(*)                              as weeks_in_month
    from {{ ref('stg_fred__mortgage_rates') }}
    group by 1
)

select
    m.month_start,
    m.avg_rate_pct,
    m.weeks_in_month,
    prior.avg_rate_pct  as avg_rate_pct_year_ago
from monthly m
left join monthly prior
    on prior.month_start = (m.month_start - interval 12 month)::date
