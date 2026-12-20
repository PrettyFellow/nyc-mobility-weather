-- Citi Bike demand aggregated to the hour.
select
    started_hour                                        as hour_at,
    count(*)                                            as bike_trips,
    sum(case when is_member then 1 else 0 end)          as bike_member_trips,
    sum(case when is_ebike then 1 else 0 end)           as bike_ebike_trips,
    avg(duration_min)                                   as bike_avg_duration_min,
    avg(distance_km)                                    as bike_avg_distance_km
from {{ ref('stg_bike_trips') }}
group by started_hour
