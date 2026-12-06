-- One reading per lake and day (the last one if a day has several).
select
    lake_code,
    lake_name,
    island,
    observed_date,
    active_storage_mm3,
    lake_level_m,
    quality_code
from {{ source('raw', 'emi_hydro_storage') }}
where active_storage_mm3 is not null
qualify row_number() over (partition by lake_code, observed_date order by observed_time desc) = 1
