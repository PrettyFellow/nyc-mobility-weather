"""Streamlit dashboard on top of the gold layer.

Run:  streamlit run analysis/dashboard/app.py   (or `docker compose up dashboard`)
Then open http://localhost:8501
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data" / "warehouse.duckdb"
IS_SAMPLE = (ROOT / "data" / "landing" / "_SAMPLE_DATA").exists()

# One fixed color per mode in every chart (validated categorical slots 1 and 2).
COLORS = {"taxi": "#257de0", "bike": "#f47230"}
GRID = "#e6e6e6"

st.set_page_config(page_title="NYC Mobility & Weather", layout="wide")


@st.cache_data(ttl=300)
def q(sql: str, params: tuple = ()) -> pd.DataFrame:
    # Open and close per query so the pipeline can still write to the warehouse.
    with duckdb.connect(str(DB), read_only=True) as con:
        return con.execute(sql, list(params)).df()


def style(fig, y_title: str):
    fig.update_layout(
        margin=dict(l=8, r=8, t=40, b=8), legend_title_text="", hovermode="x unified",
        plot_bgcolor="white", legend=dict(orientation="h", y=1.08, x=0),
    )
    fig.update_xaxes(showgrid=False, title="")
    fig.update_yaxes(gridcolor=GRID, title=y_title, zeroline=False)
    return fig


if not DB.exists():
    st.error("No warehouse yet. Run the pipeline first: `mobility sample` then "
             "`mobility all --months 2025-06` (or `mobility ingest` + `mobility all`).")
    st.stop()

st.title("NYC Mobility & Weather")
st.caption("Yellow taxi vs Citi Bike demand, hour by hour, against Central Park weather.")
if IS_SAMPLE:
    st.warning("Showing SYNTHETIC sample data. Numbers are simulated, not real NYC figures.")

bounds = q("select min(cast(hour_at as date)) lo, max(cast(hour_at as date)) hi "
           "from marts.fct_hourly_mobility")
lo, hi = bounds.loc[0, "lo"], bounds.loc[0, "hi"]
lo = lo.date() if hasattr(lo, "date") else lo
hi = hi.date() if hasattr(hi, "date") else hi

f1, f2 = st.columns([2, 1])
picked = f1.date_input("Date range", value=(lo, hi), min_value=lo, max_value=hi)
start, end = (picked if isinstance(picked, tuple) and len(picked) == 2 else (lo, hi))
day_type = f2.radio("Days", ["All", "Weekdays", "Weekends"], horizontal=True)

where = "cast(hour_at as date) between ? and ?"
if day_type == "Weekdays":
    where += " and not is_weekend"
elif day_type == "Weekends":
    where += " and is_weekend"
params: tuple[date, date] = (start, end)

hourly = q(f"select * from marts.fct_hourly_mobility where {where}", params)
if hourly.empty:
    st.info("No hours match these filters.")
    st.stop()

# ---- KPI tiles
# Rain effect = wet hours vs the average DRY hour of the same slot (hour of day x
# weekday/weekend). Raw wet-vs-dry averages mislead: rain falls more often in busy hours.
dry = hourly[~hourly.is_wet_hour]
base = dry.groupby(["is_weekend", "hour_of_day"])[["taxi_trips", "bike_trips"]].mean()
wet = hourly[hourly.is_wet_hour].merge(base.add_suffix("_base"), how="left",
                                       left_on=["is_weekend", "hour_of_day"], right_index=True)


def rain_effect(mode: str) -> float | None:
    rows = wet[wet[f"{mode}_trips_base"] > 0]
    if rows.empty:
        return None
    return ((rows[f"{mode}_trips"] / rows[f"{mode}_trips_base"]).mean() - 1) * 100


bike_rain, taxi_rain = rain_effect("bike"), rain_effect("taxi")
k = st.columns(4)
k[0].metric("Taxi trips", f"{hourly.taxi_trips.sum():,.0f}")
k[1].metric("Bike trips", f"{hourly.bike_trips.sum():,.0f}")
tip = "Wet hours (>= 0.1 mm rain) vs a typical dry hour at the same hour of day and day type."
k[2].metric("Bike trips in a wet hour", "n/a" if bike_rain is None else f"{bike_rain:+.0f}%",
            help=tip)
k[3].metric("Taxi trips in a wet hour", "n/a" if taxi_rain is None else f"{taxi_rain:+.0f}%",
            help=tip)

# ---- daily trend
daily = (hourly.assign(day=pd.to_datetime(hourly.hour_at).dt.date)
         .groupby("day", as_index=False)
         .agg(taxi=("taxi_trips", "sum"), bike=("bike_trips", "sum"),
              rain_mm=("precipitation_mm", "sum")))
left, right = st.columns(2)
long = daily.melt(id_vars=["day", "rain_mm"], value_vars=["taxi", "bike"],
                  var_name="mode", value_name="trips")
fig = px.line(long, x="day", y="trips", color="mode", color_discrete_map=COLORS,
              hover_data={"rain_mm": ":.1f"}, title="Trips per day")
fig.update_traces(line_width=2)
left.plotly_chart(style(fig, "trips"), width="stretch")

fig = px.bar(daily, x="day", y="rain_mm", title="Rain per day (mm)",
             color_discrete_sequence=["#84b9f3"])
right.plotly_chart(style(fig, "mm"), width="stretch")

# ---- weather impact + hourly profile
left, right = st.columns(2)
impact = q("select * from marts.mart_weather_impact order by precipitation_band")
il = impact.melt(id_vars=["precipitation_band", "hours_observed"],
                 value_vars=["taxi_demand_index", "bike_demand_index"],
                 var_name="mode", value_name="index")
il["mode"] = il["mode"].str.replace("_demand_index", "")
il["precipitation_band"] = il["precipitation_band"].str[2:]
fig = px.bar(il, x="precipitation_band", y="index", color="mode", barmode="group",
             color_discrete_map=COLORS, hover_data=["hours_observed"],
             title="Demand vs a typical dry hour (1.0 = normal), all dates")
fig.add_hline(y=1, line_dash="dot", line_color="#999")
fig.update_traces(marker_line_width=0)
left.plotly_chart(style(fig, "demand index"), width="stretch")

prof = (hourly.groupby("hour_of_day", as_index=False)
        .agg(taxi=("taxi_trips", "mean"), bike=("bike_trips", "mean"))
        .melt(id_vars="hour_of_day", var_name="mode", value_name="avg_trips"))
fig = px.line(prof, x="hour_of_day", y="avg_trips", color="mode", color_discrete_map=COLORS,
              title="Average trips by hour of day")
fig.update_traces(line_width=2)
right.plotly_chart(style(fig, "trips per hour"), width="stretch")

# ---- zones + data quality
left, right = st.columns(2)
zones = q(f"""
    select zone_name, borough, sum(trips) as trips, round(sum(revenue)) as revenue,
           round(avg(avg_tip_pct), 1) as avg_tip_pct
    from marts.mart_zone_daily
    where date_key between {start:%Y%m%d} and {end:%Y%m%d}
    group by 1, 2 order by trips desc limit 10
""")
left.subheader("Top 10 taxi pickup zones")
left.dataframe(zones, hide_index=True, width="stretch")

right.subheader("Data quality")
right.dataframe(q("select source, month, status, reject_reason, row_count, pct_of_month "
                  "from marts.mart_data_quality order by source, month, row_count desc"),
                hide_index=True, width="stretch")

with st.expander("Hourly data (table view)"):
    st.dataframe(hourly, hide_index=True, width="stretch")
