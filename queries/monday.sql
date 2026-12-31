-- 1. Which operators planned more on Monday 21 than Tuesday 22 September?
with j as (
  select day, agency_id, journey_id, first(route_short_name) as route
  from workspace.bus_reliability.planned_calls
  where day in ('2026-09-21', '2026-09-22')
  group by all
)
select agency_id,
  count_if(day = '2026-09-21') as monday, count_if(day = '2026-09-22') as tuesday
from j group by agency_id having monday <> tuesday order by monday - tuesday desc limit 15;

-- 2. For those operators, how many journeys start at the same stop and time on the same route?
with t as (
  select day, agency_id, route_short_name, journey_id,
    min_by(stop_id, call) as first_stop, min(due) as first_due,
    max_by(stop_id, call) as last_stop, max(due) as last_due, count(distinct call) as calls
  from workspace.bus_reliability.planned_calls group by all
),
g as (
  select *, count(*) over (partition by day, agency_id, route_short_name, first_stop, first_due) as same_start,
    count(*) over (partition by day, agency_id, route_short_name, first_stop, first_due, last_stop, last_due) as same_ends
  from t
)
select day, count(*) as journeys, count_if(same_start > 1) as share_a_start,
  count_if(same_ends > 1) as share_start_and_end
from g group by day order by day;

-- 3. How are Monday's services scheduled?
select c.day, t.agency_id, c.start_date, c.end_date, count(distinct t.journey_id) as journeys,
  count(distinct a.journey_id) as seen
from (select distinct day, trip_id, journey_id, agency_id from workspace.bus_reliability.planned_calls) t
join read_files('/Volumes/workspace/bus_reliability/raw/trips', format => 'parquet') r on r.trip_id = t.trip_id and r.day = t.day
join read_files('/Volumes/workspace/bus_reliability/raw/calendar', format => 'parquet') c on c.service_id = r.service_id and c.day = r.day
left join (select distinct day, journey_id from workspace.bus_reliability.arrivals) a on a.day = t.day and a.journey_id = t.journey_id
where t.day in ('2026-09-21', '2026-09-22')
group by all having journeys > 100 order by t.agency_id, c.day, journeys desc limit 60;

-- 4. Routes with the biggest Monday excess
with j as (
  select distinct p.day, p.agency_id, p.route_short_name as route, p.journey_id, a.journey_id is not null as seen
  from workspace.bus_reliability.planned_calls p
  left join (select distinct day, journey_id from workspace.bus_reliability.arrivals) a on a.day = p.day and a.journey_id = p.journey_id
  where p.day in ('2026-09-21', '2026-09-22')
)
select agency_id, route, count_if(day = '2026-09-21') as mon, count_if(day = '2026-09-21' and seen) as mon_seen,
  count_if(day = '2026-09-22') as tue, count_if(day = '2026-09-22' and seen) as tue_seen
from j group by all order by mon - tue desc limit 20
