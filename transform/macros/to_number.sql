{# Redfin text value -> double. "NA" and blanks become null instead of failing the cast. #}
{% macro to_number(col) -%}
    try_cast(nullif(nullif(trim({{ col }}), 'NA'), '') as double)
{%- endmacro %}
