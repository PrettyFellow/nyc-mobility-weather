-- Taxi demand aggregated to the hour.
select
    pickup_hour                     as hour_at,
    count(*)                        as taxi_trips,
    sum(passenger_count)            as taxi_passengers,
    sum(total_amount)               as taxi_revenue,
    avg(trip_distance_mi)           as taxi_avg_distance_mi,
    avg(duration_min)               as taxi_avg_duration_min,
    avg(avg_speed_mph)              as taxi_avg_speed_mph,
    avg(tip_pct)                    as taxi_avg_tip_pct
from {{ ref('stg_taxi_trips') }}
group by pickup_hour
