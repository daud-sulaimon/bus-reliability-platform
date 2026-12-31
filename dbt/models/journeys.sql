-- One row for each journey planned each day, and whether it was seen.
--
-- One operator's Monday also lists its Sunday timetable, probably for bank holidays. On 21 September 2026 that
-- added 1,345 journeys, of which 2 were seen. See queries/monday.sql. They are kept but marked, by this rule:
-- the journey starts as one does on a Sunday, and none does on the day after.

with planned as (
    select
        day,
        journey_id,
        agency_id,
        route_short_name as route,
        min_by(stop_id, call) as first_stop_id,
        from_utc_timestamp(timestamp_seconds(min(due)), 'Europe/London') as starts_at,
        count(distinct call) as calls_planned
    from {{ source('spark', 'planned_calls') }}
    group by all
),

starts as (
    select distinct day, agency_id, route, first_stop_id, date_format(starts_at, 'HH:mm') as start_time
    from planned
),

sundays as (
    select distinct agency_id, route, first_stop_id, start_time, true as on_sunday
    from starts
    where weekday(day) = 6
),

seen as (
    select day, journey_id, count(*) as calls_seen
    from {{ source('spark', 'arrivals') }}
    group by all
)

select
    planned.*,
    coalesce(seen.calls_seen, 0) as calls_seen,
    seen.journey_id is not null as is_seen,
    weekday(planned.day) = 0
    and coalesce(sundays.on_sunday, false)
    and tomorrow.day is null
    and next_day.day is not null as is_sunday_timetable
from planned
left join seen using (day, journey_id)
left join sundays
    on planned.agency_id = sundays.agency_id
    and planned.route = sundays.route
    and planned.first_stop_id = sundays.first_stop_id
    and date_format(planned.starts_at, 'HH:mm') = sundays.start_time
left join starts as tomorrow
    on tomorrow.day = date_add(planned.day, 1)
    and planned.agency_id = tomorrow.agency_id
    and planned.route = tomorrow.route
    and planned.first_stop_id = tomorrow.first_stop_id
    and date_format(planned.starts_at, 'HH:mm') = tomorrow.start_time
left join (select distinct day from starts) as next_day
    on next_day.day = date_add(planned.day, 1)
