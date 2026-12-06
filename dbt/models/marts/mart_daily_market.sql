-- One row per island and NZ trading day: the table behind the explorer,
-- the regime analysis and the forecasting models.
with daily as (
    select
        island,
        trading_date,
        avg(price_nzd_mwh) as avg_price_nzd_mwh,
        max(price_nzd_mwh) as max_price_nzd_mwh,
        quantile_cont(price_nzd_mwh, 0.5) as median_price_nzd_mwh,
        count(*) filter (where is_spike) as spike_periods,
        count(*) as trading_periods,
        bool_and(price_status = 'F') as prices_final,
        sum(demand_mw) / 2000 as demand_gwh,  -- MW over half an hour -> MWh, /1000 -> GWh
        sum(generation_mw) / 2000 as generation_gwh,
        sum(hydro_mw) / nullif(sum(generation_mw), 0) as hydro_share,
        sum(wind_mw) / nullif(sum(generation_mw), 0) as wind_share,
        sum(thermal_mw) / nullif(sum(generation_mw), 0) as thermal_share,
        avg(load_temperature_c) as load_temperature_c,
        min(load_temperature_c) as min_load_temperature_c,
        avg(wind_farm_wind_100m_ms) as wind_100m_ms,
        sum(catchment_precip_mm) / 2 as catchment_precip_mm,  -- each hour appears twice
        avg(load_shortwave_w_m2) as shortwave_w_m2
    from {{ ref('fct_market_half_hourly') }}
    group by island, trading_date
)

select
    d.*,
    -- Rain takes weeks to reach the lakes, so the useful signal is the total
    -- over the past four weeks, not today's.
    sum(d.catchment_precip_mm) over (
        partition by d.island order by d.trading_date
        range between interval 27 day preceding and current row
    ) as catchment_precip_28d_mm,
    s.storage_gwh,
    s.storage_anomaly_gwh,
    s.storage_anomaly_pct,
    s.storage_percentile,
    h.holiday_name is not null as is_public_holiday,
    dayofweek(d.trading_date) in (0, 6) as is_weekend,
    {{ nz_season('d.trading_date') }} as season,
    year(d.trading_date) as year,
    month(d.trading_date) as month
from daily as d
left join {{ ref('int_hydro__daily_storage') }} as s on s.storage_date = d.trading_date
left join {{ ref('nz_public_holidays') }} as h on h.holiday_date = d.trading_date
