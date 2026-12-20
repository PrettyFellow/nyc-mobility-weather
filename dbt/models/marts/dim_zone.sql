select
    location_id                                     as zone_key,
    zone                                            as zone_name,
    borough,
    service_zone,
    service_zone in ('Airports', 'EWR')             as is_airport,
    borough = 'Manhattan'                           as is_manhattan
from {{ ref('stg_taxi_zones') }}
