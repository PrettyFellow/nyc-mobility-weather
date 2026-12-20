"""Spark jobs for the local lakehouse: landing -> bronze -> silver (+ quarantine).

Every write overwrites only the partitions (months) it touches, so a job can be re-run
for one month without rewriting the others (idempotent, partition-level overwrite).
"""
from __future__ import annotations

import logging
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from mobility.config import Config
from mobility.transforms.bike import BIKE_CSV_SCHEMA, clean_bike, conform_bike
from mobility.transforms.taxi import clean_taxi, conform_taxi
from mobility.transforms.weather import clean_weather, flatten_weather
from mobility.transforms.zones import clean_zones

log = logging.getLogger(__name__)


def _with_lineage(df: DataFrame) -> DataFrame:
    return df.withColumn("_source_file", F.col("_metadata.file_name")).withColumn(
        "_ingested_at", F.current_timestamp().cast("timestamp_ntz"))


def _write(df: DataFrame, path: Path, partition: bool = True) -> None:
    writer = df.write.mode("overwrite").format("parquet")
    if partition:
        writer = writer.partitionBy("month")
    writer.save(str(path))


def _union(frames: list[DataFrame]) -> DataFrame | None:
    if not frames:
        return None
    out = frames[0]
    for f in frames[1:]:
        out = out.unionByName(f, allowMissingColumns=True)
    return out


def run_bronze(spark: SparkSession, cfg: Config) -> None:
    landing, bronze = cfg.paths.landing, cfg.paths.bronze
    taxi, bike, weather = [], [], []
    for month in cfg.months:
        taxi_file = landing / "taxi" / f"yellow_tripdata_{month}.parquet"
        if taxi_file.exists():
            taxi.append(_with_lineage(conform_taxi(spark.read.parquet(str(taxi_file)), month)))
        bike_dir = landing / "bike" / month
        if bike_dir.exists() and any(bike_dir.glob("*.csv")):
            raw = (spark.read.option("header", True).schema(BIKE_CSV_SCHEMA)
                   .option("timestampFormat", "yyyy-MM-dd HH:mm:ss[.SSS]")
                   .csv([str(p) for p in sorted(bike_dir.glob("*.csv"))]))
            bike.append(_with_lineage(conform_bike(raw, month)))
        weather_file = landing / "weather" / f"weather_{month}.json"
        if weather_file.exists():
            raw = spark.read.option("multiLine", True).json(str(weather_file))
            weather.append(_with_lineage(flatten_weather(raw, month)))

    for name, frames in (("taxi_trips", taxi), ("bike_trips", bike), ("weather_hourly", weather)):
        df = _union(frames)
        if df is None:
            log.warning("bronze %s: no landing files found for %s", name, cfg.months)
            continue
        _write(df, bronze / name)
        log.info("bronze %s written", name)

    zones_file = landing / "zones" / "taxi_zone_lookup.csv"
    if zones_file.exists():
        zones = spark.read.option("header", True).csv(str(zones_file))
        _write(_with_lineage(zones), bronze / "taxi_zones", partition=False)


def _read_bronze(spark: SparkSession, cfg: Config, name: str) -> DataFrame:
    """Reads only the configured months from a bronze table."""
    df = spark.read.parquet(str(cfg.paths.bronze / name))
    return df.filter(F.col("month").isin(cfg.months))


def run_silver(spark: SparkSession, cfg: Config) -> dict[str, dict[str, int]]:
    silver, quarantine = cfg.paths.silver, cfg.paths.quarantine
    stats: dict[str, dict[str, int]] = {}

    for name, cleaner in (("taxi_trips", clean_taxi), ("bike_trips", clean_bike)):
        if not (cfg.paths.bronze / name).exists():
            continue
        bronze_df = _read_bronze(spark, cfg, name).drop("_source_file", "_ingested_at")
        good, bad = cleaner(bronze_df, cfg.quality)
        good = good.cache()
        _write(good, silver / name)
        _write(bad, quarantine / name)
        stats[name] = {"silver_rows": good.count(),
                       "quarantined_rows": spark.read.parquet(str(quarantine / name))
                       .filter(F.col("month").isin(cfg.months)).count()}
        good.unpersist()
        log.info("silver %s: %s", name, stats[name])

    if (cfg.paths.bronze / "weather_hourly").exists():
        weather = clean_weather(_read_bronze(spark, cfg, "weather_hourly"))
        _write(weather, silver / "weather_hourly")
        stats["weather_hourly"] = {"silver_rows": weather.count()}

    if (cfg.paths.bronze / "taxi_zones").exists():
        zones = clean_zones(spark.read.parquet(str(cfg.paths.bronze / "taxi_zones")))
        _write(zones, silver / "taxi_zones", partition=False)
        stats["taxi_zones"] = {"silver_rows": zones.count()}
    return stats
