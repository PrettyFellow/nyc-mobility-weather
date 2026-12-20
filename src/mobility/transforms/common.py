from __future__ import annotations

import re

from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as F


def to_snake(name: str) -> str:
    """'PULocationID' -> 'pu_location_id', 'Airport_fee' -> 'airport_fee'."""
    name = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name.strip())
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[^0-9a-zA-Z]+", "_", name).strip("_").lower()


def snake_case_columns(df: DataFrame) -> DataFrame:
    return df.toDF(*[to_snake(c) for c in df.columns])


def first_failed_rule(rules: list[tuple[str, Column]]) -> Column:
    """Builds a `reject_reason` column: the name of the first rule a row breaks, else null.

    `rules` is a list of (reason, condition-that-means-BAD).
    """
    expr = F.lit(None).cast("string")
    for reason, is_bad in reversed(rules):
        expr = F.when(F.coalesce(is_bad, F.lit(False)), F.lit(reason)).otherwise(expr)
    return expr


def split_valid(df: DataFrame, rules: list[tuple[str, Column]]) -> tuple[DataFrame, DataFrame]:
    """Returns (valid_rows, quarantined_rows_with_reason)."""
    tagged = df.withColumn("reject_reason", first_failed_rule(rules))
    valid = tagged.filter(F.col("reject_reason").isNull()).drop("reject_reason")
    rejected = tagged.filter(F.col("reject_reason").isNotNull())
    return valid, rejected


def month_window(ts: Column, month_col: Column) -> Column:
    """True when the timestamp falls inside the 'YYYY-MM' month in `month_col`."""
    return F.date_format(ts, "yyyy-MM") == month_col


def haversine_km(lat1: Column, lon1: Column, lat2: Column, lon2: Column) -> Column:
    r = 6371.0
    dlat = F.radians(lat2 - lat1)
    dlon = F.radians(lon2 - lon1)
    a = (F.sin(dlat / 2) ** 2
         + F.cos(F.radians(lat1)) * F.cos(F.radians(lat2)) * F.sin(dlon / 2) ** 2)
    return F.lit(2 * r) * F.asin(F.sqrt(a))
