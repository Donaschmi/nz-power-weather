{#
  UTC start of an EMI trading period.

  Trading periods are half hours counted from local midnight in New Zealand:
  TP1 starts at 00:00 NZ time. On the day daylight saving starts the day has
  46 periods, on the day it ends 50. Counting *elapsed* half hours from local
  midnight handles both without special cases:

      UTC midnight-equivalent of the local date  +  (tp - 1) x 30 minutes

  timezone('Pacific/Auckland', ts) reads a naive timestamp as NZ local time
  and returns a timestamptz; timezone('UTC', ...) turns it back into a naive
  UTC timestamp, the convention for every timestamp in this warehouse.
#}
{% macro trading_period_start_utc(trading_date, trading_period) -%}
    (timezone('UTC', timezone('Pacific/Auckland', ({{ trading_date }})::timestamp))
        + (({{ trading_period }}) - 1) * interval 30 minute)
{%- endmacro %}

{#  The same instant as NZ wall-clock time (naive), for "hour of day" charts. #}
{% macro utc_to_nz(ts) -%}
    timezone('Pacific/Auckland', timezone('UTC', {{ ts }}))::timestamp
{%- endmacro %}
