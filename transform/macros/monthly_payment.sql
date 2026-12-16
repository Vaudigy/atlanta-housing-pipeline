{#
  Monthly principal + interest on a fixed-rate loan (standard amortization formula):
      payment = L * r / (1 - (1 + r)^-n)
  L = loan amount, r = annual rate / 12, n = number of monthly payments.
#}
{% macro monthly_payment(loan_amount, annual_rate_pct, term_months) -%}
    ({{ loan_amount }} * ({{ annual_rate_pct }} / 1200.0)
        / (1 - power(1 + {{ annual_rate_pct }} / 1200.0, -{{ term_months }})))
{%- endmacro %}
