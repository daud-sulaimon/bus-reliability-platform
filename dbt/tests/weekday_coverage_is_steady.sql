-- One weekday far below the others means its timetable is wrong, as on 21 September 2026.
{{ config(severity='warn') }}
select day, journeys_seen_percent
from {{ ref('daily_coverage') }}
where weekday(day) < 5
qualify journeys_seen_percent < max(journeys_seen_percent) over () - 10
