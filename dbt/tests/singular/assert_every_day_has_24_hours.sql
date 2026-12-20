-- Weather is the hourly spine of fct_hourly_mobility, so a missing hour would silently
-- drop demand from the analysis. DST days legitimately have 23 or 25 local hours.
select date_key, count(*) as hours
from {{ ref('fct_hourly_mobility') }}
group by date_key
having count(*) not between 23 and 25
