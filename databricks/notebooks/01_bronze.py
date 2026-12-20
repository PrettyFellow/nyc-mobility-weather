# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Bronze: raw files → Delta tables
# MAGIC Same transformation code as the local pipeline (`src/mobility/transforms`), but the
# MAGIC output is **Delta tables in Unity Catalog** instead of parquet folders.

# COMMAND ----------

# MAGIC %pip install pyyaml --quiet

# COMMAND ----------

import os
import sys

# The bundle syncs the whole repo; make `src/` importable.
sys.path.insert(0, os.path.abspath("../../src"))

from pyspark.sql import functions as F  # noqa: E402

from mobility.transforms.bike import BIKE_CSV_SCHEMA, conform_bike  # noqa: E402
from mobility.transforms.taxi import conform_taxi  # noqa: E402
from mobility.transforms.weather import flatten_weather  # noqa: E402

dbutils.widgets.text("months", "2025-06", "Months (comma separated)")
MONTHS = [m.strip() for m in dbutils.widgets.get("months").split(",") if m.strip()]
CATALOG = "workspace"
LANDING = f"/Volumes/{CATALOG}/mobility_raw/landing"
spark.conf.set("spark.sql.session.timeZone", "UTC")
print("months:", MONTHS)

# COMMAND ----------


def with_lineage(df):
    return (df.withColumn("_source_file", F.col("_metadata.file_path"))
              .withColumn("_ingested_at", F.current_timestamp()))


def write_months(df, table: str) -> None:
    """Idempotent: re-running a month replaces only that month (Delta replaceWhere)."""
    full = f"{CATALOG}.mobility_bronze.{table}"
    months_sql = ", ".join(f"'{m}'" for m in MONTHS)
    if spark.catalog.tableExists(full):
        (df.write.format("delta").mode("overwrite")
           .option("replaceWhere", f"month IN ({months_sql})").saveAsTable(full))
    else:
        df.write.format("delta").partitionBy("month").saveAsTable(full)
    print(f"{full}: {spark.table(full).filter(F.col('month').isin(MONTHS)).count():,} rows")


def union_all(frames):
    out = frames[0]
    for f in frames[1:]:
        out = out.unionByName(f, allowMissingColumns=True)
    return out

# COMMAND ----------

taxi = union_all([
    with_lineage(conform_taxi(spark.read.parquet(f"{LANDING}/taxi/yellow_tripdata_{m}.parquet"), m))
    for m in MONTHS
])
write_months(taxi, "taxi_trips")

# COMMAND ----------

bike = union_all([
    with_lineage(conform_bike(
        spark.read.option("header", True).schema(BIKE_CSV_SCHEMA)
        .option("timestampFormat", "yyyy-MM-dd HH:mm:ss[.SSS]")
        .csv(f"{LANDING}/bike/{m}/"), m))
    for m in MONTHS
])
write_months(bike, "bike_trips")

# COMMAND ----------

weather = union_all([
    with_lineage(flatten_weather(
        spark.read.option("multiLine", True).json(f"{LANDING}/weather/weather_{m}.json"), m))
    for m in MONTHS
])
write_months(weather, "weather_hourly")

# COMMAND ----------

zones = with_lineage(spark.read.option("header", True).csv(f"{LANDING}/zones/taxi_zone_lookup.csv"))
zones.write.format("delta").mode("overwrite").option("overwriteSchema", True) \
    .saveAsTable(f"{CATALOG}.mobility_bronze.taxi_zones")
