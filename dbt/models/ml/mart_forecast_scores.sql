-- How good is the next-day forecast? Error of the model and both baselines
-- on exactly the same days, per island, overall and per year.
-- skill = 1 - MAE(model) / MAE(baseline): above 0 beats the baseline.
with scored as (
    select *
    from {{ ref('ml_price_forecast') }}
    where not is_future
      and pred_naive is not null
      and pred_seasonal_naive is not null
),

long as (
    unpivot scored
    on pred_model, pred_naive, pred_seasonal_naive
    into name method value predicted
),

errors as (
    select
        island,
        year(target_date)::varchar as period,
        replace(method, 'pred_', '') as method,
        abs(predicted - actual_price_nzd_mwh) as abs_error,
        (predicted - actual_price_nzd_mwh) ^ 2 as sq_error
    from long
    union all
    select island, 'all', replace(method, 'pred_', ''),
           abs(predicted - actual_price_nzd_mwh), (predicted - actual_price_nzd_mwh) ^ 2
    from long
),

agg as (
    select island, period, method, count(*) as days, avg(abs_error) as mae, sqrt(avg(sq_error)) as rmse
    from errors
    group by all
)

select
    a.*,
    1 - a.mae / n.mae as skill_vs_naive,
    1 - a.mae / s.mae as skill_vs_seasonal_naive
from agg as a
join agg as n on n.island = a.island and n.period = a.period and n.method = 'naive'
join agg as s on s.island = a.island and s.period = a.period and s.method = 'seasonal_naive'
