import pytest

from mobility.spark.session import get_spark


@pytest.fixture(scope="session")
def spark():
    s = get_spark("tests")
    s.conf.set("spark.sql.shuffle.partitions", "2")
    yield s
    s.stop()


@pytest.fixture
def quality():
    return {
        "taxi_max_duration_min": 360, "taxi_max_distance_mi": 200,
        "taxi_max_total_amount": 2000, "bike_min_duration_min": 1,
        "bike_max_duration_min": 1440,
    }
