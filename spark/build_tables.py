"""Turn raw bus positions and timetables into arrival times, with Spark on Databricks.

Reads:  <raw>/positions/day=…/ and <raw>/<timetable table>/day=…/
Writes: positions, planned_calls, arrivals and daily_match in <catalog>.<schema>
"""

import argparse

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

AREA = {"south": 51.35, "north": 51.55, "west": -2.75, "east": -2.40}
NEAR_STOP_METRES = 300
NEAR_DUE_SECONDS = 2 * 3600
WEEK = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def clean_positions(raw: DataFrame) -> DataFrame:
    """The feed repeats a bus's last position until it sends a new one. Keep each report once."""
    return raw.filter("vehicle_id is not null and timestamp is not null").dropDuplicates(
        ["vehicle_id", "timestamp", "latitude", "longitude", "trip_id"]
    )


def running_services(calendar: DataFrame, exceptions: DataFrame, days: DataFrame) -> DataFrame:
    """Which timetable services ran on each day, allowing for one-off changes."""
    today = F.date_format("day", "yyyyMMdd")
    weekday = F.element_at(F.array(*[F.col(d) for d in WEEK]), F.weekday("day") + 1)
    usual = (
        calendar.join(days, "day")
        .filter((F.col("start_date") <= today) & (F.col("end_date") >= today) & (weekday == "1"))
        .select("day", "service_id")
    )
    changes = exceptions.join(days, "day").filter(F.col("date") == today)
    added = changes.filter("exception_type = '1'").select("day", "service_id")
    removed = changes.filter("exception_type = '2'").select("day", "service_id")
    return usual.union(added).distinct().join(removed, ["day", "service_id"], "left_anti")


def seconds(column: str):
    """Timetable times run past 24:00:00 for buses after midnight."""
    part = F.split(F.trim(column), ":")
    return part[0].cast("long") * 3600 + part[1].cast("long") * 60 + part[2].cast("long")


def day_start():
    """Timetable times count from twelve hours before noon, which copes with clock changes."""
    noon = F.concat(F.col("day").cast("string"), F.lit(" 12:00:00")).cast("timestamp")
    return F.unix_timestamp(F.to_utc_timestamp(noon, "Europe/London")) - 12 * 3600


def planned_calls(tables: dict[str, DataFrame]) -> DataFrame:
    """Every stop each bus should make in the area. A journey listed twice gets one journey_id."""
    days = tables["trips"].select("day").distinct()
    services = running_services(tables["calendar"], tables["calendar_dates"], days)
    stops = (
        tables["stops"]
        .select(
            "day",
            "stop_id",
            "stop_name",
            F.col("stop_lat").cast("double"),
            F.col("stop_lon").cast("double"),
        )
        .filter(
            F.col("stop_lat").between(AREA["south"], AREA["north"])
            & F.col("stop_lon").between(AREA["west"], AREA["east"])
        )
    )
    in_trip = Window.partitionBy("day", "trip_id").orderBy("stop_sequence")
    calls = (
        tables["stop_times"]
        .select(
            "day",
            "trip_id",
            "stop_id",
            F.col("stop_sequence").cast("int").alias("stop_sequence"),
            (day_start() + seconds("arrival_time")).alias("due"),
        )
        .join(stops, ["day", "stop_id"])
        .join(
            tables["trips"].select("day", "trip_id", "route_id", "service_id"), ["day", "trip_id"]
        )
        .join(services, ["day", "service_id"])
        .join(
            tables["routes"].select("day", "route_id", "agency_id", "route_short_name"),
            ["day", "route_id"],
        )
        .withColumn("call", F.row_number().over(in_trip))
    )
    journeys = calls.groupBy("day", "trip_id").agg(
        F.md5(
            F.concat_ws(
                "|",
                F.first("route_short_name"),
                F.to_json(F.array_sort(F.collect_list(F.struct("call", "stop_id", "due")))),
            )
        ).alias("journey_id")
    )
    return calls.join(journeys, ["day", "trip_id"]).drop("service_id")


def nearby(positions: DataFrame, planned: DataFrame) -> DataFrame:
    """Reports from a planned trip, near one of its stops and near the time it was due.

    A bus running after midnight belongs to the day before, so both days are tried.
    """
    local_day = F.to_date(F.from_utc_timestamp(F.timestamp_seconds("timestamp"), "Europe/London"))
    candidates = (
        positions.filter("trip_id is not null")
        .select("vehicle_id", "trip_id", "timestamp", "latitude", "longitude")
        .withColumn("day", F.explode(F.array(local_day, F.date_sub(local_day, 1))))
    )
    north = (F.col("latitude") - F.col("stop_lat")) * 111_320
    east = (F.col("longitude") - F.col("stop_lon")) * 111_320 * F.cos(F.radians("stop_lat"))
    return (
        candidates.join(planned, ["day", "trip_id"])
        .filter(F.abs(F.col("timestamp") - F.col("due")) <= NEAR_DUE_SECONDS)
        .withColumn("metres", F.sqrt(north**2 + east**2))
        .filter(F.col("metres") <= NEAR_STOP_METRES)
    )


def arrivals(positions: DataFrame, planned: DataFrame) -> DataFrame:
    """When each journey was nearest each of its stops, and how late that was."""
    closest = Window.partitionBy("day", "journey_id", "call").orderBy("metres", "timestamp")
    return (
        nearby(positions, planned)
        .withColumn("rank", F.row_number().over(closest))
        .filter("rank = 1")
        .withColumn("minutes_late", F.round((F.col("timestamp") - F.col("due")) / 60, 2))
        .select(
            "day",
            "journey_id",
            "trip_id",
            "agency_id",
            "route_short_name",
            "call",
            "stop_id",
            "stop_name",
            "stop_lat",
            "stop_lon",
            "vehicle_id",
            F.timestamp_seconds("due").alias("due_at"),
            F.timestamp_seconds("timestamp").alias("seen_at"),
            "metres",
            "minutes_late",
        )
    )


def daily_match(planned: DataFrame, arrived: DataFrame) -> DataFrame:
    """How much of each day could be measured. Shown beside every result."""
    plan = planned.select("day", "journey_id", "call").distinct()
    totals = plan.groupBy("day").agg(
        F.countDistinct("journey_id").alias("journeys_planned"),
        F.count("*").alias("calls_planned"),
    )
    seen = arrived.groupBy("day").agg(
        F.countDistinct("journey_id").alias("journeys_seen"),
        F.count("*").alias("calls_seen"),
        F.round(F.percentile_approx("minutes_late", 0.5), 1).alias("minutes_late_median"),
    )
    return totals.join(seen, "day", "left").withColumn(
        "journeys_seen_percent",
        F.round(100 * F.coalesce("journeys_seen", F.lit(0)) / F.col("journeys_planned"), 1),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True)
    parser.add_argument("--target", required=True, help="catalog.schema")
    args = parser.parse_args()
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")

    def read(name: str) -> DataFrame:
        return spark.read.option("basePath", f"{args.raw}/{name}").parquet(f"{args.raw}/{name}")

    def save(frame: DataFrame, name: str) -> DataFrame:
        table = f"{args.target}.{name}"
        frame.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(table)
        return spark.table(table)

    names = ("stops", "stop_times", "trips", "routes", "calendar", "calendar_dates")
    positions = save(clean_positions(read("positions")), "positions")
    planned = save(planned_calls({n: read(n) for n in names}), "planned_calls")
    arrived = save(arrivals(positions, planned), "arrivals")
    save(daily_match(planned, arrived), "daily_match").orderBy("day").show(100, truncate=False)


if __name__ == "__main__":
    main()
