"""Generates the Power BI report pages (PBIR format) in powerbi/NYCMobility.Report/.

Four pages on top of the semantic model from build_powerbi_model.py:
Overview, Weather impact, Where, Data quality. Run:

    python scripts/build_powerbi_report.py

Like the model script, it stops if Power BI Desktop has already saved the report (so your
own edits are never lost) unless you pass --force.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "powerbi"
REPORT = ROOT / "NYCMobility.Report"
DEF = REPORT / "definition"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
BASE_THEME = "CY24SU06"
MARKER = "generated-by-build_powerbi_report"

# Measure -> table that holds it (fields need the table name)
MEASURES = {
    "Hours": "dim_hour", "Wet Hours %": "dim_hour", "Total Rain (mm)": "dim_hour",
    "Avg Temperature (C)": "dim_hour",
    "Taxi Trips": "fct_taxi_trips", "Taxi Revenue": "fct_taxi_trips",
    "Avg Taxi Fare": "fct_taxi_trips", "Avg Tip %": "fct_taxi_trips",
    "Taxi Trips per Hour": "fct_taxi_trips", "Taxi vs Dry Baseline %": "fct_taxi_trips",
    "Bike Trips": "fct_bike_trips", "Member Share %": "fct_bike_trips",
    "Bike Trips per Hour": "fct_bike_trips", "Bike vs Dry Baseline %": "fct_bike_trips",
    "Bike Share of Trips %": "fct_bike_trips",
    "Rows": "mart_data_quality", "Quarantined %": "mart_data_quality",
}


def uid(*parts: str) -> str:
    """Stable 20-char id, so re-running the script gives identical files."""
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]


def lit(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def text(s: str) -> dict:
    return lit("'" + s.replace("'", "''") + "'")


def field(ref: str) -> tuple[dict, str, str]:
    """'Taxi Trips' -> measure; 'dim_date.day_name' -> column."""
    if ref in MEASURES:
        table, name, kind = MEASURES[ref], ref, "Measure"
    else:
        table, name = ref.split(".", 1)
        kind = "Column"
    f = {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}
    return f, f"{table}.{name}", name


def projections(refs: list[str]) -> dict:
    out = []
    for ref in refs:
        f, qref, native = field(ref)
        p = {"field": f, "queryRef": qref, "nativeQueryRef": native}
        if "Column" in f:
            p["active"] = True
        out.append(p)
    return {"projections": out}


def condition(table: str, column: str, values: list[str], negate: bool = False) -> dict:
    cond = {"In": {
        "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "f"}},
                                    "Property": column}}],
        "Values": [[{"Literal": {"Value": v}}] for v in values],
    }}
    if negate:
        cond = {"Not": {"Expression": cond}}
    return {"Condition": cond}


def visual_filter(name: str, table: str, column: str, values: list[str],
                  negate: bool = False) -> dict:
    return {
        "name": uid(name, table, column),
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}},
                             "Property": column}},
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "f", "Entity": table, "Type": 0}],
            "Where": [condition(table, column, values, negate)],
        },
        "howCreated": "User",
    }


def visual(page: str, key: str, vtype: str, x: int, y: int, w: int, h: int,
           roles: dict[str, list[str]], title: str | None = None,
           sort_by: str | None = None, filters: list[dict] | None = None,
           objects: dict | None = None) -> dict:
    name = uid(page, key)
    v: dict = {"visualType": vtype}
    if roles:
        v["query"] = {"queryState": {role: projections(refs) for role, refs in roles.items()}}
        if sort_by:
            f, _, _ = field(sort_by)
            v["query"]["sortDefinition"] = {
                "sort": [{"field": f, "direction": "Descending"}], "isDefaultSort": True}
    if objects:
        v["objects"] = objects
    if title:
        v["visualContainerObjects"] = {
            "title": [{"properties": {"show": lit("true"), "text": text(title)}}]}
    v["drillFilterOtherVisuals"] = True
    body = {
        "$schema": f"{SCHEMA}/visualContainer/1.1.0/schema.json",
        "name": name,
        "position": {"x": x, "y": y, "z": 0, "height": h, "width": w, "tabOrder": 0},
        "visual": v,
    }
    if filters:
        body["filterConfig"] = {"filters": filters}
    return body


def header(page: str, words: str, sub: str) -> dict:
    return visual(page, "header", "textbox", 20, 8, 1240, 64, {}, objects={
        "general": [{"properties": {"paragraphs": [
            {"textRuns": [{"value": words,
                           "textStyle": {"fontWeight": "bold", "fontSize": "20pt"}}]},
            {"textRuns": [{"value": sub, "textStyle": {"fontSize": "11pt"}}]},
        ]}}]})


WET = ["true"]
DRY = ["false"]


def card(page, key, x, y, measure, title=None, filters=None, w=290, h=110):
    return visual(page, key, "card", x, y, w, h, {"Values": [measure]},
                  title=title, filters=filters)


def pages() -> dict[str, tuple[str, list[dict]]]:
    p1, p2, p3, p4 = "overview", "weather", "where", "quality"
    overview = [
        header(p1, "NYC mobility & weather: overview",
               "Yellow taxi trips and Citi Bike rides that passed the quality rules."),
        card(p1, "c1", 20, 84, "Taxi Trips"),
        card(p1, "c2", 337, 84, "Bike Trips"),
        card(p1, "c3", 654, 84, "Taxi Revenue"),
        card(p1, "c4", 971, 84, "Bike Share of Trips %", w=289),
        visual(p1, "trend", "lineChart", 20, 210, 1240, 270,
               {"Category": ["dim_date.date_day"], "Y": ["Taxi Trips", "Bike Trips"]},
               title="Trips per day"),
        visual(p1, "weekday", "clusteredColumnChart", 20, 495, 760, 215,
               {"Category": ["dim_date.day_name"], "Y": ["Taxi Trips", "Bike Trips"]},
               title="Trips by day of week"),
        visual(p1, "s_month", "slicer", 800, 495, 220, 215,
               {"Values": ["dim_date.month_name"]}, title="Month"),
        visual(p1, "s_weekend", "slicer", 1040, 495, 220, 215,
               {"Values": ["dim_date.is_weekend"]}, title="Weekend"),
    ]
    weather = [
        header(p2, "Does the weather change how New Yorkers travel?",
               "Each rainy hour is compared with dry hours at the same time of day "
               "(weekday or weekend), so busy times don't distort the result."),
        card(p2, "c_bike", 20, 84, "Bike vs Dry Baseline %", "Bikes in rain vs a dry hour",
             [visual_filter("c_bike", "dim_hour", "is_wet_hour", WET)]),
        card(p2, "c_taxi", 337, 84, "Taxi vs Dry Baseline %", "Taxis in rain vs a dry hour",
             [visual_filter("c_taxi", "dim_hour", "is_wet_hour", WET)]),
        card(p2, "c_wet", 654, 84, "Wet Hours %", "Hours with rain"),
        card(p2, "c_rain", 971, 84, "Total Rain (mm)", "Total rain (mm)", w=289),
        visual(p2, "bands", "clusteredBarChart", 20, 210, 610, 250,
               {"Category": ["dim_hour.precipitation_band"],
                "Y": ["Bike vs Dry Baseline %", "Taxi vs Dry Baseline %"]},
               title="Demand vs a dry hour, by rain intensity",
               filters=[visual_filter("bands", "dim_hour", "precipitation_band",
                                      ["'0 dry'"], negate=True)]),
        visual(p2, "temp", "lineChart", 650, 210, 610, 250,
               {"Category": ["dim_hour.temperature_band_c"],
                "Y": ["Bike Trips per Hour", "Taxi Trips per Hour"]},
               title="Trips per hour by temperature (dry hours, °C)",
               filters=[visual_filter("temp", "dim_hour", "is_wet_hour", DRY)]),
        visual(p2, "hourly", "lineChart", 20, 475, 1240, 235,
               {"Category": ["dim_hour.hour_of_day"], "Y": ["Bike Trips per Hour"],
                "Series": ["dim_hour.is_wet_hour"]},
               title="Bike trips per hour of day: rain (True) vs dry (False)"),
    ]
    where = [
        header(p3, "Where people travel",
               "Taxi pickups by zone and bike rides by start station. "
               "Use the slicer to compare rainy and dry hours."),
        visual(p3, "zones", "clusteredBarChart", 20, 84, 610, 400,
               {"Category": ["dim_zone.zone_name"], "Y": ["Taxi Trips"]},
               title="Taxi pickups by zone", sort_by="Taxi Trips"),
        visual(p3, "stations", "clusteredBarChart", 650, 84, 610, 400,
               {"Category": ["dim_station.station_name"], "Y": ["Bike Trips"]},
               title="Bike rides by start station", sort_by="Bike Trips"),
        visual(p3, "boroughs", "tableEx", 20, 500, 900, 210,
               {"Values": ["dim_zone.borough", "Taxi Trips", "Avg Taxi Fare", "Avg Tip %"]},
               title="Taxi trips by borough", sort_by="Taxi Trips"),
        visual(p3, "s_wet", "slicer", 940, 500, 320, 210,
               {"Values": ["dim_hour.is_wet_hour"]}, title="Rainy hour?"),
    ]
    quality = [
        header(p4, "Data quality",
               "Rows that broke a rule were kept in quarantine with a reason "
               "instead of being deleted."),
        card(p4, "c_q", 20, 84, "Quarantined %", "Rows quarantined"),
        card(p4, "c_rows", 337, 84, "Rows", "Rows checked"),
        visual(p4, "status", "barChart", 20, 210, 610, 500,
               {"Category": ["mart_data_quality.source"], "Y": ["Rows"],
                "Series": ["mart_data_quality.status"]},
               title="Rows passed and quarantined, by source"),
        visual(p4, "reasons", "tableEx", 650, 210, 610, 500,
               {"Values": ["mart_data_quality.source", "mart_data_quality.month",
                           "mart_data_quality.reject_reason", "Rows"]},
               title="Quarantined rows by rule", sort_by="Rows",
               filters=[visual_filter("reasons", "mart_data_quality", "status",
                                      ["'quarantined'"])]),
    ]
    return {"Overview": (p1, overview), "Weather impact": (p2, weather),
            "Where": (p3, where), "Data quality": (p4, quality)}


def dump(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                    newline="\n")


def main() -> None:
    report_json = DEF / "report.json"
    if report_json.exists() and MARKER not in report_json.read_text(encoding="utf-8") \
            and "--force" not in sys.argv:
        sys.exit("The report was saved by Power BI Desktop; edit it there, or pass --force "
                 "to regenerate it and lose those edits.")
    if DEF.exists():
        shutil.rmtree(DEF)
    theme_src = Path(__file__).with_name("powerbi_base_theme.json")
    theme_dst = REPORT / "StaticResources" / "SharedResources" / "BaseThemes" / f"{BASE_THEME}.json"
    theme_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(theme_src, theme_dst)

    dump(REPORT / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/1.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": "../NYCMobility.SemanticModel"}},
    })
    dump(DEF / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json",
                                "version": "2.0.0"})
    dump(report_json, {
        "$schema": f"{SCHEMA}/report/1.1.0/schema.json",
        "themeCollection": {"baseTheme": {"name": BASE_THEME, "reportVersionAtImport": "5.56",
                                          "type": "SharedResources"}},
        "layoutOptimization": "None",
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [
            {"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json",
             "type": "BaseTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True,
                     "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True, "useEnhancedTooltips": True,
                     "useDefaultAggregateDisplayName": True},
        "annotations": [{"name": MARKER, "value": "true"}],
    })
    order = []
    for display, (key, visuals) in pages().items():
        name = uid("page", key)
        order.append(name)
        dump(DEF / "pages" / name / "page.json", {
            "$schema": f"{SCHEMA}/page/1.1.0/schema.json",
            "name": name, "displayName": display, "displayOption": "FitToPage",
            "height": 720, "width": 1280,
        })
        for z, vis in enumerate(visuals):
            vis["position"]["z"] = z * 1000
            vis["position"]["tabOrder"] = z * 1000
            dump(DEF / "pages" / name / "visuals" / vis["name"] / "visual.json", vis)
    dump(DEF / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                        "pageOrder": order, "activePageName": order[0]})
    print(f"wrote {REPORT}")


if __name__ == "__main__":
    main()
