from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F


def clean_zones(raw: DataFrame) -> DataFrame:
    return raw.select(
        F.col("LocationID").cast("int").alias("location_id"),
        F.trim("Borough").alias("borough"),
        F.trim("Zone").alias("zone"),
        F.trim("service_zone").alias("service_zone"),
    ).dropDuplicates(["location_id"])
