-- Weather per UTC hour, condensed to the few signals that move prices:
--
-- * temperature at the load centres of each island (heating demand),
-- * wind at hub height over the wind farm clusters (wind output),
-- * rain over the hydro headwaters (future lake inflows), averaged over the
--   catchment points so it reads as millimetres of rain,
-- * sunshine at the load centres (rooftop and grid solar).
with w as (
    select w.*, p.role, p.island
    from {{ ref('stg_openmeteo__weather') }} as w
    join {{ ref('weather_points') }} as p using (point_id)
)

select
    valid_at,
    avg(temperature_c) filter (where role = 'load' and island = 'NI') as ni_load_temperature_c,
    avg(temperature_c) filter (where role = 'load' and island = 'SI') as si_load_temperature_c,
    avg(temperature_c) filter (where role = 'load') as load_temperature_c,
    avg(wind_speed_100m_ms) filter (where role = 'wind') as wind_farm_wind_100m_ms,
    avg(precipitation_mm) filter (where role = 'hydro' and island = 'SI') as si_catchment_precip_mm,
    avg(precipitation_mm) filter (where role = 'hydro' and island = 'NI') as ni_catchment_precip_mm,
    avg(precipitation_mm) filter (where role = 'hydro') as catchment_precip_mm,
    avg(shortwave_w_m2) filter (where role = 'load') as load_shortwave_w_m2,
    bool_or(source = 'forecast') as includes_forecast
from w
group by valid_at
