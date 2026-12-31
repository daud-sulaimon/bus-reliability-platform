-- Monday journeys left out, and how many of them ran after all
select day, count(*) as left_out, count_if(is_seen) as seen from workspace.bus_reliability.journeys where is_sunday_timetable group by day order by day;

-- Reports by hour on days that measured fewer stops, beside the day before or after
select hour(from_utc_timestamp(timestamp_seconds(timestamp), 'Europe/London')) as hour,
  count_if(d = '2026-09-09') as sep_09, count_if(d = '2026-09-10') as sep_10, count_if(d = '2026-09-15') as sep_15, count_if(d = '2026-09-16') as sep_16,
  count_if(d = '2026-09-29') as sep_29, count_if(d = '2026-09-30') as sep_30
from (select *, to_date(from_utc_timestamp(timestamp_seconds(timestamp), 'Europe/London')) as d from workspace.bus_reliability.positions)
where d in ('2026-09-09', '2026-09-10', '2026-09-15', '2026-09-16', '2026-09-29', '2026-09-30') group by all order by hour;

-- 7 and 8 September: which operators have more on Monday?
select agency_id, count_if(day = '2026-09-07' and not is_sunday_timetable) as mon, count_if(day = '2026-09-07' and not is_sunday_timetable and is_seen) as mon_seen,
  count_if(day = '2026-09-08') as tue, count_if(day = '2026-09-08' and is_seen) as tue_seen
from workspace.bus_reliability.journeys where day in ('2026-09-07', '2026-09-08') group by all order by mon desc limit 12
