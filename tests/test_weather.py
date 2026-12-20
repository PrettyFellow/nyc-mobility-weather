import json

from mobility.transforms.weather import clean_weather, flatten_weather


def test_flatten_and_clean(spark, tmp_path):
    payload = {
        "latitude": 40.78, "longitude": -73.97, "timezone": "America/New_York",
        "hourly": {
            "time": ["2025-06-01T00:00", "2025-06-01T01:00", "2025-06-01T01:00"],
            "temperature_2m": [20.5, 19.0, 19.0],
            "precipitation": [0.0, 1.2, 1.2],
            "weather_code": [0, 61, 61],
        },
    }
    f = tmp_path / "w.json"
    f.write_text(json.dumps(payload))
    raw = spark.read.option("multiLine", True).json(str(f))
    out = clean_weather(flatten_weather(raw, "2025-06")).orderBy("observed_at").collect()
    assert len(out) == 2  # the repeated hour is dropped
    assert out[1].is_wet_hour is True and out[0].is_wet_hour is False
    assert out[1].weather_code == 61
    assert out[0].rain_mm is None  # field missing from the payload -> null column
