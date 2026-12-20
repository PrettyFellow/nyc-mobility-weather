"""NYC TLC yellow taxi trips: bronze (conform schema) and silver (clean + quality rules)."""
from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from mobility.transforms.common import month_window, snake_case_columns, split_valid

# Target bronze schema. TLC files drift between months (int vs double, `Airport_fee` vs
# `airport_fee`, new columns such as `cbd_congestion_fee` in 2025), so every month is
# conformed to this list before months are combined.
TAXI_SCHEMA: dict[str, str] = {
    "vendor_id": "int",
    "pickup_at": "timestamp",
    "dropoff_at": "timestamp",
    "passenger_count": "int",
    "trip_distance": "double",
    "ratecode_id": "int",
    "store_and_fwd_flag": "string",
    "pu_location_id": "int",
    "do_location_id": "int",
    "payment_type": "int",
    "fare_amount": "double",
    "extra": "double",
    "mta_tax": "double",
    "tip_amount": "double",
    "tolls_amount": "double",
    "improvement_surcharge": "double",
    "total_amount": "double",
    "congestion_surcharge": "double",
    "airport_fee": "double",
    "cbd_congestion_fee": "double",
}

_RENAMES = {"tpep_pickup_datetime": "pickup_at", "tpep_dropoff_datetime": "dropoff_at"}


def conform_taxi(raw: DataFrame, month: str) -> DataFrame:
    """Bronze: normalise names, cast to TAXI_SCHEMA, add missing columns as null."""
    df = snake_case_columns(raw)
    for old, new in _RENAMES.items():
        if old in df.columns:
            df = df.withColumnRenamed(old, new)
    cols = [
        (F.col(c) if c in df.columns else F.lit(None)).cast(t).alias(c)
        for c, t in TAXI_SCHEMA.items()
    ]
    return df.select(*cols, F.lit(month).alias("month"))


def clean_taxi(bronze: DataFrame, quality: dict) -> tuple[DataFrame, DataFrame]:
    """Silver: dedupe, derive columns, apply quality rules. Returns (silver, quarantine)."""
    df = (
        bronze.dropDuplicates([c for c in TAXI_SCHEMA])
        .withColumn(
            "trip_id",
            F.sha2(F.concat_ws("|", *[F.coalesce(F.col(c).cast("string"), F.lit(""))
                                       for c in TAXI_SCHEMA]), 256),
        )
        .withColumn(
            "duration_min",
            F.round((F.unix_timestamp("dropoff_at") - F.unix_timestamp("pickup_at")) / 60.0, 2),
        )
    )
    rules = [
        ("missing_timestamp", F.col("pickup_at").isNull() | F.col("dropoff_at").isNull()),
        ("pickup_outside_file_month", ~month_window(F.col("pickup_at"), F.col("month"))),
        ("non_positive_duration", F.col("duration_min") <= 0),
        ("duration_too_long", F.col("duration_min") > quality["taxi_max_duration_min"]),
        ("bad_distance", (F.col("trip_distance") < 0)
         | (F.col("trip_distance") > quality["taxi_max_distance_mi"])),
        ("negative_amount", (F.col("total_amount") < 0) | (F.col("fare_amount") < 0)),
        ("amount_too_high", F.col("total_amount") > quality["taxi_max_total_amount"]),
        ("missing_zone", F.col("pu_location_id").isNull() | F.col("do_location_id").isNull()),
    ]
    valid, rejected = split_valid(df, rules)
    silver = (
        valid.withColumn("pickup_hour", F.date_trunc("hour", "pickup_at"))
        .withColumn("pickup_date", F.to_date("pickup_at"))
        .withColumn(
            "avg_speed_mph",
            F.when(F.col("duration_min") > 0,
                   F.round(F.col("trip_distance") / (F.col("duration_min") / 60.0), 2)),
        )
        .withColumn(
            "tip_pct",  # tips are only recorded for card payments (payment_type = 1)
            F.when((F.col("payment_type") == 1) & (F.col("fare_amount") > 0),
                   F.round(F.col("tip_amount") / F.col("fare_amount") * 100, 2)),
        )
        .withColumn("pickup_at", F.col("pickup_at").cast("timestamp_ntz"))
        .withColumn("dropoff_at", F.col("dropoff_at").cast("timestamp_ntz"))
        .withColumn("pickup_hour", F.col("pickup_hour").cast("timestamp_ntz"))
    )
    return silver, rejected
