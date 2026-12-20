-- Taxi pickups per zone per day, with the share of trips that started in a wet hour.
select
    f.date_key,
    f.pickup_zone_key                                   as zone_key,
    z.zone_name,
    z.borough,
    z.is_airport,
    count(*)                                            as trips,
    round(sum(f.total_amount), 2)                       as revenue,
    round(avg(f.tip_pct), 2)                            as avg_tip_pct,
    round(avg(f.trip_distance_mi), 2)                   as avg_distance_mi,
    round(avg(case when w.is_wet_hour then 1.0 else 0.0 end), 3) as wet_hour_share
from {{ ref('fct_taxi_trips') }} as f
join {{ ref('dim_zone') }} as z on f.pickup_zone_key = z.zone_key
left join {{ ref('stg_weather_hourly') }} as w on f.hour_at = w.observed_at
group by f.date_key, f.pickup_zone_key, z.zone_name, z.borough, z.is_airport
