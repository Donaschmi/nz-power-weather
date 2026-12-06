-- SCD type 2 invariant: exactly one open (current) version per price.
select poc, trading_date, trading_period, count(*) as current_rows
from {{ ref('snap_final_prices') }}
where dbt_valid_to is null
group by all
having count(*) <> 1
