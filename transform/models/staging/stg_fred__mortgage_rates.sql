-- Weekly 30-year fixed mortgage rate. FRED marks missing weeks with "." which try_cast turns into null.

select
    cast(observation_date as date)               as week_date,
    try_cast(nullif(rate_pct, '.') as double)    as rate_pct
from {{ source('raw', 'fred_mortgage30') }}
where try_cast(nullif(rate_pct, '.') as double) is not null
