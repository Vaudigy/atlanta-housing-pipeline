-- Grain: one row per region per month. The main fact table for analysis and charts.
-- Year-over-year uses a join on the calendar month 12 months earlier (not "12 rows back"),
-- so a missing month in Redfin's data can't shift or drop the comparison.

with market as (
    select * from {{ ref('stg_redfin__market_tracker') }}
),

regions as (
    select * from {{ ref('target_regions') }}
)

select
    m.month_start,
    m.region,
    r.display_name,
    m.region_level,
    r.is_focus,
    m.median_sale_price,
    m.median_sale_price / nullif(year_ago.median_sale_price, 0) - 1
                                                        as median_sale_price_yoy_computed,
    -- For display: our value when the year-ago month is in the data, else Redfin's published one
    -- (Redfin's history starts before ours, so this fills the first 12 months).
    coalesce(median_sale_price_yoy_computed, m.median_sale_price_yoy_reported)
                                                        as median_sale_price_yoy,
    m.median_sale_price_yoy_reported,
    m.median_new_listing_price,
    m.active_listings,
    m.median_price_per_sqft,
    m.homes_sold,
    m.pending_sales,
    m.new_listings,
    m.inventory,
    m.months_of_supply,
    m.median_days_on_market,
    m.avg_sale_to_list,
    m.share_sold_above_list,
    case
        when m.months_of_supply is null then null
        when m.months_of_supply < 4 then 'Favors sellers'
        when m.months_of_supply <= 6 then 'Balanced'
        else 'Favors buyers'
    end                                                 as market_condition,
    m.source_updated_at
from market m
inner join regions r on m.region = r.region
left join market year_ago
    on year_ago.region = m.region
    and year_ago.month_start = (m.month_start - interval 12 month)::date
