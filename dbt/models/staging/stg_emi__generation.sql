-- One row per generating unit and trading period, in average MW.
with long as (
    {{ unpivot_trading_periods(source('raw', 'emi_generation'),
                               ['trading_date', 'poc_code', 'gen_code', 'fuel_code', 'tech_code']) }}
)

select
    l.poc_code as poc,
    l.gen_code,
    l.fuel_code,
    coalesce(f.fuel_group, 'other') as fuel_group,
    l.tech_code,
    l.trading_date,
    l.trading_period,
    {{ trading_period_start_utc('l.trading_date', 'l.trading_period') }} as period_start_utc,
    l.kwh,
    l.kwh / 500.0 as avg_mw  -- kWh in half an hour -> average MW
from long as l
left join {{ ref('fuel_codes') }} as f on f.fuel_code = l.fuel_code
