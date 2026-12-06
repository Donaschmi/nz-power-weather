-- Grid demand per island and half-hour, in average MW.
select
    n.island,
    d.period_start_utc,
    sum(d.avg_mw) as demand_mw,
    sum(d.avg_mw) filter (where d.connection_type = 'GD') as direct_connect_mw
from {{ ref('stg_emi__grid_export') }} as d
join {{ ref('stg_emi__nodes') }} as n on n.poc = d.poc
group by all
