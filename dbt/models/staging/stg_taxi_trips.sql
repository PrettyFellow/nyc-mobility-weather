with source as (
    select * from {{ source('silver', 'taxi_trips') }}
)

select
    trip_id,
    vendor_id,
    pickup_at,
    dropoff_at,
    pickup_hour,
    pickup_date,
    month,
    pu_location_id,
    do_location_id,
    coalesce(passenger_count, 0)        as passenger_count,
    trip_distance                       as trip_distance_mi,
    duration_min,
    avg_speed_mph,
    payment_type,
    ratecode_id,
    fare_amount,
    tip_amount,
    tip_pct,
    tolls_amount,
    coalesce(extra, 0) + coalesce(mta_tax, 0) + coalesce(improvement_surcharge, 0)
      + coalesce(congestion_surcharge, 0) + coalesce(airport_fee, 0)
      + coalesce(cbd_congestion_fee, 0) as fees_amount,
    total_amount
from source
