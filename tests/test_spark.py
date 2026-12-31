import sys
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession

sys.path.append(str(Path(__file__).parents[1] / "spark"))
import build_tables as b

DAY = date(2026, 9, 23)  # a Wednesday, in summer time


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder.master("local[2]")
        .config("spark.sql.shuffle.partitions", 2)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", False)
        .getOrCreate()
    )
    yield session
    session.stop()


def at(hour, minute=0, day=23):
    """A local time in Bristol, one hour ahead of UTC in September."""
    return int(datetime(2026, 9, day, hour, minute, tzinfo=UTC).timestamp()) - 3600


@pytest.fixture(scope="module")
def tables(spark):
    def table(columns, *rows):
        return spark.createDataFrame([(DAY, *r) for r in rows], ["day", *columns.split()])

    def service(name, wednesday):
        return (
            name,
            "20260901",
            "20261231",
            *("1" if i == 2 and wednesday else "0" for i in range(7)),
        )

    return {
        "calendar": table(
            "service_id start_date end_date " + " ".join(b.WEEK),
            service("weekday", True),
            service("other", False),
        ),
        "calendar_dates": table("service_id date exception_type", ("none", "20260923", "1")),
        "routes": table(
            "route_id agency_id route_short_name", ("r1", "OP1", "76"), ("r2", "OP1", "76")
        ),
        "trips": table(
            "trip_id route_id service_id",
            ("A", "r1", "weekday"),
            ("A copy", "r2", "weekday"),
            ("NIGHT", "r1", "weekday"),
            ("NOT TODAY", "r1", "other"),
        ),
        "stops": table(
            "stop_id stop_name stop_lat stop_lon",
            ("s1", "Centre", "51.45", "-2.59"),
            ("far", "Leeds", "53.80", "-1.55"),
        ),
        "stop_times": table(
            "trip_id stop_id stop_sequence arrival_time",
            ("A", "s1", "1", "09:00:00"),
            ("A", "far", "2", "15:00:00"),
            ("A copy", "s1", "1", "09:00:00"),
            ("NIGHT", "s1", "1", "24:30:00"),
            ("NOT TODAY", "s1", "1", "09:00:00"),
        ),
    }


@pytest.fixture(scope="module")
def result(spark, tables):
    rows = [
        ("bus1", "A", at(9, 3), 51.4518, -2.59),
        ("bus1", "A", at(9, 4), 51.4500, -2.59),
        ("bus1", "A", at(9, 4), 51.4500, -2.59),
        ("bus1", "A", at(20), 51.4500, -2.59),
        ("bus2", "NIGHT", at(0, 35, day=24), 51.4500, -2.59),
        ("bus3", "NOT TODAY", at(9), 51.4500, -2.59),
        ("bus4", None, at(9), 51.4500, -2.59),
    ]
    raw = spark.createDataFrame(
        rows, "vehicle_id string, trip_id string, timestamp long, latitude double, longitude double"
    )
    positions = b.clean_positions(raw)
    planned = b.planned_calls(tables)
    arrived = b.arrivals(positions, planned)
    return {
        "positions": positions.count(),
        "planned": planned.collect(),
        "arrivals": {r.trip_id: r for r in arrived.collect()},
        "match": b.daily_match(planned, arrived).collect(),
    }


def test_repeated_reports_are_dropped(result):
    assert result["positions"] == 6


def test_only_todays_stops_in_the_area_are_planned(result):
    assert sorted(r.trip_id for r in result["planned"]) == ["A", "A copy", "NIGHT"]


def test_lateness_uses_the_moment_nearest_the_stop(result):
    assert result["arrivals"]["A"].minutes_late == 4


def test_a_bus_after_midnight_belongs_to_the_day_before(result):
    night = result["arrivals"]["NIGHT"]
    assert (night.day, night.minutes_late) == (DAY, 5)


def test_a_journey_listed_twice_is_counted_once(result):
    (day,) = result["match"]
    assert (day.journeys_planned, day.journeys_seen, day.journeys_seen_percent) == (2, 2, 100)
