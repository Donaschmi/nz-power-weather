-- Every complete trading day has 48 periods, or 46 / 50 when daylight saving
-- starts / ends. Anything else means a truncated file or a bad load.
-- The latest day is skipped: it can be a partial interim file.
with days as (
    select poc, trading_date, count(*) as periods
    from {{ ref('fct_spot_prices') }}
    where poc in (select poc from {{ ref('reference_nodes') }})
      and trading_date < (select max(trading_date) from {{ ref('fct_spot_prices') }})
    group by all
),

expected as (
    select
        trading_date,
        -- hours in the local day: 23 when the clocks go forward, 25 when back
        2 * date_diff('hour',
            timezone('Pacific/Auckland', trading_date::timestamp),
            timezone('Pacific/Auckland', (trading_date + 1)::timestamp)) as periods
    from (select distinct trading_date from days)
)

select d.*, e.periods as expected_periods
from days as d
join expected as e using (trading_date)
where d.periods <> e.periods
