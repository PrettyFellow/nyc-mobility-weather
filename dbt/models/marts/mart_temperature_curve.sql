-- Demand by 5 °C temperature band, dry hours only (so rain doesn't blur the effect),
-- indexed against the same hour-of-day / weekday slot like mart_weather_impact.
with hourly as (
    select * from {{ ref('fct_hourly_mobility') }} where not is_wet_hour
),

baseline as (
    select is_weekend, hour_of_day,
           avg(taxi_trips) as taxi_baseline, avg(bike_trips) as bike_baseline
    from hourly
    group by is_weekend, hour_of_day
)

select
    h.temperature_band_c,
    count(*)                                                        as hours_observed,
    round(avg({{ safe_divide('h.taxi_trips', 'b.taxi_baseline') }}), 3) as taxi_demand_index,
    round(avg({{ safe_divide('h.bike_trips', 'b.bike_baseline') }}), 3) as bike_demand_index
from hourly as h
join baseline as b
    on h.is_weekend = b.is_weekend and h.hour_of_day = b.hour_of_day
group by h.temperature_band_c
