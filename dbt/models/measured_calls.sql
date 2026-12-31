-- One row for each stop where lateness can be trusted.
--
-- The first stop in the area is left out: a bus often waits there, so the moment it was nearest the stop is not when it left.

select
    arrivals.day,
    arrivals.journey_id,
    journeys.agency_id,
    journeys.route,
    arrivals.call,
    arrivals.stop_id,
    arrivals.stop_name,
    arrivals.stop_lat,
    arrivals.stop_lon,
    from_utc_timestamp(arrivals.due_at, 'Europe/London') as due_at,
    hour(from_utc_timestamp(arrivals.due_at, 'Europe/London')) as due_hour,
    if(weekday(arrivals.day) < 5, 'weekday', 'weekend') as day_type,
    arrivals.minutes_late,
    arrivals.minutes_late >= {{ var('early_minutes') }}
    and arrivals.minutes_late < {{ var('late_minutes') }} as is_on_time
from {{ source('spark', 'arrivals') }} as arrivals
inner join {{ ref('journeys') }} as journeys using (day, journey_id)
where arrivals.call > 1 and not journeys.is_sunday_timetable
