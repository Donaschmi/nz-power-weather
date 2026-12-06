-- One row per grid node and trading period, with the period's start in UTC.
select
    poc,
    trading_date,
    trading_period,
    {{ trading_period_start_utc('trading_date', 'trading_period') }} as period_start_utc,
    price_nzd_mwh,
    price_status,
    _loaded_at as loaded_at
from {{ source('raw', 'emi_final_prices') }}
