-- Coverage by day
select * from workspace.bus_reliability.daily_coverage order by day;

-- Routes that can be compared
select count(*) as routes, count_if(has_enough_data) as comparable from workspace.bus_reliability.route_reliability;

-- Least punctual routes with enough data
select agency_id, route, journeys_planned, journeys_seen_percent, minutes_late_median, minutes_late_p90, on_time_percent
from workspace.bus_reliability.route_reliability where has_enough_data order by on_time_percent limit 10;

-- Most punctual routes with enough data
select agency_id, route, journeys_planned, journeys_seen_percent, minutes_late_median, minutes_late_p90, on_time_percent
from workspace.bus_reliability.route_reliability where has_enough_data order by on_time_percent desc limit 5;

-- By hour
select * from workspace.bus_reliability.hourly_reliability order by day_type, due_hour;

-- Overall
select count(*) as calls, round(100 * avg(if(is_on_time, 1, 0)), 1) as on_time_percent,
  round(100 * avg(if(minutes_late < -1, 1, 0)), 1) as early_percent,
  round(100 * avg(if(minutes_late >= 6, 1, 0)), 1) as late_percent
from workspace.bus_reliability.measured_calls
