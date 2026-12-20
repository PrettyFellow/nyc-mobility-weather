import pytest

from mobility.ingest.common import month_bounds
from mobility.transforms.common import to_snake


@pytest.mark.parametrize("raw, expected", [
    ("VendorID", "vendor_id"),
    ("PULocationID", "pu_location_id"),
    ("Airport_fee", "airport_fee"),
    ("tpep_pickup_datetime", "tpep_pickup_datetime"),
    ("RatecodeID", "ratecode_id"),
])
def test_to_snake(raw, expected):
    assert to_snake(raw) == expected


def test_month_bounds_handles_leap_year():
    assert month_bounds("2024-02") == ("2024-02-01", "2024-02-29")
    assert month_bounds("2025-06") == ("2025-06-01", "2025-06-30")
