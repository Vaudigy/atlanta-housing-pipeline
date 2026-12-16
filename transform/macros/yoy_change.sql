{#
  Year-over-year % change of a monthly column, partitioned by region.
  Returns null instead of a wrong number when the month 12 rows back is not exactly 12 months earlier
  (i.e. when the source skipped a month).
#}
{% macro yoy_change(column, partition_by='region', order_by='month_start') -%}
    case
        when lag({{ order_by }}, 12) over (partition by {{ partition_by }} order by {{ order_by }})
             = ({{ order_by }} - interval 12 month)::date
        then {{ column }} / nullif(lag({{ column }}, 12) over (partition by {{ partition_by }} order by {{ order_by }}), 0) - 1
    end
{%- endmacro %}
