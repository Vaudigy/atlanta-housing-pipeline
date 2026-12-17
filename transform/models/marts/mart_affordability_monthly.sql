-- What a typical buyer pays each month: principal + interest on the median-priced home,
-- with {{ var('down_payment_pct') * 100 }}% down on a 30-year fixed loan at that month's average rate.
-- Taxes, insurance and PMI are left out on purpose, so the number isolates price and rate.

with market as (
    select month_start, region, display_name, region_level, is_focus, median_sale_price
    from {{ ref('fct_market_monthly') }}
    where median_sale_price is not null
),

rates as (
    select month_start, avg_rate_pct, avg_rate_pct_year_ago from {{ ref('int_mortgage_rates__monthly') }}
),

joined as (
    select
        m.*,
        r.avg_rate_pct,
        r.avg_rate_pct_year_ago,
        m.median_sale_price * (1 - {{ var('down_payment_pct') }})  as loan_amount
    from market m
    inner join rates r using (month_start)
),

payments as (
    select
        *,
        {{ monthly_payment('loan_amount', 'avg_rate_pct', var('loan_term_months')) }}  as monthly_payment,
        -- what the same loan would cost per month at the rate from 12 months earlier
        {{ monthly_payment('loan_amount', 'avg_rate_pct_year_ago', var('loan_term_months')) }}                                              as payment_at_rate_year_ago
    from joined
)

select
    p.*,
    p.monthly_payment / nullif(year_ago.monthly_payment, 0) - 1  as monthly_payment_yoy
from payments p
left join payments year_ago
    on year_ago.region = p.region
    and year_ago.month_start = (p.month_start - interval 12 month)::date
