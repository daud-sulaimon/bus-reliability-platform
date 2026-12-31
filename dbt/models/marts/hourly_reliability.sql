-- How lateness changes through the day.

select
    day_type,
    due_hour,
    count(*) as calls_measured,
    round(percentile_approx(minutes_late, 0.5), 1) as minutes_late_median,
    round(percentile_approx(minutes_late, 0.9), 1) as minutes_late_p90,
    round(100 * avg(if(is_on_time, 1, 0)), 1) as on_time_percent
from {{ ref('measured_calls') }}
group by all
