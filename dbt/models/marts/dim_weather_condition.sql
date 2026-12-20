select
    cast(weather_code as int)               as weather_code,
    description                             as weather_description,
    condition_group,
    cast(is_precipitation as boolean)       as is_precipitation
from {{ ref('weather_codes') }}
