"""Can one day of live positions be matched to the timetable well enough to measure lateness?"""

import argparse
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import polars as pl

from .extract import BRISTOL

NEAR_STOP_METRES = 300


def running_services(calendar: pl.DataFrame, exceptions: pl.DataFrame, day: date) -> set[str]:
    today = f"{day:%Y%m%d}"
    usual = calendar.filter(
        (pl.col("start_date") <= today)
        & (pl.col("end_date") >= today)
        & (pl.col(f"{day:%A}".lower()) == "1")
    )["service_id"]
    changes = exceptions.filter(pl.col("date") == today)
    added = changes.filter(pl.col("exception_type") == "1")["service_id"]
    removed = changes.filter(pl.col("exception_type") == "2")["service_id"]
    return (set(usual) | set(added)) - set(removed)


def seconds(column: str) -> pl.Expr:
    """Timetable times run past 24:00:00 for buses after midnight."""
    parts = pl.col(column).str.strip_chars().str.split(":")
    return (
        parts.list.get(0).cast(pl.Int64) * 3600
        + parts.list.get(1).cast(pl.Int64) * 60
        + parts.list.get(2).cast(pl.Int64)
    )


def day_start(day: date) -> int:
    """Timetable times count from twelve hours before noon, which copes with clock changes."""
    noon = datetime(day.year, day.month, day.day, 12, tzinfo=ZoneInfo("Europe/London"))
    return int(noon.timestamp()) - 12 * 3600


def metres() -> pl.Expr:
    """Flat-earth distance, accurate enough within one city."""
    north = (pl.col("latitude") - pl.col("stop_lat")) * 111_320
    east = (pl.col("longitude") - pl.col("stop_lon")) * 111_320 * pl.col("stop_lat").radians().cos()
    return (north**2 + east**2).sqrt()


def arrivals(positions: pl.DataFrame, planned: pl.DataFrame, day: date) -> pl.DataFrame:
    """When each bus was nearest each of its stops, and how late that was."""
    seen = (
        positions.join(planned, on="trip_id")
        .with_columns(metres=metres())
        .filter(pl.col("metres") <= NEAR_STOP_METRES)
        .sort("metres", "timestamp")
        .unique(["trip_id", "stop_sequence"], keep="first", maintain_order=True)
    )
    return seen.with_columns(
        minutes_late=(pl.col("timestamp") - day_start(day) - pl.col("due")) / 60
    )


def unseen_trips(planned: pl.DataFrame, seen_ids: pl.DataFrame, routes: pl.DataFrame) -> dict:
    """Why was a planned trip never seen: listed twice, a route with no tracking, or neither?"""
    names = routes.select("route_id", "agency_id", "route_short_name")
    trips = (
        planned.sort("stop_sequence")
        .group_by("trip_id", maintain_order=True)
        .agg(
            pl.first("route_id"),
            calls=pl.concat_str("stop_id", pl.col("due").cast(pl.String), separator="@"),
        )
        .with_columns(calls=pl.col("calls").list.join("|"))
        .join(names, on="route_id")
        .join(seen_ids.with_columns(seen=pl.lit(True)), on="trip_id", how="left")
        .with_columns(pl.col("seen").fill_null(False))
        .with_columns(
            twin_seen=pl.col("seen").any().over("route_short_name", "calls"),
            route_seen=pl.col("seen").any().over("agency_id", "route_short_name"),
            operator_seen=pl.col("seen").any().over("agency_id"),
        )
    )
    unseen = trips.filter(~pl.col("seen"))
    twin = unseen.filter(pl.col("twin_seen"))
    rest = unseen.filter(~pl.col("twin_seen"))
    distinct = trips.unique(["route_short_name", "calls"])
    return {
        "unseen": len(unseen),
        "listed_twice_and_twin_seen": len(twin),
        "operator_never_seen": len(rest.filter(~pl.col("operator_seen"))),
        "route_never_seen": len(rest.filter(pl.col("operator_seen") & ~pl.col("route_seen"))),
        "route_seen_but_not_this_trip": len(rest.filter(pl.col("route_seen"))),
        "distinct_trips_planned": len(distinct),
        "distinct_trips_seen_percent": share(int(distinct["twin_seen"].sum()), len(distinct)),
        "operators_with_most_unexplained": rest.group_by("agency_id")
        .len()
        .sort("len", descending=True)
        .head(8)
        .rows(),
    }


def share(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def check(folder: Path, day: date) -> dict:
    table = {p.stem: pl.read_parquet(p) for p in folder.glob("*.parquet")}
    raw = table["positions"]
    unique = raw.unique(["vehicle_id", "timestamp", "latitude", "longitude", "trip_id"])
    start = day_start(day)
    today = unique.filter(pl.col("timestamp").is_between(start, start + 86400))

    services = running_services(table["calendar"], table["calendar_dates"], day)
    trips = table["trips"].filter(pl.col("service_id").is_in(list(services)))
    south, north, west, east = BRISTOL
    stops = (
        table["stops"]
        .select("stop_id", pl.col("stop_lat").cast(pl.Float64), pl.col("stop_lon").cast(pl.Float64))
        .filter(
            pl.col("stop_lat").is_between(south, north) & pl.col("stop_lon").is_between(west, east)
        )
    )
    planned = (
        table["stop_times"]
        .join(trips.select("trip_id", "route_id"), on="trip_id")
        .join(stops, on="stop_id")
        .select(
            "trip_id",
            "route_id",
            "stop_id",
            pl.col("stop_sequence").cast(pl.Int64),
            "stop_lat",
            "stop_lon",
            due=seconds("arrival_time"),
        )
    )
    planned_ids = planned.select("trip_id").unique()
    every_id = table["trips"].select("trip_id").unique()
    with_trip = today.filter(pl.col("trip_id").is_not_null())
    known = with_trip.join(every_id, on="trip_id", how="semi")
    matched = with_trip.join(planned_ids, on="trip_id", how="semi")
    seen = arrivals(matched.drop("route_id"), planned, day)
    sane = seen.filter(pl.col("minutes_late").is_between(-15, 60))
    counts = table["counts"].row(0, named=True)
    late = sane["minutes_late"]
    return {
        "day": day.isoformat(),
        "snapshots": counts["snapshots"],
        "unreadable_snapshots": counts["failed"],
        "records_national": counts["national"],
        "records_area": len(raw),
        "duplicates_percent": share(len(raw) - len(unique), len(raw)),
        "unique_records_on_the_day": len(today),
        "buses": today["vehicle_id"].n_unique(),
        "records_with_trip_percent": share(len(with_trip), len(today)),
        "records_trip_in_timetable_percent": share(len(known), len(today)),
        "records_matched_today_percent": share(len(matched), len(today)),
        "trips_planned": len(planned_ids),
        "trips_seen": matched["trip_id"].n_unique(),
        "trips_seen_percent": share(matched["trip_id"].n_unique(), len(planned_ids)),
        "stop_calls_planned": len(planned),
        "stop_calls_measured": len(seen),
        "stop_calls_measured_percent": share(len(seen), len(planned)),
        "stop_calls_plausible_percent": share(len(sane), len(seen)),
        "metres_from_stop_median": round(seen["metres"].median() or 0, 1),
        "minutes_late_median": round(late.median() or 0, 1),
        "minutes_late_p10_p90": [round(late.quantile(q) or 0, 1) for q in (0.1, 0.9)],
        "unseen_trips": unseen_trips(planned, matched.select("trip_id").unique(), table["routes"]),
        "sample_trip_ids_unmatched": with_trip.join(every_id, on="trip_id", how="anti")["trip_id"]
        .unique()
        .sort()
        .head(5)
        .to_list(),
        "sample_trip_ids_timetable": planned_ids["trip_id"].sort().head(5).to_list(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--day", type=date.fromisoformat, default=date(2026, 9, 23))
    parser.add_argument("--folder", type=Path, default=Path("data"))
    args = parser.parse_args()
    print(json.dumps(check(args.folder, args.day), indent=2))


if __name__ == "__main__":
    main()
