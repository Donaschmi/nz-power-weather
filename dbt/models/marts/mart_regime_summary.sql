-- The answer to "do calm, cold, dry weeks cause price spikes?", one row per
-- island and number of stress factors (0-3), plus each single regime.
with r as (select * from {{ ref('mart_weekly_regimes') }} where wind_z is not null and precip_z is not null)

select
    island,
    'stress factors: ' || stress_count as grouping,
    stress_count as sort_key,
    count(*) as weeks,
    avg(avg_price_nzd_mwh) as avg_price_nzd_mwh,
    avg(price_vs_month_norm) as avg_price_vs_month_norm,
    avg(had_spike::int) as share_of_weeks_with_spikes,
    sum(spike_periods) / sum(trading_periods) as spike_period_share
from r
group by all

union all

select
    island,
    coalesce(nullif(regime, ''), 'normal') as grouping,
    10 + stress_count as sort_key,
    count(*),
    avg(avg_price_nzd_mwh),
    avg(price_vs_month_norm),
    avg(had_spike::int),
    sum(spike_periods) / sum(trading_periods)
from r
group by all
