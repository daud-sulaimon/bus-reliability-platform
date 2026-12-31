-- The Sunday timetable rule should only catch buses that did not run. If many were seen, the rule is wrong.
select day, count(*) as marked, count_if(is_seen) as seen
from {{ ref('journeys') }}
where is_sunday_timetable
group by day
having seen > 0.05 * marked
