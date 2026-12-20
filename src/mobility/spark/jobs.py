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


def run_bronze(spark: SparkSession, cfg: Config) -> None:
    """One month at a time: memory use stays flat however many months are configured."""
    landing, bronze = cfg.paths.landing, cfg.paths.bronze
    for month in cfg.months:
        frames: dict[str, DataFrame] = {}
        taxi_file = landing / "taxi" / f"yellow_tripdata_{month}.parquet"
        if taxi_file.exists():
            frames["taxi_trips"] = conform_taxi(spark.read.parquet(str(taxi_file)), month)
        bike_dir = landing / "bike" / month
        if bike_dir.exists() and any(bike_dir.glob("*.csv")):
            raw = (spark.read.option("header", True).schema(BIKE_CSV_SCHEMA)
                   .option("timestampFormat", "yyyy-MM-dd HH:mm:ss[.SSS]")
                   .csv([str(p) for p in sorted(bike_dir.glob("*.csv"))]))
            frames["bike_trips"] = conform_bike(raw, month)
        weather_file = landing / "weather" / f"weather_{month}.json"
        if weather_file.exists():
            raw = spark.read.option("multiLine", True).json(str(weather_file))
            frames["weather_hourly"] = flatten_weather(raw, month)
        if not frames:
            log.warning("bronze: no landing files found for %s", month)
        for name, df in frames.items():
            _write(_with_lineage(df), bronze / name)
            log.info("bronze %s %s written", name, month)

    zones_file = landing / "zones" / "taxi_zone_lookup.csv"
    if zones_file.exists():
        zones = spark.read.option("header", True).csv(str(zones_file))
        _write(_with_lineage(zones), bronze / "taxi_zones", partition=False)


def _read_bronze(spark: SparkSession, cfg: Config, name: str, months: list[str]) -> DataFrame:
    df = spark.read.parquet(str(cfg.paths.bronze / name))
    return df.filter(F.col("month").isin(months))


def run_silver(spark: SparkSession, cfg: Config) -> dict[str, dict[str, int]]:
    """Cleans one month at a time (bounded memory); each write replaces only that month."""
    silver, quarantine = cfg.paths.silver, cfg.paths.quarantine
    stats: dict[str, dict[str, int]] = {}

    for name, cleaner in (("taxi_trips", clean_taxi), ("bike_trips", clean_bike)):
        if not (cfg.paths.bronze / name).exists():
            continue
        totals = {"silver_rows": 0, "quarantined_rows": 0}
        for month in cfg.months:
            bronze_df = _read_bronze(spark, cfg, name, [month]).drop("_source_file",
                                                                   "_ingested_at")
            good, bad = cleaner(bronze_df, cfg.quality)
            _write(good, silver / name)
            _write(bad, quarantine / name)
            for key, path in (("silver_rows", silver), ("quarantined_rows", quarantine)):
                totals[key] += (spark.read.parquet(str(path / name))
                                .filter(F.col("month") == month).count())
            log.info("silver %s %s done", name, month)
        stats[name] = totals
        log.info("silver %s: %s", name, totals)

    if (cfg.paths.bronze / "weather_hourly").exists():
        weather = clean_weather(_read_bronze(spark, cfg, "weather_hourly", cfg.months))
        _write(weather, silver / "weather_hourly")
        stats["weather_hourly"] = {"silver_rows": weather.count()}

    if (cfg.paths.bronze / "taxi_zones").exists():
        zones = clean_zones(spark.read.parquet(str(cfg.paths.bronze / "taxi_zones")))
        _write(zones, silver / "taxi_zones", partition=False)
        stats["taxi_zones"] = {"silver_rows": zones.count()}
    return stats
