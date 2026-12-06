-- The "dry year" story: weekly hydro storage against price.
-- When the lakes run low, hydro generators value their remaining water
-- higher (the water value), offer it at higher prices, and gas and coal set
-- the price more often.
select
    island,
    date_trunc('week', trading_date)::date as week_start,
    year(date_trunc('week', trading_date)) as year,
    avg(avg_price_nzd_mwh) as avg_price_nzd_mwh,
    avg(storage_gwh) as storage_gwh,
    avg(storage_anomaly_pct) as storage_anomaly_pct,
    avg(storage_percentile) as storage_percentile,
    avg(catchment_precip_28d_mm) as catchment_precip_28d_mm,
    avg(thermal_share) as thermal_share,
    avg(hydro_share) as hydro_share
from {{ ref('mart_daily_market') }}
group by all
