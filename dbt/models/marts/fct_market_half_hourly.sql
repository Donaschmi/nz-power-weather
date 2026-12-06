-- The modelling table at full resolution: one row per island and half hour,
-- with the island's benchmark price, demand, generation mix and weather.
--
-- Benchmarks: Otahuhu (OTA2201) for the North Island, Benmore (BEN2201) for
-- the South Island. Generation and demand arrive about five weeks after the
-- month, so recent rows have prices and weather but NULL volumes.
with prices as (
    select
        case poc when 'OTA2201' then 'NI' when 'BEN2201' then 'SI' end as island,
        period_start_utc,
        trading_date,
        trading_period,
        price_nzd_mwh,
        price_status
    from {{ ref('fct_spot_prices') }}
    where poc in ('OTA2201', 'BEN2201')
)

select
    p.island,
    p.period_start_utc,
    {{ utc_to_nz('p.period_start_utc') }} as period_start_nz,
    p.trading_date,
    p.trading_period,
    p.price_nzd_mwh,
    p.price_status,
    p.price_nzd_mwh >= {{ var('spike_threshold_nzd_mwh') }} as is_spike,
    d.demand_mw,
    g.generation_mw,
    g.hydro_mw,
    g.wind_mw,
    g.geothermal_mw,
    g.solar_mw,
    g.gas_mw + g.coal_mw + g.diesel_mw as thermal_mw,
    w.ni_load_temperature_c,
    w.si_load_temperature_c,
    case p.island when 'NI' then w.ni_load_temperature_c else w.si_load_temperature_c end as load_temperature_c,
    w.wind_farm_wind_100m_ms,
    w.catchment_precip_mm,
    w.load_shortwave_w_m2
from prices as p
left join {{ ref('int_demand__island_half_hourly') }} as d using (island, period_start_utc)
left join {{ ref('int_generation__island_half_hourly') }} as g using (island, period_start_utc)
-- weather is hourly: both half hours of an hour get that hour's values
left join {{ ref('int_weather__hourly_features') }} as w
    on w.valid_at = date_trunc('hour', p.period_start_utc)
