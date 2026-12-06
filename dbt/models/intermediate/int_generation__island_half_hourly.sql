-- Generation per island and half-hour, one column per fuel group (average MW).
select
    n.island,
    g.period_start_utc,
    sum(g.avg_mw) as generation_mw,
    {% for fuel in ['hydro', 'wind', 'geothermal', 'solar', 'gas', 'coal', 'diesel', 'battery', 'other'] %}
    coalesce(sum(g.avg_mw) filter (where g.fuel_group = '{{ fuel }}'), 0) as {{ fuel }}_mw,
    {% endfor %}
from {{ ref('stg_emi__generation') }} as g
join {{ ref('stg_emi__nodes') }} as n on n.poc = g.poc
group by all
