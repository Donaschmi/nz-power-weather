{{ config(severity='warn') }}
-- New Zealand uses about 40 TWh a year, 100-130 GWh a day. A complete day
-- far outside that range points at a unit or join error.
select trading_date, sum(demand_gwh) as national_demand_gwh
from {{ ref('mart_daily_market') }}
where demand_gwh is not null
group by trading_date
having sum(demand_gwh) not between 60 and 180
