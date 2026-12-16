-- One row per region per month, typed and cleaned.
-- Redfin publishes both seasonally adjusted and raw rows; this project uses the raw (not adjusted) series.

with source as (
    select * from {{ source('raw', 'redfin_market_tracker') }}
),

typed as (
    select
        cast(period_begin as date)                           as month_start,
        cast(period_end as date)                             as month_end,
        lower(region_type)                                   as region_level,
        region,
        state_code,
        lower(is_seasonally_adjusted) in ('true', 't', '1')  as is_seasonally_adjusted,
        try_cast(nullif(median_sale_price, '') as double)    as median_sale_price,
        try_cast(nullif(median_sale_price_yoy, '') as double) as median_sale_price_yoy_reported,
        try_cast(nullif(median_list_price, '') as double)    as median_list_price,
        try_cast(nullif(median_ppsf, '') as double)          as median_price_per_sqft,
        try_cast(nullif(homes_sold, '') as double)           as homes_sold,
        try_cast(nullif(pending_sales, '') as double)        as pending_sales,
        try_cast(nullif(new_listings, '') as double)         as new_listings,
        try_cast(nullif(inventory, '') as double)            as inventory,
        try_cast(nullif(months_of_supply, '') as double)     as months_of_supply,
        try_cast(nullif(median_dom, '') as double)           as median_days_on_market,
        try_cast(nullif(avg_sale_to_list, '') as double)     as avg_sale_to_list,
        try_cast(nullif(sold_above_list, '') as double)      as share_sold_above_list,
        try_cast(nullif(price_drops, '') as double)          as share_with_price_drops,
        try_cast(nullif(last_updated, '') as timestamp)      as source_updated_at,
        try_cast(nullif(period_duration, '') as integer)     as period_duration_days,
        cast(_extracted_at as timestamp)                     as extracted_at
    from source
)

select *
from typed
where not is_seasonally_adjusted
  and (period_duration_days is null or period_duration_days = 30)
