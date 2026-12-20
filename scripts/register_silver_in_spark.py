"""CI helper: registers the local silver/quarantine parquet folders as Spark tables so the
dbt models can be run with the `spark` target, proving the SQL is valid Spark SQL (the
dialect Databricks uses). Usage: python scripts/register_silver_in_spark.py data
"""
import sys

from pyspark.sql import SparkSession

data = sys.argv[1]
spark = (SparkSession.builder.master("local[2]")
         .config("spark.sql.session.timeZone", "UTC").enableHiveSupport().getOrCreate())
for schema in ("mobility_silver", "mobility_quarantine"):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {schema}")
tables = [("mobility_silver", t) for t in ("taxi_trips", "bike_trips", "weather_hourly",
                                            "taxi_zones")]
tables += [("mobility_quarantine", t) for t in ("taxi_trips", "bike_trips")]
for schema, table in tables:
    layer = schema.removeprefix("mobility_")
    spark.sql(f"DROP TABLE IF EXISTS {schema}.{table}")
    spark.sql(f"CREATE TABLE {schema}.{table} USING parquet LOCATION '{data}/{layer}/{table}'")
    if table != "taxi_zones":
        spark.sql(f"MSCK REPAIR TABLE {schema}.{table}")
print(spark.sql("SHOW TABLES IN mobility_silver").collect())
