"""Exports the gold star schema to Parquet files for Power BI.

Power BI Desktop runs on Windows, outside Docker, so it can't open the DuckDB file that
lives in the Docker volume. This writes one Parquet file per table into `powerbi/data/`,
which is part of the code folder and therefore visible on Windows.

The tables are shaped for a Power BI star schema:
  * fct_taxi_trips, fct_bike_trips  facts at trip grain, linked to dim_hour by `hour_at`
  * dim_hour                        one row per hour, with that hour's weather; linked to dim_date
  * dim_date, dim_zone, dim_station regular dimensions
  * mart_data_quality               standalone table for the data quality page
High-cardinality text ids (trip_id, ride_id) are left out: Power BI doesn't need them and
they would take most of the model's memory.
"""
from __future__ import annotations

import logging
from pathlib import Path

import duckdb

from mobility.config import REPO_ROOT

log = logging.getLogger(__name__)

DEFAULT_OUT = REPO_ROOT / "powerbi" / "data"

QUERIES: dict[str, str] = {
    "dim_date": """
        select date_key, date_day, year, month_of_year, month_name, day_of_month,
               day_of_week, day_name, is_weekend
        from marts.dim_date""",
    "dim_hour": """
        select hour_at, date_key, hour_of_day, is_weekend,
               temperature_c, feels_like_c, precipitation_mm, wind_speed_kmh,
               is_wet_hour, precipitation_band, temperature_band_c, condition_group
        from marts.fct_hourly_mobility""",
    "dim_zone": """
        select zone_key, zone_name, borough, service_zone, is_airport, is_manhattan
        from marts.dim_zone""",
    "dim_station": """
        select station_key, station_name, lat, lng
        from marts.dim_station""",
    "fct_taxi_trips": """
        select hour_at, pickup_zone_key, dropoff_zone_key, payment_description,
               cast(passenger_count as bigint) as passenger_count,
               trip_distance_mi, duration_min, fare_amount, tip_amount, tip_pct,
               total_amount
        from marts.fct_taxi_trips""",
    "fct_bike_trips": """
        select hour_at, start_station_key, end_station_key, rideable_type, member_casual,
               is_ebike, is_round_trip, duration_min, distance_km
        from marts.fct_bike_trips""",
    "mart_data_quality": """
        select source, month, status, coalesce(reject_reason, 'passed') as reject_reason,
               row_count, pct_of_month
        from marts.mart_data_quality""",
}


def export_for_powerbi(warehouse: Path, out_dir: Path = DEFAULT_OUT) -> dict[str, int]:
    """Write every table in QUERIES to `out_dir/<table>.parquet`; return row counts."""
    if not warehouse.exists():
        raise FileNotFoundError(f"{warehouse} not found. Run `mobility gold` first.")
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse), read_only=True)
    counts: dict[str, int] = {}
    try:
        for table, sql in QUERIES.items():
            target = out_dir / f"{table}.parquet"
            tmp = target.with_suffix(".parquet.part")
            # snappy: the codec every Power BI version reads
            con.execute(f"copy ({sql}) to '{tmp.as_posix()}' "
                        "(format parquet, compression snappy)")
            tmp.replace(target)  # atomic: Power BI never sees half a file
            counts[table] = con.execute(f"select count(*) from ({sql})").fetchone()[0]
            log.info("%-18s %12s rows -> %s", table, f"{counts[table]:,}", target)
    finally:
        con.close()
    return counts
