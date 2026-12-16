-- Every region listed in seeds/target_regions.csv must appear in the fact table.
-- If Redfin renames a region, this test fails instead of the chart silently losing a line.
select t.region
from {{ ref('target_regions') }} t
left join (select distinct region from {{ ref('fct_market_monthly') }}) f using (region)
where f.region is null
