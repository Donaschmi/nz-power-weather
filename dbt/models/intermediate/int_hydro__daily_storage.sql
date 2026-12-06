-- National hydro storage per day, in GWh, and how it compares with the
-- same day of the year in other years.
--
-- Lakes report on different days, so each lake's last reading is carried
-- forward (for at most 10 days) onto a daily calendar before summing.
-- Mm3 become GWh through each lake's approximate specific yield (seed
-- hydro_lakes): the energy a cubic metre makes on its way through every
-- downstream station. The anomaly is robust to errors in those factors,
-- because the same factor scales both sides of the comparison.
with lakes as (
    select s.lake_code, s.observed_date, s.active_storage_mm3 * l.gwh_per_mm3 as storage_gwh
    from {{ ref('stg_emi__hydro_storage') }} as s
    join {{ ref('hydro_lakes') }} as l using (lake_code)
    where l.is_storage_lake
),

calendar as (
    select unnest(generate_series(
        (select min(observed_date) from lakes),
        (select max(observed_date) from lakes),
        interval 1 day))::date as storage_date
),

lake_days as (
    select c.storage_date, l.lake_code, l.storage_gwh, l.observed_date
    from calendar as c
    cross join (select distinct lake_code from lakes) as k
    asof left join lakes as l
        on l.lake_code = k.lake_code and l.observed_date <= c.storage_date
),

national as (
    select
        storage_date,
        sum(storage_gwh) as storage_gwh,
        count(*) as lakes_reporting
    from lake_days
    where storage_date - observed_date <= 10
    group by storage_date
),

complete as (
    -- only days where every storage lake has a recent reading
    select * from national
    where lakes_reporting = (select count(distinct lake_code) from lakes)
)

select
    storage_date,
    storage_gwh,
    avg(storage_gwh) over (partition by dayofyear(storage_date)) as mean_storage_gwh_for_day,
    storage_gwh - avg(storage_gwh) over (partition by dayofyear(storage_date)) as storage_anomaly_gwh,
    storage_gwh / avg(storage_gwh) over (partition by dayofyear(storage_date)) - 1 as storage_anomaly_pct,
    percent_rank() over (partition by dayofyear(storage_date) order by storage_gwh) as storage_percentile
from complete
