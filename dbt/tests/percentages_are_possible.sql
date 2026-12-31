select 'daily' as source, journeys_seen_percent as value from {{ ref('daily_coverage') }}
where journeys_seen_percent not between 0 and 100
union all
select 'route', on_time_percent from {{ ref('route_reliability') }} where on_time_percent not between 0 and 100
