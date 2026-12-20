-- The hourly mart must account for every trip in the fact tables (no trips lost in joins).
with fact as (
    select
        (select count(*) from {{ ref('fct_taxi_trips') }}) as taxi_fact,
        (select count(*) from {{ ref('fct_bike_trips') }}) as bike_fact
),

mart as (
    select sum(taxi_trips) as taxi_mart, sum(bike_trips) as bike_mart
    from {{ ref('fct_hourly_mobility') }}
)

select *
from fact cross join mart
where taxi_fact <> taxi_mart or bike_fact <> bike_mart
