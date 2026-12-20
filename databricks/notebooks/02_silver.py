# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Silver: clean, apply quality rules, quarantine bad rows
# MAGIC Also shows three Delta Lake features worth talking about in interviews:
# MAGIC **MERGE** (upsert), **time travel** and **table history**.

# COMMAND ----------

# MAGIC %pip install pyyaml --quiet

# COMMAND ----------

import os
import sys

sys.path.insert(0, os.path.abspath("../../src"))

from delta.tables import DeltaTable  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from mobility.config import load_config  # noqa: E402
from mobility.transforms.bike import clean_bike  # noqa: E402
from mobility.transforms.taxi import clean_taxi  # noqa: E402
from mobility.transforms.weather import clean_weather  # noqa: E402
from mobility.transforms.zones import clean_zones  # noqa: E402

dbutils.widgets.text("months", "2025-06", "Months (comma separated)")
MONTHS = [m.strip() for m in dbutils.widgets.get("months").split(",") if m.strip()]
CATALOG = "workspace"
QUALITY = load_config(os.path.abspath("../../config/pipeline.yml")).quality
spark.conf.set("spark.sql.session.timeZone", "UTC")
months_sql = ", ".join(f"'{m}'" for m in MONTHS)


def bronze(table):
    return (spark.table(f"{CATALOG}.mobility_bronze.{table}")
            .filter(F.col("month").isin(MONTHS)).drop("_source_file", "_ingested_at"))


def write_months(df, schema: str, table: str) -> None:
    full = f"{CATALOG}.{schema}.{table}"
    if spark.catalog.tableExists(full):
        (df.write.format("delta").mode("overwrite")
           .option("replaceWhere", f"month IN ({months_sql})").saveAsTable(full))
    else:
        df.write.format("delta").partitionBy("month").saveAsTable(full)

# COMMAND ----------

for table, cleaner in [("taxi_trips", clean_taxi), ("bike_trips", clean_bike)]:
    good, bad = cleaner(bronze(table), QUALITY)
    write_months(good, "mobility_silver", table)
    write_months(bad, "mobility_quarantine", table)
    n_good = spark.table(f"{CATALOG}.mobility_silver.{table}").filter(
        F.col("month").isin(MONTHS)).count()
    n_bad = spark.table(f"{CATALOG}.mobility_quarantine.{table}").filter(
        F.col("month").isin(MONTHS)).count()
    print(f"{table}: {n_good:,} valid, {n_bad:,} quarantined ({n_bad / (n_good + n_bad):.2%})")

# COMMAND ----------

# MAGIC %md ### Weather with MERGE (upsert)
# MAGIC Weather can be re-downloaded with corrections, so upsert on the hour instead of appending.

# COMMAND ----------

weather = clean_weather(bronze("weather_hourly"))
target = f"{CATALOG}.mobility_silver.weather_hourly"
if not spark.catalog.tableExists(target):
    weather.write.format("delta").saveAsTable(target)
else:
    (DeltaTable.forName(spark, target).alias("t")
        .merge(weather.alias("s"), "t.observed_at = s.observed_at")
        .whenMatchedUpdateAll()
        .whenNotMatchedInsertAll()
        .execute())

clean_zones(spark.table(f"{CATALOG}.mobility_bronze.taxi_zones")).write.format("delta") \
    .mode("overwrite").option("overwriteSchema", True) \
    .saveAsTable(f"{CATALOG}.mobility_silver.taxi_zones")

# COMMAND ----------

# MAGIC %md ### Table history and time travel

# COMMAND ----------

display(spark.sql(f"DESCRIBE HISTORY {target}").select("version", "timestamp", "operation",
                                                         "operationMetrics"))

# COMMAND ----------

display(spark.sql(f"SELECT count(*) AS rows_in_first_version FROM {target} VERSION AS OF 0"))

# COMMAND ----------

# MAGIC %md ### Quarantine summary

# COMMAND ----------

display(spark.sql(f"""
    SELECT 'taxi' AS source, month, reject_reason, count(*) AS rows
    FROM {CATALOG}.mobility_quarantine.taxi_trips WHERE month IN ({months_sql}) GROUP BY ALL
    UNION ALL
    SELECT 'bike', month, reject_reason, count(*)
    FROM {CATALOG}.mobility_quarantine.bike_trips WHERE month IN ({months_sql}) GROUP BY ALL
    ORDER BY rows DESC
"""))
