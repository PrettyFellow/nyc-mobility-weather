"""Dagster orchestration: the whole pipeline as a graph of software-defined assets.

Start the UI with:   dagster dev -m orchestration.definitions   (then open localhost:3000)

landing_files -> bronze_tables -> silver/* + quarantine/* -> dbt models (gold)
"""

import os

from dagster import (
    AssetExecutionContext,
    AssetKey,
    AssetSpec,
    Definitions,
    MaterializeResult,
    ScheduleDefinition,
    asset,
    define_asset_job,
    multi_asset,
)
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

from mobility.config import REPO_ROOT, load_config

CFG = load_config()
os.environ.setdefault("MOBILITY_DATA_DIR", str(CFG.paths.root))  # read by dbt profiles.yml

DBT_PROJECT = DbtProject(project_dir=REPO_ROOT / "dbt", profiles_dir=REPO_ROOT / "dbt")
DBT_PROJECT.prepare_if_dev()  # builds the dbt manifest when running `dagster dev`


@asset(group_name="extract", description="Raw files downloaded into data/landing.")
def landing_files(context: AssetExecutionContext) -> MaterializeResult:
    from mobility.ingest.sources import ingest_all
    from mobility.sample_data import is_sample

    if is_sample(CFG.paths.landing):
        context.log.warning("Landing zone holds synthetic sample data: skipping downloads.")
    else:
        ingest_all(CFG)
    size_mb = sum(p.stat().st_size for p in CFG.paths.landing.rglob("*") if p.is_file()) / 1e6
    return MaterializeResult(metadata={"months": CFG.months, "landing_size_mb": round(size_mb, 1)})


@asset(group_name="lakehouse", deps=[landing_files],
       description="Landing files conformed to typed parquet with lineage columns.")
def bronze_tables() -> None:
    from mobility.spark.jobs import run_bronze
    from mobility.spark.session import get_spark

    run_bronze(get_spark(), CFG)


SILVER_TABLES = ["taxi_trips", "bike_trips", "weather_hourly", "taxi_zones"]


@multi_asset(
    group_name="lakehouse",
    specs=[AssetSpec(AssetKey(["silver", t]), deps=[bronze_tables]) for t in SILVER_TABLES]
    + [AssetSpec(AssetKey(["quarantine", t]), deps=[bronze_tables])
       for t in ("taxi_trips", "bike_trips")],
)
def silver_tables(context: AssetExecutionContext):
    from mobility.spark.jobs import run_silver
    from mobility.spark.session import get_spark

    stats = run_silver(get_spark(), CFG)
    for table in SILVER_TABLES:
        yield MaterializeResult(asset_key=AssetKey(["silver", table]),
                                metadata=stats.get(table, {}))
    for table in ("taxi_trips", "bike_trips"):
        yield MaterializeResult(
            asset_key=AssetKey(["quarantine", table]),
            metadata={"quarantined_rows": stats.get(table, {}).get("quarantined_rows", 0)})


@dbt_assets(manifest=DBT_PROJECT.manifest_path)
def gold_dbt_models(context: AssetExecutionContext, dbt: DbtCliResource):
    """Every dbt seed, model and test. Sources `silver.*` link to the Spark assets above."""
    yield from dbt.cli(["build"], context=context).stream()


full_pipeline = define_asset_job("full_pipeline", selection="*")

defs = Definitions(
    assets=[landing_files, bronze_tables, silver_tables, gold_dbt_models],
    jobs=[full_pipeline],
    schedules=[
        # TLC publishes trip data with about a two month delay; check monthly.
        ScheduleDefinition(job=full_pipeline, cron_schedule="0 6 10 * *",
                           execution_timezone="America/New_York"),
    ],
    resources={"dbt": DbtCliResource(project_dir=DBT_PROJECT)},
)
