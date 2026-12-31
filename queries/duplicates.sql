-- Are any journeys still counted twice? Look for the same route leaving the same stop at the same minute.
with j as (
  select p.day, p.agency_id, p.route_short_name as route, p.journey_id, min(p.due) as starts, max(p.due) as ends,
    min_by(p.stop_id, p.call) as first_stop, max_by(p.stop_id, p.call) as last_stop, count(distinct p.call) as calls, count(distinct p.trip_id) as trips
  from workspace.bus_reliability.planned_calls p group by all
),
v as (select day, journey_id, min(vehicle_id) as vehicle, count(distinct vehicle_id) as vehicles from workspace.bus_reliability.arrivals group by all),
pairs as (
  select a.day, a.route, a.last_stop = b.last_stop as same_end_stop, a.ends = b.ends as same_end_time, a.calls = b.calls as same_calls,
    case when va.vehicle is null and vb.vehicle is null then 'neither seen' when va.vehicle is null or vb.vehicle is null then 'one seen'
      when va.vehicle = vb.vehicle then 'same bus' else 'different buses' end as buses
  from j a join j b on a.day = b.day and a.agency_id = b.agency_id and a.route = b.route and a.starts = b.starts
    and a.first_stop = b.first_stop and a.journey_id < b.journey_id
  left join v va on va.day = a.day and va.journey_id = a.journey_id
  left join v vb on vb.day = b.day and vb.journey_id = b.journey_id
)
select day, buses, same_end_stop, same_end_time, same_calls, count(*) as pairs from pairs where day in ('2026-09-21','2026-09-23') group by all order by day, pairs desc;

-- Journeys with more than one bus
select vehicles, count(*) as journeys from (select day, journey_id, count(distinct vehicle_id) as vehicles from workspace.bus_reliability.arrivals group by all) group by all order by vehicles;

-- How many stops do route 21 journeys have in the area?
select route_short_name, call, stop_name, count(distinct day, journey_id) as journeys from workspace.bus_reliability.planned_calls
where agency_id = 'OP736' and route_short_name = '21' group by all order by journeys desc limit 8;

-- Early running by place in the journey
select least(call, 40) div 5 * 5 as call_from, count(*) as calls, round(100 * avg(if(minutes_late < -1, 1, 0)), 1) as early_percent,
  round(percentile_approx(minutes_late, 0.5), 1) as median from workspace.bus_reliability.measured_calls group by all order by call_from
