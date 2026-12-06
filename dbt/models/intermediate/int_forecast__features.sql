-- Features for the next-day price forecast, one row per island and NZ day,
-- including tomorrow (where the weather forecast exists but prices do not).
--
-- Every feature is something known by the evening before the day being
-- forecast: yesterday's and last week's prices, rain over the past four
-- weeks, and the weather for the day itself (from the forecast for future
-- days, from the reanalysis for past days, see the README caveat).
with weather_daily as (
    select
        isl.island,
        {{ utc_to_nz('w.valid_at') }}::date as nz_date,
        avg(case isl.island when 'NI' then w.ni_load_temperature_c else w.si_load_temperature_c end)
            as load_temperature_c,
        avg(w.wind_farm_wind_100m_ms) as wind_100m_ms,
        sum(w.catchment_precip_mm) as catchment_precip_mm,
        avg(w.load_shortwave_w_m2) as shortwave_w_m2,
        count(*) as hours
    from {{ ref('int_weather__hourly_features') }} as w
    cross join (values ('NI'), ('SI')) as isl(island)
    group by all
),

weather_rolling as (
    select
        *,
        sum(catchment_precip_mm) over (
            partition by island order by nz_date
            range between interval 28 day preceding and interval 1 day preceding
        ) as catchment_precip_28d_mm
    from weather_daily
),

prices as (
    select
        island,
        trading_date,
        avg_price_nzd_mwh,
        -- mean of the 7 days before the day *after* this one, i.e. known the evening of trading_date
        avg(avg_price_nzd_mwh) over (
            partition by island order by trading_date
            range between interval 6 day preceding and current row
        ) as mean7_to_date
    from {{ ref('mart_daily_market') }}
    where trading_periods >= 46  -- complete days only
),

spine as (
    select w.*
    from weather_rolling as w
    where w.hours >= 23
      and w.nz_date >= (select min(trading_date) from prices)
      and w.nz_date <= (select max(trading_date) from prices) + 1
)

select
    s.island,
    s.nz_date as target_date,
    p.avg_price_nzd_mwh as actual_price_nzd_mwh,
    lag1.avg_price_nzd_mwh as price_lag1,
    lag7.avg_price_nzd_mwh as price_lag7,
    lag1.mean7_to_date as price_mean7,
    s.load_temperature_c,
    s.wind_100m_ms,
    s.shortwave_w_m2,
    s.catchment_precip_28d_mm,
    dayofweek(s.nz_date) as day_of_week,
    month(s.nz_date) as month,
    h.holiday_date is not null as is_public_holiday
from spine as s
left join prices as p on p.island = s.island and p.trading_date = s.nz_date
left join prices as lag1 on lag1.island = s.island and lag1.trading_date = s.nz_date - 1
left join prices as lag7 on lag7.island = s.island and lag7.trading_date = s.nz_date - 7
left join {{ ref('nz_public_holidays') }} as h on h.holiday_date = s.nz_date
