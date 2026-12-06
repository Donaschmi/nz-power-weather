{{ config(severity='warn') }}
-- A forecast that cannot beat "tomorrow = today" is not worth publishing.
-- Warn rather than fail: a calm stretch can make the naive baseline hard to beat.
select *
from {{ ref('mart_forecast_scores') }}
where method = 'model' and period = 'all' and skill_vs_naive <= 0
