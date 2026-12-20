-- How does rain change demand?
-- Demand depends heavily on the hour and on weekday vs weekend, so each hour is compared
-- with the average DRY hour of the same slot (same hour of day, same weekday/weekend).
-- demand_index = 1.00 means "as busy as a typical dry hour", 0.60 means 40% fewer trips.
with hourly as (
    select * from {{ ref('fct_hourly_mobility') }}
),

dry_baseline as (
    select
        is_weekend,
        hour_of_day,
        avg(taxi_trips) as taxi_baseline,
        avg(bike_trips) as bike_baseline
    from hourly
    where not is_wet_hour
    group by is_weekend, hour_of_day
),

indexed as (
    select
        h.precipitation_band,
        h.taxi_trips,
        h.bike_trips,
        {{ safe_divide('h.taxi_trips', 'b.taxi_baseline') }} as taxi_index,
        {{ safe_divide('h.bike_trips', 'b.bike_baseline') }} as bike_index
    from hourly as h
    join dry_baseline as b
        on h.is_weekend = b.is_weekend and h.hour_of_day = b.hour_of_day
)

select
    precipitation_band,
    count(*)                        as hours_observed,
    round(avg(taxi_trips), 1)       as avg_taxi_trips_per_hour,
    round(avg(bike_trips), 1)       as avg_bike_trips_per_hour,
    round(avg(taxi_index), 3)       as taxi_demand_index,
    round(avg(bike_index), 3)       as bike_demand_index
from indexed
group by precipitation_band
