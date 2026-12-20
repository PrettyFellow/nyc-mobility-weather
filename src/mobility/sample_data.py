"""Synthetic sample data in the exact formats of the real sources.

Lets you (and CI) run the whole pipeline in a couple of minutes with no downloads.
The numbers are SIMULATED: never present findings from this data as real.
It deliberately includes dirty rows (duplicates, negative fares, stray dates, ...)
so the quarantine logic has something to catch.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from mobility.ingest.common import month_bounds

SAMPLE_MARKER = "_SAMPLE_DATA"

# A handful of real TLC zones (id, borough, zone, service_zone) with a demand weight.
ZONES = [
    (1, "EWR", "Newark Airport", "EWR", 0.2),
    (48, "Manhattan", "Clinton East", "Yellow Zone", 2.0),
    (68, "Manhattan", "East Chelsea", "Yellow Zone", 2.0),
    (79, "Manhattan", "East Village", "Yellow Zone", 2.2),
    (90, "Manhattan", "Flatiron", "Yellow Zone", 1.8),
    (107, "Manhattan", "Gramercy", "Yellow Zone", 1.8),
    (113, "Manhattan", "Greenwich Village North", "Yellow Zone", 1.5),
    (132, "Queens", "JFK Airport", "Airports", 2.5),
    (138, "Queens", "LaGuardia Airport", "Airports", 1.8),
    (142, "Manhattan", "Lincoln Square East", "Yellow Zone", 2.0),
    (161, "Manhattan", "Midtown Center", "Yellow Zone", 3.2),
    (162, "Manhattan", "Midtown East", "Yellow Zone", 2.6),
    (164, "Manhattan", "Midtown South", "Yellow Zone", 2.2),
    (170, "Manhattan", "Murray Hill", "Yellow Zone", 2.1),
    (186, "Manhattan", "Penn Station/Madison Sq West", "Yellow Zone", 2.4),
    (230, "Manhattan", "Times Sq/Theatre District", "Yellow Zone", 2.6),
    (234, "Manhattan", "Union Sq", "Yellow Zone", 2.0),
    (236, "Manhattan", "Upper East Side North", "Yellow Zone", 2.7),
    (237, "Manhattan", "Upper East Side South", "Yellow Zone", 3.0),
    (249, "Manhattan", "West Village", "Yellow Zone", 1.7),
    (263, "Manhattan", "Yorkville West", "Yellow Zone", 1.4),
    (7, "Queens", "Astoria", "Boro Zone", 0.6),
    (61, "Brooklyn", "Crown Heights North", "Boro Zone", 0.4),
    (181, "Brooklyn", "Park Slope", "Boro Zone", 0.5),
    (264, "Unknown", "N/A", "N/A", 0.1),
]

STATIONS = [
    ("5545.01", "E 7 St & Ave C", 40.7241, -73.9790),
    ("5445.02", "Suffolk St & Stanton St", 40.7207, -73.9852),
    ("6644.08", "9 Ave & W 39 St", 40.7564, -73.9941),
    ("5288.12", "Murray St & Greenwich St", 40.7149, -74.0112),
    ("6140.05", "W 21 St & 6 Ave", 40.7417, -73.9942),
    ("6432.09", "W 31 St & 7 Ave", 40.7491, -73.9916),
    ("5905.14", "University Pl & E 14 St", 40.7348, -73.9921),
    ("7141.07", "1 Ave & E 68 St", 40.7650, -73.9581),
    ("6822.09", "Central Park S & 6 Ave", 40.7660, -73.9760),
    ("4846.01", "Grand Army Plaza & Plaza St West", 40.6730, -73.9705),
    ("5779.09", "West St & Chambers St", 40.7175, -74.0132),
    ("6230.04", "8 Ave & W 31 St", 40.7505, -73.9947),
]

# Relative demand by hour of day (0..23).
TAXI_HOURLY = np.array([.45, .3, .2, .14, .12, .16, .35, .6, .8, .85, .85, .9,
                        .95, .95, 1.0, 1.05, 1.1, 1.2, 1.25, 1.15, 1.05, 1.0, .9, .7])
BIKE_HOURLY = np.array([.15, .08, .05, .03, .04, .12, .35, .8, 1.2, .8, .6, .65,
                        .75, .8, .85, .95, 1.15, 1.5, 1.4, 1.0, .7, .5, .35, .25])


def _weather(month: str, rng: np.random.Generator) -> pd.DataFrame:
    start, end = month_bounds(month)
    hours = pd.date_range(start, pd.Timestamp(end) + pd.Timedelta(hours=23), freq="h")
    doy = hours.day_of_year.to_numpy()
    hod = hours.hour.to_numpy()
    seasonal = 13 - 12 * np.cos((doy - 20) / 365 * 2 * np.pi)
    temp = seasonal + 4 * np.sin((hod - 9) / 24 * 2 * np.pi) + rng.normal(0, 1.5, len(hours))
    # Rain arrives in storms lasting a few hours.
    raining = np.zeros(len(hours), dtype=bool)
    i = 0
    while i < len(hours):
        if rng.random() < 0.025:
            length = rng.integers(2, 9)
            raining[i:i + length] = True
            i += length
        i += 1
    precip = np.where(raining, rng.gamma(1.4, 1.6, len(hours)), 0.0).round(1)
    code = np.select([precip >= 7.5, precip >= 2.5, precip > 0], [65, 63, 61],
                     default=rng.choice([0, 1, 2, 3], len(hours)))
    return pd.DataFrame({
        "time": hours.strftime("%Y-%m-%dT%H:%M"),
        "temperature_2m": temp.round(1),
        "apparent_temperature": (temp + rng.normal(1, 1, len(hours))).round(1),
        "relative_humidity_2m": np.clip(np.where(raining, 90, 60) + rng.normal(0, 8, len(hours)),
                                        20, 100).round(0),
        "precipitation": precip, "rain": precip,
        "snowfall": np.where(temp < 0, precip * 0.7, 0).round(2),
        "cloud_cover": np.where(raining, 100, rng.integers(0, 90, len(hours))),
        "wind_speed_10m": np.abs(rng.normal(12, 5, len(hours))).round(1),
        "weather_code": code,
    })


def _demand(weather: pd.DataFrame, hourly: np.ndarray, base: float,
            rain_effect: float, temp_opt: float, temp_width: float) -> np.ndarray:
    ts = pd.to_datetime(weather["time"])
    weekend = ts.dt.day_of_week.to_numpy() >= 5
    shape = hourly[ts.dt.hour.to_numpy()] * np.where(weekend, 0.85, 1.0)
    wet = weather["precipitation"].to_numpy() >= 0.1
    temp_factor = np.exp(-((weather["temperature_2m"].to_numpy() - temp_opt) / temp_width) ** 2)
    return base * shape * np.where(wet, 1 + rain_effect, 1.0) * (0.6 + 0.4 * temp_factor)


def _hourly_starts(rng, weather, lam) -> np.ndarray:
    counts = rng.poisson(lam)
    starts = np.repeat(pd.to_datetime(weather["time"]).to_numpy(), counts)
    return starts + rng.integers(0, 3600, len(starts)).astype("timedelta64[s]")


def write_sample(landing: Path, months: list[str], scale: float = 1.0, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    landing.mkdir(parents=True, exist_ok=True)
    (landing / SAMPLE_MARKER).write_text(
        "This landing zone holds SYNTHETIC data from `mobility sample`.\n")

    zones = pd.DataFrame(ZONES, columns=["LocationID", "Borough", "Zone", "service_zone", "w"])
    (landing / "zones").mkdir(exist_ok=True)
    zones.drop(columns="w").to_csv(landing / "zones" / "taxi_zone_lookup.csv", index=False)
    zone_p = (zones["w"] / zones["w"].sum()).to_numpy()

    for month in months:
        wx = _weather(month, rng)
        (landing / "weather").mkdir(exist_ok=True)
        payload = {
            "latitude": 40.78, "longitude": -73.97, "timezone": "America/New_York",
            "hourly_units": {"time": "iso8601", "temperature_2m": "°C", "precipitation": "mm"},
            "hourly": {c: wx[c].tolist() for c in wx.columns},
        }
        (landing / "weather" / f"weather_{month}.json").write_text(json.dumps(payload))

        # --- taxi: rain pushes people into cabs (+12%), mild temperature effect
        lam = _demand(wx, TAXI_HOURLY, 90 * scale, 0.12, 22, 25)
        pick = _hourly_starts(rng, wx, lam)
        n = len(pick)
        dist = np.round(rng.lognormal(0.6, 0.7, n), 2)
        dur = np.maximum(dist * rng.uniform(3, 7, n) + rng.normal(4, 2, n), 1.5)
        fare = np.round(3 + dist * 2.8 + dur * 0.7, 2)
        pay = rng.choice([1, 2, 3, 4], n, p=[.78, .18, .02, .02])
        tip = np.where(pay == 1, np.round(fare * rng.choice([.15, .2, .25, .3, 0], n), 2), 0)
        taxi = pd.DataFrame({
            "VendorID": rng.choice([1, 2], n).astype("int32"),
            "tpep_pickup_datetime": pick,
            "tpep_dropoff_datetime": pick + (dur * 60).astype("timedelta64[s]"),
            "passenger_count": rng.choice([1, 1, 1, 2, 3], n).astype("float64"),
            "trip_distance": dist,
            "RatecodeID": np.ones(n),
            "store_and_fwd_flag": "N",
            "PULocationID": rng.choice(zones["LocationID"], n, p=zone_p).astype("int32"),
            "DOLocationID": rng.choice(zones["LocationID"], n, p=zone_p).astype("int32"),
            "payment_type": pay.astype("int64"),
            "fare_amount": fare, "extra": 1.0, "mta_tax": 0.5, "tip_amount": tip,
            "tolls_amount": 0.0, "improvement_surcharge": 1.0,
            "total_amount": np.round(fare + tip + 2.5 + 2.5, 2),
            "congestion_surcharge": 2.5, "Airport_fee": 0.0,
        })
        # dirty rows, like the real files have
        dirty = taxi.sample(frac=0.01, random_state=seed).copy()
        dirty.loc[dirty.index[::4], "fare_amount"] *= -1
        dirty.loc[dirty.index[::4], "total_amount"] *= -1
        dirty.loc[dirty.index[1::4], "tpep_dropoff_datetime"] = (
            dirty.loc[dirty.index[1::4], "tpep_pickup_datetime"] - pd.Timedelta(minutes=5))
        dirty.loc[dirty.index[2::4], "tpep_pickup_datetime"] = pd.Timestamp("2008-12-31 23:10")
        dupes = taxi.sample(frac=0.005, random_state=seed + 1)
        taxi = pd.concat([taxi.drop(dirty.index), dirty, dupes], ignore_index=True)
        (landing / "taxi").mkdir(exist_ok=True)
        taxi.to_parquet(landing / "taxi" / f"yellow_tripdata_{month}.parquet", index=False)

        # --- bike: rain cuts rides hard (-45%), strong temperature preference
        lam = _demand(wx, BIKE_HOURLY, 70 * scale, -0.45, 21, 10)
        start = _hourly_starts(rng, wx, lam)
        n = len(start)
        s_idx = rng.integers(0, len(STATIONS), n)
        e_idx = np.where(rng.random(n) < 0.05, s_idx, rng.integers(0, len(STATIONS), n))
        st = np.array(STATIONS, dtype=object)
        member = rng.random(n) < 0.78
        ride_min = np.where(member, rng.lognormal(2.3, 0.5, n), rng.lognormal(2.8, 0.6, n))
        ride_min[rng.random(n) < 0.004] = 0.3  # too-short rows for quarantine
        bike = pd.DataFrame({
            "ride_id": [f"{x:016X}" for x in rng.integers(0, 2**62, n)],
            "rideable_type": rng.choice(["electric_bike", "classic_bike"], n, p=[.65, .35]),
            "started_at": pd.to_datetime(start).strftime("%Y-%m-%d %H:%M:%S.%f").str[:-3],
            "ended_at": pd.to_datetime(start + (ride_min * 60).astype("timedelta64[s]"))
            .strftime("%Y-%m-%d %H:%M:%S.%f").str[:-3],
            "start_station_name": st[s_idx, 1], "start_station_id": st[s_idx, 0],
            "end_station_name": st[e_idx, 1], "end_station_id": st[e_idx, 0],
            "start_lat": st[s_idx, 2].astype(float) + rng.normal(0, 1e-4, n),
            "start_lng": st[s_idx, 3].astype(float) + rng.normal(0, 1e-4, n),
            "end_lat": st[e_idx, 2].astype(float), "end_lng": st[e_idx, 3].astype(float),
            "member_casual": np.where(member, "member", "casual"),
        })
        bike = pd.concat([bike, bike.sample(frac=0.003, random_state=seed)], ignore_index=True)
        out = landing / "bike" / month
        out.mkdir(parents=True, exist_ok=True)
        half = len(bike) // 2  # real archives are split into several CSVs
        yyyymm = month.replace("-", "")
        bike.iloc[:half].to_csv(out / f"{yyyymm}-citibike-tripdata_1.csv", index=False)
        bike.iloc[half:].to_csv(out / f"{yyyymm}-citibike-tripdata_2.csv", index=False)


def is_sample(landing: Path) -> bool:
    return (landing / SAMPLE_MARKER).exists()

