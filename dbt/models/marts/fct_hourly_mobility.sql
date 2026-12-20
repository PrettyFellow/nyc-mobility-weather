-- Grain: one row per hour. Joins taxi demand, bike demand and the weather of that hour.
-- This is the main table for the analysis.
with weather as (
    select * from {{ ref('stg_weather_hourly') }}
),

hours as (
    select
        w.observed_at                                   as hour_at,
        {{ date_key('w.observed_date') }}               as date_key,
        extract(hour from w.observed_at)                as hour_of_day,
        d.day_of_week,
        d.day_name,
        d.is_weekend,
        w.month,
        w.temperature_c,
        w.feels_like_c,
        w.humidity_pct,
        w.precipitation_mm,
        w.snowfall_cm,
        w.wind_speed_kmh,
        w.cloud_cover_pct,
        w.weather_code,
        wc.condition_group,
        w.is_wet_hour,
        case
            when w.precipitation_mm < 0.1 then '0 dry'
            when w.precipitation_mm < 2.5 then '1 light rain (<2.5 mm/h)'
            when w.precipitation_mm < 7.6 then '2 moderate rain (2.5-7.6 mm/h)'
            else '3 heavy rain (>=7.6 mm/h)'
        end                                             as precipitation_band,
        cast(floor(w.temperature_c / 5) * 5 as int)     as temperature_band_c
    from weather as w
    join {{ ref('dim_date') }} as d
        on {{ date_key('w.observed_date') }} = d.date_key
    left join {{ ref('dim_weather_condition') }} as wc
        on w.weather_code = wc.weather_code
)

select
    h.*,
    coalesce(t.taxi_trips, 0)           as taxi_trips,
    coalesce(t.taxi_passengers, 0)      as taxi_passengers,
    coalesce(t.taxi_revenue, 0)         as taxi_revenue,
    t.taxi_avg_distance_mi,
    t.taxi_avg_duration_min,
    t.taxi_avg_speed_mph,
    t.taxi_avg_tip_pct,
    coalesce(b.bike_trips, 0)           as bike_trips,
    coalesce(b.bike_member_trips, 0)    as bike_member_trips,
    coalesce(b.bike_ebike_trips, 0)     as bike_ebike_trips,
    b.bike_avg_duration_min,
    b.bike_avg_distance_km,
    {{ safe_divide('coalesce(b.bike_trips, 0)', 'coalesce(b.bike_trips, 0) + coalesce(t.taxi_trips, 0)') }}
                                        as bike_share_of_trips
from hours as h
left join {{ ref('int_hourly_taxi') }} as t on h.hour_at = t.hour_at
left join {{ ref('int_hourly_bike') }} as b on h.hour_at = b.hour_at
