-- Average price per node and month, with coordinates: the regional map.
-- The gap between nodes is the cost of moving power (losses and
-- congestion); it widens when the HVDC link or the North Island grid is
-- constrained.
select
    p.poc,
    n.node_name,
    n.island,
    n.region,
    n.latitude,
    n.longitude,
    date_trunc('month', p.trading_date)::date as month,
    avg(p.price_nzd_mwh) as avg_price_nzd_mwh,
    max(p.price_nzd_mwh) as max_price_nzd_mwh,
    count(*) as periods
from {{ ref('fct_spot_prices') }} as p
join {{ ref('int_nodes') }} as n using (poc)
where n.latitude is not null
group by all
