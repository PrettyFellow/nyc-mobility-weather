"""Open-Meteo hourly weather: flatten the column-oriented JSON into one row per hour."""
from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

HOURLY_FIELDS = [
    "temperature_2m", "apparent_temperature", "relative_humidity_2m", "precipitation",
    "rain", "snowfall", "cloud_cover", "wind_speed_10m", "weather_code",
]


def flatten_weather(raw: DataFrame, month: str) -> DataFrame:
    """Bronze: the API returns {"hourly": {"time": [...], "rain": [...], ...}}.
    arrays_zip + explode turns those parallel arrays into rows."""
    present = [f for f in HOURLY_FIELDS if f in raw.select("hourly.*").columns]
    zipped = F.arrays_zip(*([F.col("hourly.time").alias("time")]
                            + [F.col(f"hourly.{f}").alias(f) for f in present]))
    exploded = raw.select(
        F.col("latitude"), F.col("longitude"), F.col("timezone"),
        F.explode(zipped).alias("h"),
    )
    cols = [F.col("h.time").alias("observed_at_raw")]
    cols += [F.col(f"h.{f}").alias(f) if f in present else F.lit(None).alias(f)
             for f in HOURLY_FIELDS]
    return exploded.select("latitude", "longitude", "timezone", *cols,
                           F.lit(month).alias("month"))


def clean_weather(bronze: DataFrame) -> DataFrame:
    df = (
        bronze.withColumn(
            "observed_at", F.to_timestamp("observed_at_raw", "yyyy-MM-dd'T'HH:mm"))
        .withColumn("temperature_c", F.col("temperature_2m").cast("double"))
        .withColumn("feels_like_c", F.col("apparent_temperature").cast("double"))
        .withColumn("humidity_pct", F.col("relative_humidity_2m").cast("double"))
        .withColumn("precipitation_mm", F.col("precipitation").cast("double"))
        .withColumn("rain_mm", F.col("rain").cast("double"))
        .withColumn("snowfall_cm", F.col("snowfall").cast("double"))
        .withColumn("cloud_cover_pct", F.col("cloud_cover").cast("double"))
        .withColumn("wind_speed_kmh", F.col("wind_speed_10m").cast("double"))
        .withColumn("weather_code", F.col("weather_code").cast("int"))
        .filter(F.col("observed_at").isNotNull() & F.col("temperature_c").isNotNull())
        # Clocks going back in November produce a repeated local hour: keep one.
        .dropDuplicates(["observed_at"])
    )
    return df.select(
        F.col("observed_at").cast("timestamp_ntz").alias("observed_at"),
        "temperature_c", "feels_like_c", "humidity_pct", "precipitation_mm", "rain_mm",
        "snowfall_cm", "cloud_cover_pct", "wind_speed_kmh", "weather_code",
        (F.col("precipitation_mm") >= 0.1).alias("is_wet_hour"),
        "month",
    )
