# NYC Mobility & Weather Lakehouse

**Does the weather decide how New York moves?** An end-to-end data engineering project that
ingests every NYC yellow taxi trip, every Citi Bike ride and hourly weather, builds a
medallion lakehouse with PySpark, models a star schema with dbt, orchestrates it with Dagster,
and ends with a statistical analysis and an interactive dashboard.

![Dashboard](docs/images/dashboard.png)

Runs entirely on free tools: on a laptop (Docker) and on **Databricks Free Edition**.

```mermaid
flowchart LR
    subgraph Sources
        A[NYC TLC<br/>yellow taxi parquet]
        B[Citi Bike<br/>trip CSV zips]
        C[Open-Meteo<br/>hourly weather API]
    end
    subgraph Lakehouse["Lakehouse (PySpark)"]
        L[(landing<br/>raw files)] --> BR[(bronze<br/>typed + lineage)]
        BR --> S[(silver<br/>clean, deduped)]
        BR --> Q[(quarantine<br/>rows + reject reason)]
    end
    subgraph Gold["Gold (dbt)"]
        ST[staging views] --> D[dims: date, zone,<br/>station, weather]
        ST --> F[facts: taxi trips,<br/>bike trips, hourly]
        F --> M[marts: weather impact,<br/>temperature, zones, DQ]
    end
    A & B & C -->|Python ingest| L
    S --> ST
    Q --> M
    M --> N[Jupyter analysis<br/>+ regression]
    M --> DB[Streamlit dashboard]
    O{{Dagster}} -.orchestrates.-> L & BR & S & ST
```

![Dagster asset lineage](docs/images/dagster.png)

![dbt lineage](docs/images/dbt.png)

On Databricks Free Edition, Unity Catalog tracks the same lineage from the Delta tables built by the job and dbt:

![Unity Catalog lineage on Databricks](docs/images/databricks_lineage.png)

## What this project demonstrates

| Skill | Where |
|---|---|
| **Python ETL**: idempotent downloads, retries, atomic writes, a file manifest with checksums | `src/mobility/ingest/` |
| **PySpark**: explicit schemas, schema drift handling, `arrays_zip` + `explode` on nested JSON, deduplication, partition-level overwrite | `src/mobility/transforms/`, `src/mobility/spark/jobs.py` |
| **Data quality**: rule-based quarantine with a reason per row instead of silent drops; 60+ dbt tests incl. custom generic and reconciliation tests | `transforms/common.py`, `dbt/tests/` |
| **Data modelling**: Kimball star schema (facts at trip and hour grain, conformed date dimension), incremental fact tables | `dbt/models/marts/` |
| **SQL**: CTEs, window functions, baselines and indexes, cross-database macros (`adapter.dispatch`) | `dbt/models/`, `dbt/macros/` |
| **Databricks**: Unity Catalog volumes, Delta Lake (`replaceWhere`, `MERGE`, time travel, history), Asset Bundles, Lakeflow Jobs on serverless | `databricks/`, `databricks.yml` |
| **Orchestration**: Dagster software-defined assets with dbt lineage and a monthly schedule | `orchestration/definitions.py` |
| **Engineering practice**: Docker, unit tests for Spark code, CI that runs the full pipeline and checks the SQL on two engines | `Dockerfile`, `tests/`, `.github/workflows/ci.yml` |
| **Analysis**: hour-of-week baselines, OLS regression with robust errors, dashboard | `analysis/` |
| **BI**: Power BI star schema (TMDL, version-controlled), DAX measures incl. a same-time dry baseline | `powerbi/` |

## Data sources (all free and public)

| Source | What | Size per month |
|---|---|---|
| [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) | Yellow taxi trips (parquet) + taxi zone lookup | ~60 MB, ~3.5M trips |
| [Citi Bike System Data](https://citibikenyc.com/system-data) | Bike share rides (zipped CSV) | ~1 GB, ~5M rides |
| [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) | Hourly weather at Central Park, no API key | a few KB |

## Quick start

Full step-by-step setup for Windows: **[docs/SETUP_WINDOWS.md](docs/SETUP_WINDOWS.md)**.

```bash
docker compose build                                   # once, ~10 min
docker compose run --rm app make sample                # synthetic data, whole pipeline, ~2 min
docker compose up dashboard                            # http://localhost:8501
```

Then with real data (edit `config/pipeline.yml` to choose the months):

```bash
docker compose run --rm app mobility clean
docker compose run --rm app mobility ingest            # downloads ~3 GB for 3 months
docker compose run --rm app mobility all               # bronze -> silver -> gold + tests
docker compose up dagster dashboard jupyter dbt-docs   # :3000  :8501  :8888  :8080
```

| Command | What it does |
|---|---|
| `mobility sample` | Writes synthetic files in the real formats (incl. dirty rows), no internet needed |
| `mobility ingest` | Downloads the configured months into `data/landing` |
| `mobility bronze` / `silver` | Spark jobs, one layer each |
| `mobility gold` | `dbt seed` + `dbt build` (models and tests) + `dbt docs generate` |
| `mobility all` | bronze + silver + gold |
| `mobility export-bi` | Writes the gold tables to `powerbi/data/*.parquet` for Power BI Desktop |

## Layers

| Layer | Format (local / Databricks) | Contents |
|---|---|---|
| landing | raw files / UC volume | Exactly what the source published, plus `_manifest.jsonl` (url, size, sha256) |
| bronze | parquet / Delta | Conformed column names and types, `_source_file`, `_ingested_at`, partitioned by month |
| silver | parquet / Delta | Deduplicated, derived columns (duration, speed, tip %, distance), valid rows only |
| quarantine | parquet / Delta | Rejected rows with `reject_reason` (e.g. `negative_amount`, `pickup_outside_file_month`) |
| gold | DuckDB / Databricks SQL | dbt star schema and marts |

### Gold model

- `dim_date`, `dim_zone`, `dim_station`, `dim_weather_condition`
- `fct_taxi_trips` (grain: trip, incremental), `fct_bike_trips` (grain: ride, incremental)
- `fct_hourly_mobility` (grain: hour) joins taxi demand, bike demand and weather
- `mart_weather_impact`, `mart_temperature_curve`, `mart_zone_daily`, `mart_data_quality`

## Findings

Data: June–August 2025 · 10.8M yellow taxi trips · 14.9M Citi Bike rides · 2,208 hourly weather observations (Central Park).

1. **Rain cuts Citi Bike demand by 22%** (95% CI 19–26%, p < 0.0001), holding hour of day, weekday/weekend and temperature constant.
2. **Rain raises yellow taxi demand by 9%** (95% CI 7–12%, p < 0.0001): part of the lost bike demand moves to cabs.
3. **The heavier the rain, the bigger the shift.** Versus a typical dry hour, bike demand is 0.81 in light rain and 0.75 in moderate rain; taxi demand is 1.07 in both.
4. **Bikes peak at 20–29 °C.** Below 15 °C bike demand is ~20% lower; above 35 °C it is 8% lower while taxi demand jumps 17% (only 43 such hours, so treat as indicative).
5. **Data quality:** ~8% of taxi records fail quality rules, mostly refunds/voids with negative amounts (6.3–7.3%) and zero-duration trips (1.3–1.6%). Citi Bike data is 99.96% clean.

**Limits:** one weather station for the whole city; correlation, not causation; summer only (winter may differ).

## Design decisions

- **Quarantine instead of filter.** Bad rows are kept with a reason, so data loss is visible
  and measurable (`mart_data_quality`).
- **Same transforms everywhere.** `src/mobility/transforms` are pure functions (DataFrame in,
  DataFrame out). The local jobs and the Databricks notebooks only differ in I/O.
- **Naive timestamps on purpose.** Sources publish New York wall-clock time. Silver stores
  `TIMESTAMP_NTZ` with a UTC Spark session so no engine shifts the hours.
- **Baselines, not raw averages.** Rainy hours are compared with dry hours of the same
  hour of day and day type; raw averages would mix in night-time and weekend effects.
- **Two engines, one SQL.** CI runs the dbt project on DuckDB and on Spark SQL.

## Repository layout

```
config/pipeline.yml            months, source URLs, quality thresholds
src/mobility/ingest/           download + landing
src/mobility/transforms/       pure PySpark transformations (unit tested)
src/mobility/spark/            local Spark session and jobs
dbt/                           staging -> intermediate -> marts, tests, macros, seeds
orchestration/                 Dagster assets and schedule
analysis/notebooks/            the analysis notebook
analysis/dashboard/            Streamlit app
powerbi/                       Power BI semantic model + report guide (see powerbi/README.md)
databricks/ + databricks.yml   Databricks Free Edition notebooks, job, bundle
tests/                         pytest unit + smoke tests
docs/                          setup guides and the project roadmap
```
