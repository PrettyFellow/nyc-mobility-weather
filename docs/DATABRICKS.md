# Running on Databricks Free Edition

The same transformation code (`src/mobility/transforms`) runs on Databricks serverless
compute and writes **Delta tables** in Unity Catalog. The gold layer is the same dbt project,
pointed at the Databricks SQL warehouse instead of DuckDB.

Free Edition limits that shape this design
([docs](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)):
serverless compute only, one small SQL warehouse, and **outbound internet restricted to
trusted domains**. So the raw files are downloaded on your PC and uploaded to a volume.

Use **one month** on Databricks (e.g. `2025-06`): enough to show everything, quick to upload.

## 1. Account and credentials

1. Sign up at https://login.databricks.com/?intent=CE_SIGN_UP (Free Edition; no credit card). Note your workspace URL
   (looks like `https://dbc-xxxxxxxx-xxxx.cloud.databricks.com`).
2. Create a personal access token: click your avatar (top right) > **Settings** >
   **Developer** > **Access tokens** > **Generate new token**. Copy it.
3. Find the SQL warehouse details: **SQL Warehouses** > your warehouse (Free Edition creates
   one) > **Connection details**: copy *Server hostname* and *HTTP path*.
4. In the project folder copy `.env.example` to `.env` and fill in the values.
   `.env` is in `.gitignore`: never commit it.

Check the CLI can reach your workspace:

```powershell
docker compose run --rm app databricks current-user me
```

## 2. Deploy the notebooks and the job (Asset Bundle)

```powershell
docker compose run --rm app databricks bundle validate
docker compose run --rm app databricks bundle deploy
```

This uploads the repo to `Workspace > Users > <you> > .bundle > nyc_mobility_weather > dev`
and creates the job **[dev <you>] NYC mobility lakehouse**.

## 3. Create the schemas and the volume

In the workspace open `.bundle/nyc_mobility_weather/dev/files/databricks/notebooks/00_setup`
and click **Run all**. It creates `workspace.mobility_raw.landing` (a volume) and the
bronze, silver and quarantine schemas.

## 4. Upload the raw files

You need the month downloaded locally first (`mobility ingest`, see SETUP_WINDOWS.md step 7).

```powershell
docker compose run --rm app bash -c '
  V=dbfs:/Volumes/workspace/mobility_raw/landing
  databricks fs cp -r data/landing/zones   $V/zones   --overwrite
  databricks fs cp -r data/landing/weather $V/weather --overwrite
  databricks fs cp    data/landing/taxi/yellow_tripdata_2025-06.parquet $V/taxi/yellow_tripdata_2025-06.parquet --overwrite
  databricks fs cp -r data/landing/bike/2025-06 $V/bike/2025-06 --overwrite' 
```

The Citi Bike month is ~1 GB, so this takes a while on a slow upload. You can also drag and
drop files in the UI: **Catalog > workspace > mobility_raw > landing > Upload to this volume**.

## 5. Run the pipeline as a Job

```powershell
docker compose run --rm app databricks bundle run mobility_lakehouse --params months=2025-06
```

Or in the UI: **Jobs & Pipelines** > the job > **Run now**. Watch the bronze and silver tasks,
then explore the tables in **Catalog**. The silver notebook ends with `DESCRIBE HISTORY` and a
time-travel query.

## 6. Build the gold layer with dbt on the SQL warehouse

```powershell
docker compose run --rm -e DBT_TARGET=databricks app bash -c "cd dbt && dbt seed --profiles-dir . && dbt build --profiles-dir . --exclude resource_type:seed"
```

The models land in `workspace.mobility_marts`, `workspace.mobility_staging`, etc. Fact tables
are incremental with a Delta `MERGE`.

## 7. Show it off inside Databricks (optional, good for screenshots)

- **Dashboards > Create dashboard**: add `workspace.mobility_marts.fct_hourly_mobility` and
  `mart_weather_impact` as datasets and rebuild two or three charts from the Streamlit app.
- **Genie**: create a space on the marts and ask "How much do bike trips drop when it rains?"
- **Catalog > a table > Lineage**: Unity Catalog draws the bronze → silver → gold lineage.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Error: default auth: cannot configure default credentials` | `.env` missing or values wrong; `DATABRICKS_HOST` must start with `https://` |
| Token generation is not available | Use browser sign-in instead: install the CLI on Windows (`winget install Databricks.DatabricksCLI`), run `databricks auth login --host <workspace-url>`, and run the bundle and `fs cp` commands from PowerShell |
| `PATH_NOT_FOUND` in the bronze notebook | The files are not in the volume yet, or a month folder name differs from `months` |
| dbt cannot connect | `DBT_DATABRICKS_HOST` is the hostname **without** `https://`; the warehouse may be starting (wait a minute) |
| Usage limit messages | Free Edition has daily quotas. Use one month and wait until the next day |
