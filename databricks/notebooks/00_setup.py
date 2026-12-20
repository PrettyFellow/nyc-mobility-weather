# Databricks notebook source
# MAGIC %md
# MAGIC # 00 · Setup (run once)
# MAGIC Creates the schemas and the Unity Catalog **volume** that holds the raw files.
# MAGIC Databricks Free Edition blocks most outbound internet, so raw files are downloaded on
# MAGIC your PC (`mobility ingest`) and uploaded to the volume (see docs/DATABRICKS.md).

# COMMAND ----------

CATALOG = "workspace"  # the default catalog in Databricks Free Edition

for schema in ["mobility_raw", "mobility_bronze", "mobility_silver", "mobility_quarantine"]:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{schema}")

spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.mobility_raw.landing "
          "COMMENT 'Raw source files exactly as downloaded'")

display(spark.sql(f"SHOW SCHEMAS IN {CATALOG} LIKE 'mobility*'"))

# COMMAND ----------

# MAGIC %md After uploading, the volume should look like `landing/taxi/…parquet`,
# MAGIC `landing/bike/2025-06/…csv`, `landing/weather/…json`, `landing/zones/…csv`.

# COMMAND ----------

display(dbutils.fs.ls(f"/Volumes/{CATALOG}/mobility_raw/landing/"))
