from datetime import datetime

from mobility.transforms.bike import BIKE_CSV_SCHEMA, clean_bike, conform_bike


def test_clean_bike(spark, quality):
    t = datetime
    base = ["electric_bike", None, None, "A", "1", "B", "2", 40.70, -74.00, 40.71, -74.00,
            "member"]

    def row(rid, start, end):
        r = [rid, *base]
        r[2], r[3] = start, end
        return r

    raw = spark.createDataFrame([
        row("a", t(2025, 6, 1, 8), t(2025, 6, 1, 8, 12)),
        row("a", t(2025, 6, 1, 8), t(2025, 6, 1, 8, 12)),      # duplicate ride_id
        row("b", t(2025, 6, 1, 8), t(2025, 6, 1, 8, 0, 30)),   # 30 seconds: too short
        row("c", t(2025, 5, 31, 23), t(2025, 6, 1, 0, 10)),    # belongs to May's file
    ], BIKE_CSV_SCHEMA)
    good, bad = clean_bike(conform_bike(raw, "2025-06"), quality)
    assert [r.ride_id for r in good.collect()] == ["a"]
    assert {r.reject_reason for r in bad.collect()} == {"too_short", "start_outside_file_month"}
    g = good.first()
    assert g.is_member and g.is_ebike and not g.is_round_trip
    assert 1.0 < g.distance_km < 1.2  # 0.01 degrees of latitude is about 1.1 km
