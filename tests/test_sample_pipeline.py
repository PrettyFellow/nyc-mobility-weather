"""End-to-end smoke test: synthetic landing data -> bronze -> silver."""
import duckdb

from mobility.config import Config, Paths
from mobility.sample_data import write_sample
from mobility.spark.jobs import run_bronze, run_silver


def test_sample_to_silver(spark, tmp_path, quality):
    cfg = Config(months=["2025-02"], sources={}, quality=quality, paths=Paths(tmp_path))
    write_sample(cfg.paths.landing, cfg.months, scale=0.05)
    run_bronze(spark, cfg)
    stats = run_silver(spark, cfg)
    assert stats["taxi_trips"]["silver_rows"] > 0
    assert stats["taxi_trips"]["quarantined_rows"] > 0
    assert stats["weather_hourly"]["silver_rows"] == 28 * 24
    # silver is readable by DuckDB with naive (wall-clock) timestamps
    con = duckdb.connect()
    typ = con.execute(f"describe select pickup_at from read_parquet("
                  f"'{tmp_path}/silver/taxi_trips/**/*.parquet')").fetchone()[1]
    assert typ == "TIMESTAMP"
