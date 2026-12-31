select * from {{ ref('route_reliability') }} where has_enough_data and on_time_percent is null
