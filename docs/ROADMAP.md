# Project plan: learn it, own it, show it

The code works end to end, but a portfolio project only helps if you can explain every part
in an interview. Work through the phases in order. Each one ends with something visible
(a commit, a screenshot, a paragraph in the README).

Rough time: 4 to 6 weeks at 1 to 2 hours a day.

## Phase 1: Run it (day 1-2)
- Follow `SETUP_WINDOWS.md` up to step 6 with the sample data.
- Open Dagster's lineage graph and dbt docs; trace one taxi trip from landing to the dashboard.
- **Deliverable:** repo on GitHub with a green CI badge.

## Phase 2: Extract & load, Python (day 3-5)
- Read `src/mobility/ingest/`. Understand: idempotency (re-running is safe), atomic writes
  (`.part` then rename), retries with backoff, the manifest with sha256.
- Download one real month (`mobility ingest --months 2025-06`) and inspect the raw files
  with DuckDB: `duckdb -c "describe select * from 'data/landing/taxi/*.parquet'"`.
- **Exercise:** add a 4th source, e.g. TLC **green taxi** or **high-volume for-hire
  (Uber/Lyft)** files (same URL pattern, `green_tripdata_` / `fhvhv_tripdata_`).

## Phase 3: PySpark, bronze & silver (week 2)
- Read `transforms/` and the tests in `tests/`. Run `pytest -q`.
- Learn: explicit schemas vs inference, `unionByName(allowMissingColumns=True)` for schema
  drift, `arrays_zip` + `explode`, partition overwrite, why quarantine beats `filter`.
- Look at the Spark UI while `mobility silver` runs (add `-p 4040:4040` to the run command
  and open http://localhost:4040): stages, shuffles, partitions.
- **Exercise:** add a quality rule (e.g. taxi `passenger_count > 6`) with a unit test,
  then see it in `mart_data_quality`.

## Phase 4: Data modelling & SQL with dbt (week 3)
- Read the models in the order staging → intermediate → marts; draw the star schema yourself
  (fact grain, dimensions, keys). Put the drawing in the README.
- Learn: `ref`/`source`, materializations, incremental models, generic vs singular tests,
  macros and `adapter.dispatch`, seeds, `dbt docs`.
- **Exercise:** build `mart_station_daily` (rides per station per day + wet-hour share) with
  tests, and add it to the dashboard.

## Phase 5: Databricks (week 4)
- Follow `DATABRICKS.md` with one month.
- Learn: Unity Catalog (catalog.schema.table, volumes), Delta Lake (`replaceWhere`, `MERGE`,
  `DESCRIBE HISTORY`, `VERSION AS OF`), serverless Jobs, Asset Bundles.
- **Exercise:** add a third task to the job that runs `OPTIMIZE` on the silver tables, or
  rebuild silver as a Lakeflow Declarative Pipeline with expectations.
- **Deliverable:** screenshots of the job run and the Unity Catalog lineage in the README.

## Phase 6: Analysis (week 5)
- Run the notebook on real data (3 months or more). Read every number before you trust it.
- Write the conclusions: 3 to 5 findings, each a number with a confidence interval and a
  recommendation ("rebalance X% fewer bikes before forecast rain").
- Polish the dashboard and put a GIF or screenshot at the top of the README.
- **Deliverable:** the README *Findings* section.

## Phase 7: Present it (week 6)
- **CV bullet examples** (replace the numbers with yours):
  - "Built a medallion lakehouse (PySpark, Delta Lake, Databricks) ingesting 15M+ NYC taxi and
    Citi Bike trips with automated quality checks quarantining 1.2% of bad records."
  - "Modelled a Kimball star schema in dbt (17 models, 60+ tests) running on DuckDB and
    Databricks SQL from one codebase; orchestrated with Dagster; CI on GitHub Actions."
  - "Quantified weather impact on urban mobility: rain cuts bike demand by X% (95% CI) while
    taxi demand rises Y%; delivered as a Streamlit dashboard."
- **LinkedIn post:** the question, one chart, one finding, the link to the repo.
- **Interview stories** to practise (2 minutes each): schema drift in the TLC files; why
  quarantine; incremental models and late data; local vs Databricks trade-offs; what you'd
  change at 100x the data.

## Ideas to make it yours (pick one or two)
- Add **Uber/Lyft (fhvhv)** data: taxi vs ride-hailing vs bike.
- Map Citi Bike stations to taxi zones with a spatial join (DuckDB `spatial` extension and
  the TLC zone shapefile) and compare modes per neighbourhood.
- Add events (NYC public holidays, marathon day, a heat wave) as a dimension.
- Add a streaming piece: Citi Bike's live GBFS feed every minute with Spark Structured
  Streaming or a small Python consumer.
- Data contracts on silver with `dbt` model contracts or Great Expectations.
