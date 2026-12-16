{{ config(severity='warn') }}
-- Warn when a region skips a month (the yoy macro returns null for those months rather than a wrong value).
select region, month_start, prev_month
from (
    select region, month_start,
           lag(month_start) over (partition by region order by month_start) as prev_month
    from {{ ref('fct_market_monthly') }}
)
where prev_month is not null
  and month_start <> (prev_month + interval 1 month)::date
