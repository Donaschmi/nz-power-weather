-- Every node that has prices, with what we know about it. The four
-- reference nodes are not in the supply points table (it lists metering
-- points, and these are pure transmission buses), so the seed fills them in.
with priced as (
    select distinct poc from {{ ref('stg_emi__final_prices') }}
)

select
    p.poc,
    coalesce(r.node_name, n.node_name) as node_name,
    coalesce(r.island, n.island) as island,
    coalesce(r.region, n.region) as region,
    n.zone,
    coalesce(r.latitude, n.latitude) as latitude,
    coalesce(r.longitude, n.longitude) as longitude,
    r.poc is not null as is_reference_node
from priced as p
left join {{ ref('reference_nodes') }} as r on r.poc = p.poc
left join {{ ref('stg_emi__nodes') }} as n on n.poc = p.poc
