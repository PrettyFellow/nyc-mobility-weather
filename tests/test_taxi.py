from datetime import datetime

from mobility.transforms.taxi import TAXI_SCHEMA, clean_taxi, conform_taxi


def _raw(spark, rows):
    cols = ["VendorID", "tpep_pickup_datetime", "tpep_dropoff_datetime", "trip_distance",
            "PULocationID", "DOLocationID", "payment_type", "fare_amount", "tip_amount",
            "total_amount", "Airport_fee"]
    return spark.createDataFrame(rows, cols)


def test_conform_adds_missing_columns_and_renames(spark):
    raw = _raw(spark, [(1, datetime(2025, 6, 1, 8), datetime(2025, 6, 1, 8, 20), 2.0,
                        161, 237, 1, 10.0, 2.0, 15.0, 0.0)])
    out = conform_taxi(raw, "2025-06")
    assert out.columns == [*TAXI_SCHEMA, "month"]
    row = out.first()
    assert row.pu_location_id == 161
    assert row.cbd_congestion_fee is None  # not in this file -> null, not an error


def test_clean_quarantines_bad_rows_with_reason(spark, quality):
    t = datetime
    raw = _raw(spark, [
        (1, t(2025, 6, 1, 8), t(2025, 6, 1, 8, 20), 2.0, 161, 237, 1, 10.0, 2.0, 15.0, 0.0),
        (1, t(2025, 6, 1, 9), t(2025, 6, 1, 8, 50), 2.0, 161, 237, 2, 10.0, 0.0, 12.0, 0.0),
        (2, t(2008, 12, 31, 23), t(2009, 1, 1, 0), 2.0, 161, 237, 2, 10.0, 0.0, 12.0, 0.0),
        (2, t(2025, 6, 2, 9), t(2025, 6, 2, 9, 30), 2.0, 161, 237, 2, -10.0, 0.0, -12.0, 0.0),
        # exact duplicate of the first row
        (1, t(2025, 6, 1, 8), t(2025, 6, 1, 8, 20), 2.0, 161, 237, 1, 10.0, 2.0, 15.0, 0.0),
    ])
    good, bad = clean_taxi(conform_taxi(raw, "2025-06"), quality)
    assert good.count() == 1
    reasons = {r.reject_reason for r in bad.collect()}
    assert reasons == {"non_positive_duration", "pickup_outside_file_month", "negative_amount"}
    row = good.first()
    assert row.duration_min == 20.0
    assert row.tip_pct == 20.0
    assert row.avg_speed_mph == 6.0
