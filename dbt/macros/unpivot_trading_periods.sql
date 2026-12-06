{#
  Turn EMI's wide files (one row per day with TP1..TP50 columns) into one row
  per trading period. Periods 47-50 are NULL except on the day daylight saving
  ends, and those NULL rows are dropped.
#}
{% macro unpivot_trading_periods(relation, key_columns) -%}
    select
        {{ key_columns | join(', ') }},
        cast(replace(tp_name, 'tp', '') as smallint) as trading_period,
        kwh
    from (
        unpivot (select {{ key_columns | join(', ') }}, {% for i in range(1, 51) %}tp{{ i }}{{ ', ' if not loop.last }}{% endfor %} from {{ relation }})
        on {% for i in range(1, 51) %}tp{{ i }}{{ ', ' if not loop.last }}{% endfor %}
        into name tp_name value kwh
    )
{%- endmacro %}
