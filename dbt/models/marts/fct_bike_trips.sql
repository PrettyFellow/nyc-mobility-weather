{{
  config(
    materialized = 'incremental',
    unique_key = 'ride_id',
    incremental_strategy = incremental_strategy(),
    on_schema_change = 'append_new_columns'
  )
}}
-- Grain: one row per Citi Bike ride.

select
    ride_id,
    {{ date_key('started_date') }}  as date_key,
    started_hour                    as hour_at,
    start_station_id                as start_station_key,
    end_station_id                  as end_station_key,
    month,
    rideable_type,
    member_casual,
    is_member,
    is_ebike,
    is_round_trip,
    started_at,
    ended_at,
    duration_min,
    distance_km
from {{ ref('stg_bike_trips') }}
{% if is_incremental() %}
where month >= (select max(month) from {{ this }})
{% endif %}
