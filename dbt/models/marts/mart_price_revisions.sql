-- How much do prices move between interim and final? One row per trading
-- date, built from the price snapshot: every price with more than one
-- version was revised.
with versions as (
    select
        poc,
        trading_date,
        trading_period,
        price_nzd_mwh,
        price_status,
        dbt_valid_from,
        row_number() over w as version_no,
        count(*) over (partition by poc, trading_date, trading_period) as n_versions
    from {{ ref('snap_final_prices') }}
    window w as (partition by poc, trading_date, trading_period order by dbt_valid_from)
),

first_last as (
    select
        poc,
        trading_date,
        trading_period,
        n_versions,
        max(price_nzd_mwh) filter (where version_no = 1) as first_price,
        max(price_status) filter (where version_no = 1) as first_status,
        max(price_nzd_mwh) filter (where version_no = n_versions) as latest_price,
        max(price_status) filter (where version_no = n_versions) as latest_status
    from versions
    group by all
)

select
    trading_date,
    count(*) as prices_tracked,
    count(*) filter (where n_versions > 1) as prices_revised,
    count(*) filter (where first_status = 'I' and latest_status = 'F') as interim_to_final,
    avg(abs(latest_price - first_price)) filter (where n_versions > 1) as mean_abs_change_nzd_mwh,
    max(abs(latest_price - first_price)) as max_abs_change_nzd_mwh
from first_last
group by trading_date
