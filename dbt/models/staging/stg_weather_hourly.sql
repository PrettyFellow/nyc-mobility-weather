select
    observed_at,
    cast(observed_at as date) as observed_date,
    month,
    temperature_c,
    feels_like_c,
    humidity_pct,
    precipitation_mm,
    rain_mm,
    snowfall_cm,
    cloud_cover_pct,
    wind_speed_kmh,
    weather_code,
    is_wet_hour
from {{ source('silver', 'weather_hourly') }}
