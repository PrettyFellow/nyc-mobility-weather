# Setup on Windows (step by step)

Everything technical (Python, Java, Spark, dbt, Dagster, Jupyter) runs **inside one Docker
container**, so you install only four programs on Windows and nothing can conflict with
other Python installs on your PC.

**Your PC:** Windows 10 (22H2) or 11, 16 GB RAM recommended (8 GB works: see
"Low memory" below), ~25 GB free disk for 3 months of data.

---

## 1. Download and install (about 30 minutes, all free)

| # | What | Where | Notes |
|---|---|---|---|
| 1 | **WSL 2** (Linux inside Windows, Docker needs it) | Open **PowerShell as Administrator** and run `wsl --install`, then restart | If it says it's already installed, run `wsl --update` |
| 2 | **Docker Desktop** | https://www.docker.com/products/docker-desktop/ | Free for personal use and learning. During install keep "Use WSL 2" ticked. Start it once and wait for "Engine running" |
| 3 | **Git for Windows** | https://git-scm.com/download/win | Defaults are fine |
| 4 | **VS Code** | https://code.visualstudio.com/ | Then install the extensions: *Python*, *Jupyter*, *Container Tools* (Docker), and optionally *dbt Power User* and *Databricks* |
| 5 | **GitHub account** | https://github.com/signup | Your portfolio lives here |
| 6 | **Databricks Free Edition** account (for part 8) | https://login.databricks.com/?intent=CE_SIGN_UP | No credit card |

Check it worked. In a normal PowerShell:

```powershell
wsl --status
docker --version
docker compose version
git --version
```

## 2. Put the project on your PC

1. Unzip `nyc-mobility-weather.zip` to **`C:\projects\nyc-mobility-weather`**.
   Avoid OneDrive, Desktop or Documents folders: sync tools slow Spark down and lock files.
2. Open the folder in VS Code (`File > Open Folder`), then open a terminal there
   (`Terminal > New Terminal`, PowerShell).

## 3. Put it on GitHub (your portfolio)

1. On github.com click **New repository**, name it `nyc-mobility-weather`, Public,
   **don't** add a README (the project has one).
2. In the VS Code terminal:

```powershell
git init -b main
git add .
git commit -m "NYC mobility & weather lakehouse: initial project"
git remote add origin https://github.com/<your-user>/nyc-mobility-weather.git
git push -u origin main
```

GitHub Actions (the **Actions** tab) will now run the CI on every push: lint, unit tests,
the whole pipeline on sample data and the SQL check on Spark. A green badge is a good sign
for recruiters.

## 4. Build the container (once, ~10 minutes)

```powershell
docker compose build
```

## 5. First run with synthetic data (2 minutes, no downloads)

```powershell
docker compose run --rm app make sample
docker compose run --rm app pytest -q
```

You should see dbt finish with `PASS=75 WARN=0 ERROR=0` and `11 passed` from pytest.

## 6. Open the tools

```powershell
docker compose up dagster dashboard jupyter dbt-docs
```

| Tool | Open in your browser | What to look at |
|---|---|---|
| Dagster | http://localhost:3000 | *Assets > View global asset lineage*: the whole pipeline as a graph. Click **Materialize all** to run it |
| Dashboard | http://localhost:8501 | The final product |
| Jupyter | http://localhost:8888 | `analysis/notebooks/weather_impact_analysis.ipynb` |
| dbt docs | http://localhost:8080 | Every model, column, test and the lineage graph |

Stop everything with `Ctrl+C` in that terminal.

## 7. Real data

1. Pick the months in `config/pipeline.yml` (default: June to August 2025). Start with
   **one month** to check everything, then add more.
2. Run:

```powershell
docker compose run --rm app mobility clean     # removes the synthetic sample data
docker compose run --rm app mobility ingest    # ~1.1 GB per month, mostly Citi Bike
docker compose run --rm app mobility all       # 5-20 minutes depending on your PC
```

3. Open Jupyter, run the notebook top to bottom, and write the conclusions in its last
   section and in the README's *Findings*.
4. Take 2 or 3 screenshots (dashboard, Dagster lineage, dbt lineage), save them in
   `docs/images/`, add them to the README, commit and push.

## 8. Databricks Free Edition

Follow [DATABRICKS.md](DATABRICKS.md). It runs the same PySpark code on Databricks with Delta
tables, deploys it as a scheduled Job, and builds the dbt models on a Databricks SQL warehouse.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `docker: command not found` or "cannot connect to the Docker daemon" | Start Docker Desktop and wait for "Engine running" |
| Spark `OutOfMemoryError` or the container gets killed | **Low memory:** create `.env` with `SPARK_DRIVER_MEMORY=2g` and use one month. Or give WSL more RAM: create `C:\Users\<you>\.wslconfig` with `[wsl2]` and `memory=10GB`, then `wsl --shutdown` |
| `port is already allocated` | Something else uses that port; stop it, or change the left number in `docker-compose.yml` (e.g. `"127.0.0.1:3001:3000"`) |
| `make: ... missing separator` or `\r` errors | Line endings were converted to Windows style. The repo's `.gitattributes` prevents this for fresh clones; in VS Code switch `CRLF` to `LF` in the status bar for that file |
| Slow file access | Normal on Windows-mounted folders. For a big speed-up, clone the repo inside WSL (`\\wsl$\Ubuntu\home\<you>\`) and open it with VS Code's *WSL* extension |
| A download fails | Re-run `mobility ingest`: finished files are skipped, failed ones are retried |
| dbt says the database is locked | Close the dashboard/Jupyter (they read the same DuckDB file) while `mobility gold` runs |
