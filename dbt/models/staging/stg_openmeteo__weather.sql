-- One row per weather point and UTC hour. Reanalysis (archive) wins over the
-- forecast wherever both exist; the forecast only fills the last few days
-- and the days ahead.
select
    point_id,
    valid_at,
    source,
    temperature_2m as temperature_c,
    wind_speed_10m as wind_speed_10m_ms,
    wind_speed_100m as wind_speed_100m_ms,
    precipitation as precipitation_mm,
    shortwave_radiation as shortwave_w_m2
from {{ source('raw', 'openmeteo_weather') }}
qualify row_number() over (
    partition by point_id, valid_at
    order by case source when 'archive' then 0 else 1 end
) = 1
