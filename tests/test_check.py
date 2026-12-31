from datetime import UTC, date, datetime

import polars as pl
import pytest
from google.transit import gtfs_realtime_pb2

from busreliability.check import check, day_start, running_services, unseen_trips
from busreliability.extract import POSITIONS, read_snapshot

DAY = date(2026, 9, 23)  # a Wednesday
WEEK = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def calendar(service: str, days: str) -> dict:
    return {
        "service_id": service,
        "start_date": "20260901",
        "end_date": "20261231",
        **{d: ("1" if d in days else "0") for d in WEEK},
    }


@pytest.fixture
def folder(tmp_path):
    def save(name, rows, schema=None):
        pl.DataFrame(rows, schema=schema, orient="row" if schema else None).write_parquet(
            tmp_path / f"{name}.parquet"
        )

    save("calendar", [calendar("weekday", "wednesday"), calendar("weekend", "saturday")])
    save("calendar_dates", {"service_id": ["none"], "date": ["20260923"], "exception_type": ["1"]})
    save(
        "trips",
        {
            "trip_id": ["A", "B", "SAT"],
            "route_id": ["1", "1", "1"],
            "service_id": ["weekday", "weekday", "weekend"],
        },
    )
    save("routes", {"route_id": ["1"], "agency_id": ["OP1"], "route_short_name": ["76"]})
    save("stops", {"stop_id": ["s"], "stop_lat": ["51.45"], "stop_lon": ["-2.59"]})
    save(
        "stop_times",
        {
            "trip_id": ["A", "B", "SAT"],
            "stop_id": ["s"] * 3,
            "stop_sequence": ["1"] * 3,
            "arrival_time": ["09:00:00", "10:00:00", "09:00:00"],
        },
    )
    nine = day_start(DAY) + 9 * 3600
    bus = lambda trip, late, lat=51.45: ("bus", trip, "1", None, None, nine + late * 60, lat, -2.59)  # noqa: E731
    rows = [
        bus("A", 3, 51.452),  # approaching
        bus("A", 4),  # at the stop, four minutes late
        bus("A", 4),  # the same record again
        bus(None, 5),
        bus("SAT", 6),  # in the timetable, but not today
        bus("GONE", 7),
    ]
    save("positions", rows, POSITIONS)
    save("counts", {"snapshots": [2], "failed": [0], "national": [100]})
    return tmp_path


def test_check_counts_matches_and_lateness(folder):
    result = check(folder, DAY)
    assert result["unique_records_on_the_day"] == 5
    assert result["duplicates_percent"] == 16.7
    assert result["records_with_trip_percent"] == 80
    assert result["records_trip_in_timetable_percent"] == 60
    assert result["records_matched_today_percent"] == 40
    assert (result["trips_planned"], result["trips_seen"]) == (2, 1)
    assert result["stop_calls_measured"] == 1
    assert result["minutes_late_median"] == 4


def test_day_starts_at_local_midnight_in_summer_time():
    assert datetime.fromtimestamp(day_start(DAY), UTC).hour == 23


def test_exceptions_change_the_calendar():
    usual = pl.DataFrame([calendar("on", "wednesday"), calendar("off", "saturday")])
    changes = pl.DataFrame(
        {"service_id": ["on", "off"], "date": ["20260923"] * 2, "exception_type": ["2", "1"]}
    )
    assert running_services(usual, changes, DAY) == {"off"}


def test_snapshot_keeps_only_the_area():
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    for i, latitude in enumerate((51.45, 53.8)):
        entity = feed.entity.add(id=str(i))
        entity.vehicle.vehicle.id = f"bus{i}"
        entity.vehicle.position.latitude = latitude
        entity.vehicle.position.longitude = -2.59
    count, rows = read_snapshot("x", feed.SerializeToString())
    assert count == 2
    assert [r[0] for r in rows] == ["bus0"]
    assert rows[0][1] is None


def test_a_trip_listed_twice_counts_as_seen_once():
    planned = pl.DataFrame(
        {
            "trip_id": ["A", "A copy", "B", "C"],
            "route_id": ["1", "2", "1", "3"],
            "stop_id": ["s"] * 4,
            "stop_sequence": [1] * 4,
            "due": [100, 100, 200, 100],
        }
    )
    routes = pl.DataFrame(
        {
            "route_id": ["1", "2", "3"],
            "agency_id": ["OP1", "OP1", "OP2"],
            "route_short_name": ["76", "76", "5"],
        }
    )
    result = unseen_trips(planned, pl.DataFrame({"trip_id": ["A"]}), routes)
    assert result["listed_twice_and_twin_seen"] == 1
    assert result["route_seen_but_not_this_trip"] == 1
    assert result["operator_never_seen"] == 1
    assert result["distinct_trips_planned"] == 3
    assert result["distinct_trips_seen_percent"] == 33.3
