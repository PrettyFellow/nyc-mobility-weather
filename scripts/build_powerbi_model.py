"""Generates the Power BI project (PBIP) in powerbi/ from one Python description.

The semantic model is written as TMDL, the text format Power BI Desktop reads and writes,
so the model is reviewable in git like the dbt models. Run after changing this file:

    python scripts/build_powerbi_model.py

Then open powerbi/NYCMobility.pbip in Power BI Desktop.

Once you have saved the project in Power BI Desktop, Desktop owns these files (it adds its
own ids and settings), so this script stops and leaves them alone unless you pass --force.
"""
from __future__ import annotations

import json
import shutil
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "powerbi"
NAME = "NYCMobility"
DEFAULT_DATA_FOLDER = r"C:\Projects\nyc-mobility-weather\powerbi\data" + "\\"

# column: (name, tmdl dataType, M type, extra properties)
INT, DBL, STR, BOOL, DT = "int64", "double", "string", "boolean", "dateTime"
M_TYPE = {INT: "Int64.Type", DBL: "type number", STR: "type text", BOOL: "type logical",
          DT: "type datetime"}

TABLES: dict[str, dict] = {
    "dim_date": {
        "desc": "One row per calendar day.",
        "columns": [
            ("date_key", INT, {"isHidden": True, "isKey": True}),
            ("date_day", DT, {"formatString": "yyyy-mm-dd"}),
            ("year", INT, {}),
            ("month_of_year", INT, {"isHidden": True}),
            ("month_name", STR, {"sortByColumn": "month_of_year"}),
            ("day_of_month", INT, {}),
            ("day_of_week", INT, {"isHidden": True}),
            ("day_name", STR, {"sortByColumn": "day_of_week"}),
            ("is_weekend", BOOL, {}),
        ],
        "date_cols": ["date_day"],
    },
    "dim_hour": {
        "desc": "One row per hour, with that hour's weather in Central Park.",
        "columns": [
            ("hour_at", DT, {"isKey": True, "formatString": "yyyy-mm-dd hh:nn"}),
            ("date_key", INT, {"isHidden": True}),
            ("hour_of_day", INT, {}),
            ("is_weekend", BOOL, {}),
            ("temperature_c", DBL, {"formatString": "0.0"}),
            ("feels_like_c", DBL, {"formatString": "0.0"}),
            ("precipitation_mm", DBL, {"formatString": "0.0"}),
            ("wind_speed_kmh", DBL, {"formatString": "0.0"}),
            ("is_wet_hour", BOOL, {}),
            ("precipitation_band", STR, {}),
            ("temperature_band_c", INT, {}),
            ("condition_group", STR, {}),
        ],
        "measures": [
            ("Hours", "COUNTROWS ( dim_hour )", "#,##0",
             "Number of hours in the current selection."),
            ("Wet Hours %",
             "DIVIDE ( CALCULATE ( [Hours], dim_hour[is_wet_hour] = TRUE () ), [Hours] )",
             "0.0%", "Share of hours with at least 0.1 mm of rain."),
            ("Total Rain (mm)", "SUM ( dim_hour[precipitation_mm] )", "#,##0.0", None),
            ("Avg Temperature (C)", "AVERAGE ( dim_hour[temperature_c] )", "0.0", None),
        ],
    },
    "dim_zone": {
        "desc": "The 265 NYC taxi zones. Linked to taxi trips by pickup zone.",
        "columns": [
            ("zone_key", INT, {"isHidden": True, "isKey": True}),
            ("zone_name", STR, {}),
            ("borough", STR, {}),
            ("service_zone", STR, {}),
            ("is_airport", BOOL, {}),
            ("is_manhattan", BOOL, {}),
        ],
    },
    "dim_station": {
        "desc": "Citi Bike stations. Linked to bike trips by start station.",
        "columns": [
            ("station_key", STR, {"isHidden": True, "isKey": True}),
            ("station_name", STR, {}),
            ("lat", DBL, {"dataCategory": "Latitude", "summarizeBy": "none"}),
            ("lng", DBL, {"dataCategory": "Longitude", "summarizeBy": "none"}),
        ],
    },
    "fct_taxi_trips": {
        "desc": "One row per yellow taxi trip that passed the silver quality rules.",
        "columns": [
            ("hour_at", DT, {"isHidden": True}),
            ("pickup_zone_key", INT, {"isHidden": True}),
            ("dropoff_zone_key", INT, {"isHidden": True}),
            ("payment_description", STR, {}),
            ("passenger_count", INT, {"summarizeBy": "sum"}),
            ("trip_distance_mi", DBL, {"summarizeBy": "sum"}),
            ("duration_min", DBL, {"summarizeBy": "sum"}),
            ("fare_amount", DBL, {"summarizeBy": "sum"}),
            ("tip_amount", DBL, {"summarizeBy": "sum"}),
            ("tip_pct", DBL, {"isHidden": True}),
            ("total_amount", DBL, {"summarizeBy": "sum"}),
        ],
        "measures": [
            ("Taxi Trips", "COUNTROWS ( fct_taxi_trips )", "#,##0", None),
            ("Taxi Revenue", "SUM ( fct_taxi_trips[total_amount] )", "$#,##0", None),
            ("Avg Taxi Fare", "AVERAGE ( fct_taxi_trips[fare_amount] )", "$#,##0.00", None),
            ("Avg Tip %", "DIVIDE ( AVERAGE ( fct_taxi_trips[tip_pct] ), 100 )", "0.0%",
             "Average tip as a share of the fare. Tips are only recorded for card payments."),
            ("Avg Taxi Distance (mi)", "AVERAGE ( fct_taxi_trips[trip_distance_mi] )", "0.00",
             None),
            ("Avg Taxi Duration (min)", "AVERAGE ( fct_taxi_trips[duration_min] )", "0.0",
             None),
            ("Taxi Trips per Hour", "DIVIDE ( [Taxi Trips], [Hours] )", "#,##0", None),
            ("Taxi Trips Dry Baseline", None, "#,##0",
             "Taxi trips expected if every selected hour had been dry: for each hour of day "
             "and weekday/weekend, the dry-hour average times the number of hours selected."),
            ("Taxi vs Dry Baseline %",
             "VAR ratio = DIVIDE ( [Taxi Trips], [Taxi Trips Dry Baseline] ) "
             "RETURN IF ( NOT ISBLANK ( ratio ), ratio - 1 )", "+0.0%;-0.0%;0.0%",
             "Taxi demand compared with dry hours at the same time of day. "
             "Filter to wet hours to read the rain effect."),
        ],
    },
    "fct_bike_trips": {
        "desc": "One row per Citi Bike ride that passed the silver quality rules.",
        "columns": [
            ("hour_at", DT, {"isHidden": True}),
            ("start_station_key", STR, {"isHidden": True}),
            ("end_station_key", STR, {"isHidden": True}),
            ("rideable_type", STR, {}),
            ("member_casual", STR, {}),
            ("is_ebike", BOOL, {}),
            ("is_round_trip", BOOL, {}),
            ("duration_min", DBL, {"summarizeBy": "sum"}),
            ("distance_km", DBL, {"summarizeBy": "sum"}),
        ],
        "measures": [
            ("Bike Trips", "COUNTROWS ( fct_bike_trips )", "#,##0", None),
            ("Member Share %",
             "DIVIDE ( CALCULATE ( [Bike Trips], fct_bike_trips[member_casual] = \"member\" ), "
             "[Bike Trips] )", "0.0%", None),
            ("E-bike Share %",
             "DIVIDE ( CALCULATE ( [Bike Trips], fct_bike_trips[is_ebike] = TRUE () ), "
             "[Bike Trips] )", "0.0%", None),
            ("Avg Bike Duration (min)", "AVERAGE ( fct_bike_trips[duration_min] )", "0.0",
             None),
            ("Bike Trips per Hour", "DIVIDE ( [Bike Trips], [Hours] )", "#,##0", None),
            ("Bike Trips Dry Baseline", None, "#,##0",
             "Bike trips expected if every selected hour had been dry: for each hour of day "
             "and weekday/weekend, the dry-hour average times the number of hours selected."),
            ("Bike vs Dry Baseline %",
             "VAR ratio = DIVIDE ( [Bike Trips], [Bike Trips Dry Baseline] ) "
             "RETURN IF ( NOT ISBLANK ( ratio ), ratio - 1 )", "+0.0%;-0.0%;0.0%",
             "Bike demand compared with dry hours at the same time of day. "
             "Filter to wet hours to read the rain effect."),
            ("Bike Share of Trips %",
             "DIVIDE ( [Bike Trips], [Bike Trips] + [Taxi Trips] )", "0.0%",
             "Bike rides as a share of bike rides plus taxi trips."),
        ],
    },
    "mart_data_quality": {
        "desc": "Rows passed and quarantined per source, month and rule (from dbt).",
        "columns": [
            ("source", STR, {}),
            ("month", STR, {}),
            ("status", STR, {}),
            ("reject_reason", STR, {}),
            ("row_count", INT, {"summarizeBy": "sum", "formatString": "#,##0"}),
            ("pct_of_month", DBL, {"isHidden": True}),
        ],
        "measures": [
            ("Rows", "SUM ( mart_data_quality[row_count] )", "#,##0", None),
            ("Quarantined %",
             "DIVIDE ( CALCULATE ( [Rows], mart_data_quality[status] = \"quarantined\" ), "
             "CALCULATE ( [Rows], REMOVEFILTERS ( mart_data_quality[status], "
             "mart_data_quality[reject_reason] ) ) )", "0.00%", None),
        ],
    },
}


def baseline(trips_per_hour: str) -> str:
    # For each (hour of day, weekday/weekend) in the selection: hours selected x the average
    # trips per DRY hour at that time. Weather filters are removed for the baseline; date
    # filters stay, so the baseline always comes from the same period as the selection.
    body = """
SUMX (
    SUMMARIZE ( dim_hour, dim_hour[hour_of_day], dim_hour[is_weekend] ),
    VAR hours_selected = CALCULATE ( [Hours] )
    VAR dry_avg =
        CALCULATE (
            [{trips_per_hour}],
            REMOVEFILTERS (
                dim_hour[hour_at], dim_hour[precipitation_band],
                dim_hour[precipitation_mm], dim_hour[condition_group],
                dim_hour[temperature_c], dim_hour[temperature_band_c],
                dim_hour[feels_like_c], dim_hour[wind_speed_kmh]
            ),
            dim_hour[is_wet_hour] = FALSE ()
        )
    RETURN hours_selected * dry_avg
)"""
    body = body.replace("{trips_per_hour}", trips_per_hour)
    return "\n" + "\n".join("\t\t\t" + line for line in body.strip("\n").splitlines())


BASELINES = {"Taxi Trips Dry Baseline": baseline("Taxi Trips per Hour"),
             "Bike Trips Dry Baseline": baseline("Bike Trips per Hour")}

RELATIONSHIPS = [
    # (from many-side, to one-side, active)
    ("fct_taxi_trips.hour_at", "dim_hour.hour_at", True),
    ("fct_taxi_trips.pickup_zone_key", "dim_zone.zone_key", True),
    ("fct_taxi_trips.dropoff_zone_key", "dim_zone.zone_key", False),
    ("fct_bike_trips.hour_at", "dim_hour.hour_at", True),
    ("fct_bike_trips.start_station_key", "dim_station.station_key", True),
    ("fct_bike_trips.end_station_key", "dim_station.station_key", False),
    ("dim_hour.date_key", "dim_date.date_key", True),
]


def tmdl_table(name: str, spec: dict) -> str:
    lines = [f"/// {spec['desc']}", f"table {name}", ""]
    for m_name, expr, fmt, desc in spec.get("measures", []):
        if desc:
            lines.append(f"\t/// {desc}")
        expr = BASELINES.get(m_name, expr)
        if expr.startswith("\n"):
            lines.append(f"\tmeasure '{m_name}' = ```{expr}\n\t\t\t```")
        else:
            lines.append(f"\tmeasure '{m_name}' = {expr}")
        lines.append(f"\t\tformatString: {fmt}")
        lines.append("")
    for col, dtype, props in spec["columns"]:
        lines.append(f"\tcolumn {col}")
        lines.append(f"\t\tdataType: {dtype}")
        if props.get("isHidden"):
            lines.append("\t\tisHidden")
        if props.get("isKey"):
            lines.append("\t\tisKey")
        if "formatString" in props:
            lines.append(f"\t\tformatString: {props['formatString']}")
        elif dtype == INT:
            lines.append("\t\tformatString: 0")
        if "dataCategory" in props:
            lines.append(f"\t\tdataCategory: {props['dataCategory']}")
        lines.append(f"\t\tsummarizeBy: {props.get('summarizeBy', 'none')}")
        lines.append(f"\t\tsourceColumn: {col}")
        if "sortByColumn" in props:
            lines.append(f"\t\tsortByColumn: {props['sortByColumn']}")
        lines.append("")
    types = ", ".join(f'{{"{c}", {M_TYPE[d]}}}' for c, d, _ in spec["columns"])
    lines += [
        f"\tpartition {name} = m",
        "\t\tmode: import",
        "\t\tsource = ```",
        "\t\t\t\tlet",
        f'\t\t\t\t    Source = Parquet.Document(File.Contents(DataFolder & "{name}.parquet")),',
        f"\t\t\t\t    Typed = Table.TransformColumnTypes(Source, {{{types}}})",
        "\t\t\t\tin",
        "\t\t\t\t    Typed",
        "\t\t\t\t```",
        "",
    ]
    return "\n".join(lines)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    model = ROOT / f"{NAME}.SemanticModel"
    report = ROOT / f"{NAME}.Report"
    tables_dir = model / "definition" / "tables"
    saved_by_desktop = tables_dir.exists() and any(
        "lineageTag" in f.read_text(encoding="utf-8") for f in tables_dir.glob("*.tmdl"))
    if saved_by_desktop and "--force" not in sys.argv:
        sys.exit("The model was saved by Power BI Desktop; edit it there, or pass --force "
                 "to regenerate it and lose those edits.")
    if (model / "definition").exists():
        shutil.rmtree(model / "definition")

    write(ROOT / f"{NAME}.pbip", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True},
    }, indent=2) + "\n")
    write(model / "definition.pbism", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2",
        "settings": {},
    }, indent=2) + "\n")
    pbir = report / "definition.pbir"
    if not pbir.exists():  # Power BI Desktop owns the report once it has been saved
        write(pbir, json.dumps({
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/1.0.0/schema.json",
            "version": "4.0",
            "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}},
        }, indent=2) + "\n")

    d = model / "definition"
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1601\n")
    write(d / "model.tmdl", "\n".join([
        "model Model",
        "\tculture: en-US",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tdiscourageImplicitMeasures",
        "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
        *[f"ref table {t}" for t in TABLES],
        "",
    ]))
    write(d / "expressions.tmdl",
          f'/// Folder holding the Parquet files written by `mobility export-bi`.\n'
          f'expression DataFolder = "{DEFAULT_DATA_FOLDER}" '
          'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n')
    rels = []
    for frm, to, active in RELATIONSHIPS:
        rid = uuid.uuid5(uuid.NAMESPACE_URL, f"{frm}->{to}")
        rels += [f"relationship {rid}"]
        if not active:
            rels += ["\tisActive: false"]
        rels += [f"\tfromColumn: {frm}", f"\ttoColumn: {to}", ""]
    write(d / "relationships.tmdl", "\n".join(rels))
    for name, spec in TABLES.items():
        write(d / "tables" / f"{name}.tmdl", tmdl_table(name, spec))
    print(f"wrote {ROOT}")


if __name__ == "__main__":
    main()
