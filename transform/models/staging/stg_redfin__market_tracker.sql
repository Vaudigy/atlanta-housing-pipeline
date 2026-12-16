-- One row per region per month, typed and cleaned.
-- Source: Redfin Data Center "Housing Market Tracker" monthly files (all property types combined).
-- Redfin publishes seasonally adjusted and raw rows; this project uses the raw (not adjusted) series.
-- Redfin writes "NA" for missing values and percents in percent units (2.5 = 2.5%); both are normalized here.

with source as (
    select * from {{ source('raw', 'redfin_market_tracker') }}
),

typed as (
    select
        cast(period_begin as date)                           as month_start,
        cast(period_end as date)                             as month_end,
        lower(frequency)                                     as frequency,
        lower(region_type)                                   as region_level,
        region,
        lower(is_seasonally_adjusted) in ('true', 't', '1')  as is_seasonally_adjusted,
        {{ to_number('median_sale_price') }}                       as median_sale_price,
        {{ to_number('median_sale_price_yoy_pct') }} / 100         as median_sale_price_yoy_reported,
        {{ to_number('median_new_listing_price') }}                as median_new_listing_price,
        {{ to_number('median_ppsf') }}                             as median_price_per_sqft,
        {{ to_number('homes_sold') }}                              as homes_sold,
        {{ to_number('pending_sales') }}                           as pending_sales,
        {{ to_number('new_listings') }}                            as new_listings,
        {{ to_number('active_listings') }}                         as active_listings,
        {{ to_number('inventory') }}                               as inventory,
        {{ to_number('months_of_supply') }}                        as months_of_supply,
        {{ to_number('median_dom') }}                              as median_days_on_market,
        {{ to_number('avg_sale_to_list_pct') }} / 100              as avg_sale_to_list,
        {{ to_number('sold_above_list_pct') }} / 100               as share_sold_above_list,
        try_cast(nullif(last_updated, 'NA') as date)         as source_updated_at,
        cast(_extracted_at as timestamp)                     as extracted_at
    from source
)

select *
from typed
where not is_seasonally_adjusted
  and frequency = 'monthly'
