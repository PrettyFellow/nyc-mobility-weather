"""Citi Bike trips: bronze (typed CSV) and silver (clean + quality rules)."""
from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F
from pyspark.sql import types as T

from mobility.transforms.common import haversine_km, month_window, split_valid

# Explicit schema: never let Spark guess types on big CSVs (slow, and station ids like
# "5545.01" would be parsed as numbers and lose their meaning).
BIKE_CSV_SCHEMA = T.StructType([
    T.StructField("ride_id", T.StringType()),
    T.StructField("rideable_type", T.StringType()),
    T.StructField("started_at", T.TimestampType()),
    T.StructField("ended_at", T.TimestampType()),
    T.StructField("start_station_name", T.StringType()),
    T.StructField("start_station_id", T.StringType()),
    T.StructField("end_station_name", T.StringType()),
    T.StructField("end_station_id", T.StringType()),
    T.StructField("start_lat", T.DoubleType()),
    T.StructField("start_lng", T.DoubleType()),
    T.StructField("end_lat", T.DoubleType()),
    T.StructField("end_lng", T.DoubleType()),
    T.StructField("member_casual", T.StringType()),
])


def conform_bike(raw: DataFrame, month: str) -> DataFrame:
    return raw.select(*[F.col(f.name) for f in BIKE_CSV_SCHEMA.fields], F.lit(month).alias("month"))


def clean_bike(bronze: DataFrame, quality: dict) -> tuple[DataFrame, DataFrame]:
    df = (
        bronze.dropDuplicates(["ride_id"])
        .withColumn(
            "duration_min",
            F.round((F.unix_timestamp("ended_at") - F.unix_timestamp("started_at")) / 60.0, 2),
        )
    )
    rules = [
        ("missing_ride_id", F.col("ride_id").isNull()),
        ("missing_timestamp", F.col("started_at").isNull() | F.col("ended_at").isNull()),
        ("start_outside_file_month", ~month_window(F.col("started_at"), F.col("month"))),
        ("too_short", F.col("duration_min") < quality["bike_min_duration_min"]),
        ("too_long", F.col("duration_min") > quality["bike_max_duration_min"]),
    ]
    valid, rejected = split_valid(df, rules)
    silver = (
        valid.withColumn("started_hour", F.date_trunc("hour", "started_at").cast("timestamp_ntz"))
        .withColumn("started_date", F.to_date("started_at"))
        .withColumn("is_member", F.col("member_casual") == "member")
        .withColumn("is_ebike", F.col("rideable_type") == "electric_bike")
        .withColumn(
            "distance_km",
            F.round(haversine_km(F.col("start_lat"), F.col("start_lng"),
                                 F.col("end_lat"), F.col("end_lng")), 3),
        )
        .withColumn("is_round_trip", F.col("start_station_id") == F.col("end_station_id"))
        .withColumn("started_at", F.col("started_at").cast("timestamp_ntz"))
        .withColumn("ended_at", F.col("ended_at").cast("timestamp_ntz"))
    )
    return silver, rejected
