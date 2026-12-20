with source as (
    select * from {{ source('silver', 'bike_trips') }}
)

select
    ride_id,
    rideable_type,
    started_at,
    ended_at,
    started_hour,
    started_date,
    month,
    start_station_id,
    start_station_name,
    end_station_id,
    end_station_name,
    start_lat,
    start_lng,
    end_lat,
    end_lng,
    member_casual,
    is_member,
    is_ebike,
    is_round_trip,
    duration_min,
    distance_km
from source
