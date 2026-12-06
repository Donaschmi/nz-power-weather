-- The last few weeks of prices: the only ones that can still change, and
-- the input to the snap_final_prices snapshot.
select poc, trading_date, trading_period, price_nzd_mwh, price_status
from {{ ref('stg_emi__final_prices') }}
where trading_date >= (select max(trading_date) from {{ ref('stg_emi__final_prices') }})
    - {{ var('snapshot_window_days') }}
