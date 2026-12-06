{{
    config(
        materialized='incremental',
        incremental_strategy='delete+insert',
        unique_key=['poc', 'trading_date'],
        on_schema_change='append_new_columns',
    )
}}

-- Every node, every half hour, since 2020: about 300 nodes x 48 periods x
-- 365 days, roughly 5 million rows a year.
--
-- Incremental, because rebuilding years of node prices on every run is
-- wasted work when only the last few days can change. Each run deletes and
-- re-inserts the trailing `lookback_days` of trading dates. That window is
-- what picks up interim prices turning final: a merge on only "new" dates
-- would keep the interim values forever.
--
-- delete+insert on (poc, trading_date) rather than merge on the half-hour:
-- it replaces whole days, so a period that disappears from a revised file
-- disappears here too, and it is cheaper than a row-by-row merge in DuckDB.

select
    p.poc,
    p.trading_date,
    p.trading_period,
    p.period_start_utc,
    {{ utc_to_nz('p.period_start_utc') }} as period_start_nz,
    p.price_nzd_mwh,
    p.price_status,
    n.island
from {{ ref('stg_emi__final_prices') }} as p
left join {{ ref('int_nodes') }} as n using (poc)
{% if is_incremental() %}
where p.trading_date >= (select max(trading_date) from {{ this }}) - {{ var('lookback_days') }}
{% endif %}
