-- Why does Monday 21 September 2026 list about 1,400 more journeys than Tuesday? All are from one operator, and
-- half of its Monday-only journeys were never seen. Are those the Sunday timetable, meant for bank holidays?
with t as (
  select day, agency_id, route_short_name as route, journey_id, min_by(stop_id, call) as first_stop,
    date_format(from_utc_timestamp(timestamp_seconds(min(due)), 'Europe/London'), 'HH:mm') as starts
  from workspace.bus_reliability.planned_calls where agency_id = 'OP736' group by all
),
m as (
  select t.*, a.journey_id is not null as seen,
    exists (select 1 from t s where s.day = '2026-09-27' and s.route = t.route and s.first_stop = t.first_stop and s.starts = t.starts) as on_sunday,
    exists (select 1 from t s where s.day = '2026-09-22' and s.route = t.route and s.first_stop = t.first_stop and s.starts = t.starts) as on_tuesday
  from t left join (select distinct day, journey_id from workspace.bus_reliability.arrivals) a
    on a.day = t.day and a.journey_id = t.journey_id
  where t.day = '2026-09-21'
)
select on_sunday, on_tuesday, count(*) as journeys, count_if(seen) as seen from m group by all order by journeys desc;

-- Sunday 27 September, for comparison
select count(distinct journey_id) as journeys from workspace.bus_reliability.planned_calls
where agency_id = 'OP736' and day = '2026-09-27'
