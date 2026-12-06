-- Average benchmark price by island, month of the year and NZ hour of day:
-- the shape of the day (morning and evening peaks) and how it changes with
-- the seasons.
select
    island,
    month(period_start_nz) as month,
    hour(period_start_nz) as hour_nz,
    avg(price_nzd_mwh) as avg_price_nzd_mwh,
    avg(is_spike::int) as spike_share,
    count(*) as periods
from {{ ref('fct_market_half_hourly') }}
group by all
