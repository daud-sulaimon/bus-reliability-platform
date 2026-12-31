-- How much of each day could be measured. Read this before any other result.

select
    day,
    count(*) as journeys_listed,
    count_if(is_sunday_timetable) as journeys_not_meant_for_today,
    count_if(not is_sunday_timetable) as journeys_planned,
    count_if(is_seen and not is_sunday_timetable) as journeys_seen,
    round(100 * count_if(is_seen and not is_sunday_timetable) / count_if(not is_sunday_timetable), 1)
        as journeys_seen_percent
from {{ ref('journeys') }}
group by day
