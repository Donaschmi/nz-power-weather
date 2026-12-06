-- One row per grid node (POC). The supply points table has a row per
-- network supply point, several per node; keep the newest current one with
-- coordinates.
select
    poc,
    description as node_name,
    island,
    zone,
    region,
    latitude,
    longitude
from {{ source('raw', 'emi_network_supply_points') }}
where island in ('NI', 'SI')
qualify row_number() over (
    partition by poc
    order by current_flag desc, (latitude is not null) desc, start_date desc nulls last, nsp
) = 1
