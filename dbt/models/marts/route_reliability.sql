-- One row for each route. Only compare routes where has_enough_data is true.

with planned as (
    select agency_id, route, count(*) as journeys_planned, count_if(is_seen) as journeys_seen
    from {{ ref('journeys') }}
    where not is_sunday_timetable
    group by all
),

measured as (
    select
        agency_id,
        route,
        count(*) as calls_measured,
        round(percentile_approx(minutes_late, 0.5), 1) as minutes_late_median,
        round(percentile_approx(minutes_late, 0.9), 1) as minutes_late_p90,
        round(100 * avg(if(is_on_time, 1, 0)), 1) as on_time_percent
    from {{ ref('measured_calls') }}
    group by all
)

select
    planned.*,
    round(100 * journeys_seen / journeys_planned, 1) as journeys_seen_percent,
    coalesce(calls_measured, 0) as calls_measured,
    minutes_late_median,
    minutes_late_p90,
    on_time_percent,
    journeys_seen >= 100
    and journeys_seen / journeys_planned >= 0.75
    and coalesce(calls_measured, 0) >= 1000 as has_enough_data
from planned
left join measured using (agency_id, route)
