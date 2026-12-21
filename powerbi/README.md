# Power BI layer

A classic Power BI layer on top of the gold star schema: a semantic model (star schema +
DAX measures) and a four-page report. Power BI Desktop is free and runs on Windows.

```
dbt gold (DuckDB, in Docker)  --mobility export-bi-->  powerbi/data/*.parquet  -->  Power BI Desktop
```

Power BI Desktop runs on Windows, outside Docker, so it can't open the DuckDB file in the
Docker volume. `mobility export-bi` writes each gold table to a Parquet file in
`powerbi/data/`. That folder is inside the code folder, so Windows can see it. Power BI
imports those files.

## Setup (5 minutes)

1. Build the gold layer if you haven't yet, then export it:

   ```powershell
   cd C:\Projects\nyc-mobility-weather
   docker compose run --rm app mobility export-bi
   ```

   It prints the row count of each file. `powerbi\data\` now holds 7 `.parquet` files
   (about 250 MB for June to August 2025). The folder is in `.gitignore`.

2. Open `powerbi\NYCMobility.pbip` in Power BI Desktop (double-click it).
   If Power BI says the format isn't enabled, go to *File > Options and settings > Options >
   Preview features*, tick **Power BI Project (.pbip) save option** and
   **Store semantic model using TMDL format**, restart Power BI and open the file again.

3. Click **Refresh** on the Home ribbon. The data loads in about a minute.

   If your repository isn't in `C:\Projects\nyc-mobility-weather`, go to
   *Home > Transform data > Edit parameters* and set **DataFolder** to your
   `...\powerbi\data\` folder. Keep the trailing backslash.

4. The four report pages are already built: Overview, Weather impact, Where and Data
   quality. Open the **Model view** (third icon on the left) to see the star schema.
   If Power BI says the report format isn't supported, also tick
   **Store reports using enhanced metadata format (PBIR)** in Preview features.

After new data: run step 1 again, then **Refresh** in Power BI.

## The model

```
                 dim_date
                    |
                 dim_hour  (one row per hour + that hour's weather)
                /        \
   fct_taxi_trips        fct_bike_trips
         |                      |
      dim_zone             dim_station

   mart_data_quality (standalone)
```

| Table | Grain | Relationship |
|---|---|---|
| `fct_taxi_trips` | one taxi trip | `hour_at` -> `dim_hour`, `pickup_zone_key` -> `dim_zone` (`dropoff_zone_key` inactive) |
| `fct_bike_trips` | one bike ride | `hour_at` -> `dim_hour`, `start_station_key` -> `dim_station` (`end_station_key` inactive) |
| `dim_hour` | one hour | `date_key` -> `dim_date` |
| `dim_date`, `dim_zone`, `dim_station` | one day / zone / station | |
| `mart_data_quality` | source x month x rule | none, it's already aggregated |

**Why a `dim_hour` between the facts and `dim_date`?** The weather is measured per hour, so
the hour is the level where trips and weather meet. Putting the weather on `dim_hour` lets
any taxi or bike measure be sliced by rain or temperature. `dim_hour` is linked to
`dim_date`, so a date filter reaches the facts through it. Linking the facts to `dim_date`
directly as well would create two paths, and Power BI would switch one off.

**Model choices worth mentioning:** every relationship filters one way, from dimension to
fact. Keys are hidden, so report builders only see attributes. Implicit measures are
switched off, so every number comes from a named, documented DAX measure. `month_name` and
`day_name` sort by their number columns. Station coordinates are tagged as latitude and
longitude for map visuals.

The whole model is text (TMDL) in `NYCMobility.SemanticModel/definition/` and is generated
by `scripts/build_powerbi_model.py`. Once you have saved the project in Power BI Desktop,
make changes in Power BI and save: Desktop then owns the files, and the script won't
overwrite them unless you pass `--force`.

## The measures

| Measure | What it means |
|---|---|
| `Taxi Trips`, `Bike Trips` | Row counts of the fact tables |
| `Taxi Revenue`, `Avg Taxi Fare`, `Avg Tip %` | Money. Tips are only recorded for card payments |
| `Member Share %`, `E-bike Share %` | Share of bike rides by members / on e-bikes |
| `Bike Share of Trips %` | Bike rides / (bike rides + taxi trips) |
| `Hours`, `Wet Hours %`, `Total Rain (mm)`, `Avg Temperature (C)` | Weather side, from `dim_hour` |
| `Taxi Trips per Hour`, `Bike Trips per Hour` | Trips / hours in the selection |
| `Taxi Trips Dry Baseline`, `Bike Trips Dry Baseline` | Trips you'd expect if the selected hours had been dry |
| `Taxi vs Dry Baseline %`, `Bike vs Dry Baseline %` | Actual trips vs that baseline. **The rain effect** |

**How the baseline works.** Raw averages are misleading here: rain falls more often at busy
times, so "all wet hours vs all dry hours" mixes the weather with the time of day. The
baseline measure loops over each hour of day and weekday/weekend in the selection. For each
one it multiplies the number of selected hours by the average trips in *dry* hours at that
same time. Weather filters are removed for the baseline, date filters are kept:

```dax
SUMX (
    SUMMARIZE ( dim_hour, dim_hour[hour_of_day], dim_hour[is_weekend] ),
    VAR hours_selected = CALCULATE ( [Hours] )
    VAR dry_avg =
        CALCULATE (
            [Bike Trips per Hour],
            REMOVEFILTERS ( dim_hour[precipitation_band], ... ),   -- drop weather filters
            dim_hour[is_wet_hour] = FALSE ()                          -- dry hours only
        )
    RETURN hours_selected * dry_avg
)
```

Put `precipitation_band` on an axis, or filter `is_wet_hour = True`, and
`Bike vs Dry Baseline %` reads as "bike demand in rain compared with a normal dry hour at the
same time". On June to August 2025 it should be about **-20% for bikes and +7% for taxis**, the
same as the Streamlit dashboard. The regression in the notebook gives -22% and +9%,
because it also holds temperature constant.

## The report pages

The pages are generated by `scripts/build_powerbi_report.py` as PBIR (the text format of
Power BI reports), the same way the model is. After you save the report in Power BI Desktop,
edit it there: the script won't overwrite it unless you pass `--force`. The tables below
list what each page holds, so you can rebuild or extend them by hand.

### Page 1: Overview

| Visual | Fields |
|---|---|
| 4 cards | `Taxi Trips`, `Bike Trips`, `Taxi Revenue`, `Bike Share of Trips %` |
| Line chart "Trips per day" | X: `dim_date[date_day]`. Y: `Taxi Trips`, `Bike Trips` |
| Column chart "Trips by day of week" | X: `dim_date[day_name]`. Y: `Taxi Trips`, `Bike Trips` |
| 2 slicers | `dim_date[month_name]`, `dim_date[is_weekend]` |

### Page 2: Weather impact (the main page)

| Visual | Fields |
|---|---|
| Cards "Bikes / Taxis in rain vs a dry hour" | `Bike vs Dry Baseline %`, `Taxi vs Dry Baseline %`, each with a visual filter `dim_hour[is_wet_hour]` = True |
| Cards "Hours with rain", "Total rain (mm)" | `Wet Hours %`, `Total Rain (mm)` |
| Bar chart "Demand vs a dry hour, by rain intensity" | Y: `dim_hour[precipitation_band]`. X: both baseline % measures. Visual filter: band is not "0 dry" |
| Line chart "Trips per hour by temperature" | X: `dim_hour[temperature_band_c]`. Y: `Bike Trips per Hour`, `Taxi Trips per Hour`. Visual filter: `is_wet_hour` = False |
| Line chart "Bike trips per hour of day" | X: `dim_hour[hour_of_day]`. Y: `Bike Trips per Hour`. Legend: `dim_hour[is_wet_hour]` |

### Page 3: Where

| Visual | Fields |
|---|---|
| Bar chart "Taxi pickups by zone" | Y: `dim_zone[zone_name]`. X: `Taxi Trips`, sorted descending |
| Bar chart "Bike rides by start station" | Y: `dim_station[station_name]`. X: `Bike Trips`, sorted descending |
| Table "Taxi trips by borough" | `dim_zone[borough]`, `Taxi Trips`, `Avg Taxi Fare`, `Avg Tip %` |
| Slicer "Rainy hour?" | `dim_hour[is_wet_hour]` |

### Page 4: Data quality

| Visual | Fields |
|---|---|
| Cards | `Quarantined %`, `Rows` |
| Stacked bar chart | Y: `mart_data_quality[source]`. X: `Rows`. Legend: `status` |
| Table "Quarantined rows by rule" | `source`, `month`, `reject_reason`, `Rows`. Visual filter: `status` = quarantined |

**Ideas to extend it yourself** (good practice for interviews): a map of stations
(`dim_station[lat]`/`[lng]`, bubble size `Bike Trips`; enable maps under *File > Options >
Security*), a Top N filter on the zone chart, or a drill-through page per zone.

## Interview talking points

- "I exported the dbt gold layer to Parquet and imported it into a Power BI star schema with
  single-direction relationships, hidden keys and only explicit measures."
- "I added an hour dimension that carries the weather, so any measure can be sliced by rain
  without a fact-to-fact join."
- "The rain effect is a DAX measure with a same-time dry baseline, not a raw average, so it
  matches the dbt mart and the Streamlit dashboard."
- "The model is stored as TMDL text and generated from a script, so it's version-controlled
  and reviewable like the SQL."
