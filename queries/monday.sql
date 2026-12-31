-- 1. Every operator with a different number of journeys on Monday 21 and Tuesday 22 September
with j as (
  select distinct day, agency_id, journey_id from workspace.bus_reliability.planned_calls
  where day in ('2026-09-21', '2026-09-22')
)
select agency_id,
  count_if(day = '2026-09-21') as monday, count_if(day = '2026-09-22') as tuesday
from j group by agency_id having monday <> tuesday order by monday - tuesday desc;

-- 2. That operator's journeys by the weekdays their service runs, and whether a one-off change added them
with t as (
  select distinct day, trip_id, journey_id from workspace.bus_reliability.planned_calls
  where agency_id = 'OP736' and day in ('2026-09-21', '2026-09-22')
),
r as (select day, trip_id, service_id from read_files('/Volumes/workspace/bus_reliability/raw/trips', format => 'parquet')),
c as (
  select day, service_id, concat(monday, tuesday, wednesday, thursday, friday, saturday, sunday) as weekdays, start_date, end_date
  from read_files('/Volumes/workspace/bus_reliability/raw/calendar', format => 'parquet')
),
x as (
  select day, service_id, exception_type
  from read_files('/Volumes/workspace/bus_reliability/raw/calendar_dates', format => 'parquet')
  where date = date_format(day, 'yyyyMMdd')
),
a as (select distinct day, journey_id from workspace.bus_reliability.arrivals)
select t.day, c.weekdays, c.start_date, c.end_date, x.exception_type as one_off, count(distinct t.journey_id) as journeys,
  count(distinct a.journey_id) as seen
from t join r on r.day = t.day and r.trip_id = t.trip_id
left join c on c.day = r.day and c.service_id = r.service_id
left join x on x.day = r.day and x.service_id = r.service_id
left join a on a.day = t.day and a.journey_id = t.journey_id
group by all order by t.day, journeys desc;

-- 3. One route, one stop, one hour: what do the unseen Monday journeys look like?
with p as (
  select p.day, p.trip_id, p.journey_id, p.stop_name, from_utc_timestamp(timestamp_seconds(p.due), 'Europe/London') as due,
    p.stop_id, a.journey_id is not null as seen
  from workspace.bus_reliability.planned_calls p
  left join (select distinct day, journey_id from workspace.bus_reliability.arrivals) a on a.day = p.day and a.journey_id = p.journey_id
  where p.route_short_name = '76' and p.agency_id = 'OP736' and p.day in ('2026-09-21', '2026-09-22') and p.call = 1
)
select day, stop_name, date_format(due, 'HH:mm') as due, seen, count(*) as listed from p
where hour(due) between 10 and 11 group by all order by day, stop_name, due
