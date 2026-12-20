-- Data quality scorecard: how many rows each month passed or were quarantined, and why.
with passed as (
    select 'taxi' as source, month, cast(null as string) as reject_reason, count(*) as row_count
    from {{ ref('stg_taxi_trips') }} group by month
    union all
    select 'bike', month, cast(null as string), count(*)
    from {{ ref('stg_bike_trips') }} group by month
),

rejected as (
    select 'taxi' as source, month, reject_reason, count(*) as row_count
    from {{ source('quarantine', 'taxi_trips') }} group by month, reject_reason
    union all
    select 'bike', month, reject_reason, count(*)
    from {{ source('quarantine', 'bike_trips') }} group by month, reject_reason
),

unioned as (
    select *, 'passed' as status from passed
    union all
    select *, 'quarantined' as status from rejected
)

select
    source,
    month,
    status,
    coalesce(reject_reason, '-')                                     as reject_reason,
    row_count,
    round(100.0 * row_count / sum(row_count) over (partition by source, month), 3)
                                                                     as pct_of_month
from unioned
