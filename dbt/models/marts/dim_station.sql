-- Citi Bike stations seen as ride start points. Names can change over time:
-- keep the most recent name and the average observed coordinates.
with starts as (
    select
        start_station_id    as station_id,
        start_station_name  as station_name,
        start_lat           as lat,
        start_lng           as lng,
        started_at
    from {{ ref('stg_bike_trips') }}
    where start_station_id is not null
),

ranked as (
    select
        *,
        row_number() over (partition by station_id order by started_at desc) as rn
    from starts
),

coords as (
    select station_id, avg(lat) as lat, avg(lng) as lng, count(*) as rides_started
    from starts
    group by station_id
)

select
    r.station_id        as station_key,
    r.station_name,
    c.lat,
    c.lng,
    c.rides_started
from ranked as r
join coords as c on r.station_id = c.station_id
where r.rn = 1
