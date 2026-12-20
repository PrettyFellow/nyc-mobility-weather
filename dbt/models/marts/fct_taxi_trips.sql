{{
  config(
    materialized = 'incremental',
    unique_key = 'trip_id',
    incremental_strategy = incremental_strategy(),
    on_schema_change = 'append_new_columns'
  )
}}
-- Grain: one row per taxi trip. Incremental: on later runs only the newest month(s)
-- are reprocessed instead of rebuilding the whole table.

select
    t.trip_id,
    {{ date_key('t.pickup_date') }}     as date_key,
    t.pickup_hour                       as hour_at,
    t.pu_location_id                    as pickup_zone_key,
    t.do_location_id                    as dropoff_zone_key,
    t.payment_type,
    p.payment_description,
    t.vendor_id,
    t.month,
    t.pickup_at,
    t.dropoff_at,
    t.passenger_count,
    t.trip_distance_mi,
    t.duration_min,
    t.avg_speed_mph,
    t.fare_amount,
    t.tip_amount,
    t.tip_pct,
    t.tolls_amount,
    t.fees_amount,
    t.total_amount
from {{ ref('stg_taxi_trips') }} as t
left join {{ ref('payment_types') }} as p
    on t.payment_type = p.payment_type
{% if is_incremental() %}
where t.month >= (select max(month) from {{ this }})
{% endif %}
