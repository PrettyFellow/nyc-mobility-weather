"""One place to build the SparkSession, locally or on Databricks."""
from __future__ import annotations

import os

from pyspark.sql import SparkSession


def get_spark(app_name: str = "nyc-mobility") -> SparkSession:
    # On Databricks a session already exists: reuse it.
    active = SparkSession.getActiveSession()
    if active is not None:
        return active
    return (
        SparkSession.builder.appName(app_name)
        .master(os.environ.get("SPARK_MASTER", "local[*]"))
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "4g"))
        # Source timestamps are New York wall-clock times with no zone attached.
        # A UTC session plus TIMESTAMP_NTZ columns keeps them exactly as published.
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .config("spark.sql.shuffle.partitions", os.environ.get("SPARK_SHUFFLE_PARTITIONS", "64"))
        .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS")
        # Smaller parquet row groups = less memory per open file writer.
        .config("spark.hadoop.parquet.block.size", str(32 * 1024 * 1024))
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
