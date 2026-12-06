-- Energy delivered from the grid to networks (GN) and direct-connect
-- customers such as the Tiwai smelter (GD), per exit point and period.
-- Generator offtake (GG) and injection (flow I) are not demand.
with long as (
    {{ unpivot_trading_periods(source('raw', 'emi_grid_export'),
                               ['trading_date', 'poc', 'nwk_code', 'generation_type', 'trader', 'status', 'flow_direction', 'unit_measure']) }}
)

select
    poc,
    nwk_code,
    generation_type as connection_type,
    trader,
    status,
    trading_date,
    trading_period,
    {{ trading_period_start_utc('trading_date', 'trading_period') }} as period_start_utc,
    kwh,
    kwh / 500.0 as avg_mw
from long
where flow_direction = 'X'
  and generation_type in ('GN', 'GD')
  and unit_measure = 'kWh'
