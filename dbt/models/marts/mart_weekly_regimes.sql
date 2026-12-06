-- Do calm, cold, dry weeks cause price spikes?
--
-- Each week is compared with the same calendar month in other years (a
-- z-score), so "cold" means cold for June, not cold compared with January.
--   calm: wind at the wind farms below normal
--   cold: temperature at the load centres below normal
--   dry:  rain over the hydro headwaters in the past four weeks below normal
with weekly as (
    select
        island,
        date_trunc('week', trading_date)::date as week_start,
        month(min(trading_date)) as month,
        year(min(trading_date)) as year,
        avg(avg_price_nzd_mwh) as avg_price_nzd_mwh,
        max(max_price_nzd_mwh) as max_price_nzd_mwh,
        sum(spike_periods) as spike_periods,
        sum(trading_periods) as trading_periods,
        avg(wind_100m_ms) as wind_100m_ms,
        avg(load_temperature_c) as load_temperature_c,
        avg(catchment_precip_28d_mm) as catchment_precip_28d_mm,
        avg(storage_anomaly_pct) as storage_anomaly_pct
    from {{ ref('mart_daily_market') }}
    group by island, week_start
    having count(*) = 7  -- complete weeks only
),

scored as (
    select
        *,
        (wind_100m_ms - avg(wind_100m_ms) over m) / nullif(stddev(wind_100m_ms) over m, 0) as wind_z,
        (load_temperature_c - avg(load_temperature_c) over m) / nullif(stddev(load_temperature_c) over m, 0) as temperature_z,
        (catchment_precip_28d_mm - avg(catchment_precip_28d_mm) over m)
            / nullif(stddev(catchment_precip_28d_mm) over m, 0) as precip_z,
        avg(avg_price_nzd_mwh) over m as month_avg_price_nzd_mwh
    from weekly
    window m as (partition by island, month)
)

select
    *,
    wind_z < {{ var('regime_z_threshold') }} as is_calm,
    temperature_z < {{ var('regime_z_threshold') }} as is_cold,
    precip_z < {{ var('regime_z_threshold') }} as is_dry,
    (wind_z < {{ var('regime_z_threshold') }})::int
        + (temperature_z < {{ var('regime_z_threshold') }})::int
        + (precip_z < {{ var('regime_z_threshold') }})::int as stress_count,
    concat_ws(' + ',
        case when wind_z < {{ var('regime_z_threshold') }} then 'calm' end,
        case when temperature_z < {{ var('regime_z_threshold') }} then 'cold' end,
        case when precip_z < {{ var('regime_z_threshold') }} then 'dry' end) as regime,
    avg_price_nzd_mwh / month_avg_price_nzd_mwh - 1 as price_vs_month_norm,
    spike_periods > 0 as had_spike
from scored
