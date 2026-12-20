-- One row per calendar day covered by the data (weather is complete for every hour,
-- so it is used as the date spine).
with days as (
    select distinct observed_date as date_day
    from {{ ref('stg_weather_hourly') }}
)

select
    {{ date_key('date_day') }}               as date_key,
    date_day,
    year(date_day)                          as year,
    month(date_day)                         as month_of_year,
    {{ month_name('date_day') }}            as month_name,
    day(date_day)                           as day_of_month,
    {{ iso_day_of_week('date_day') }}       as day_of_week,      -- 1 = Monday
    {{ day_name('date_day') }}              as day_name,
    {{ iso_day_of_week('date_day') }} >= 6  as is_weekend
from days
