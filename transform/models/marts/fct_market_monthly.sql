-- Grain: one row per region per month. The main fact table for analysis and charts.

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
    {{ yoy_change('m.median_sale_price', 'm.region', 'm.month_start') }}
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
