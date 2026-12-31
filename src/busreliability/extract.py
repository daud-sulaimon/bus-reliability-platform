"""Read one archived day of bus positions and timetables, and keep one area.

The archive is run for the National Data Library: https://data.datalibrary.uk/transport/BODS-ARCHIVE/
"""

import argparse
import io
import os
import tarfile
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import polars as pl
import zstandard
from google.transit import gtfs_realtime_pb2

ARCHIVE = "https://data.datalibrary.uk/transport/BODS-ARCHIVE"
# South, north, west, east. Bristol and its edges.
BRISTOL = (51.35, 51.55, -2.75, -2.40)
POSITIONS = {
    "vehicle_id": pl.String,
    "trip_id": pl.String,
    "route_id": pl.String,
    "start_date": pl.String,
    "start_time": pl.String,
    "timestamp": pl.Int64,
    "latitude": pl.Float64,
    "longitude": pl.Float64,
}


def in_area(latitude, longitude, area=BRISTOL):
    south, north, west, east = area
    return south <= latitude <= north and west <= longitude <= east


def unzip(name: str, content: bytes) -> bytes:
    if content[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            return z.read(z.namelist()[0])
    return content


def read_snapshot(name: str, content: bytes, area=BRISTOL) -> tuple[int, list[tuple]]:
    """Every bus in the country at one moment: how many there were, and those in the area."""
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(unzip(name, content))
    rows = []
    for entity in feed.entity:
        v = entity.vehicle
        if in_area(v.position.latitude, v.position.longitude, area):
            rows.append(
                (
                    v.vehicle.id or None,
                    v.trip.trip_id or None,
                    v.trip.route_id or None,
                    v.trip.start_date or None,
                    v.trip.start_time or None,
                    v.timestamp or None,
                    v.position.latitude,
                    v.position.longitude,
                )
            )
    return len(feed.entity), rows


def positions(day: date, folder: Path) -> None:
    """Stream the day's file. It is never saved whole."""
    url = f"{ARCHIVE}/gtfsrt/gtfsrt-{day:%Y%m%d}.tar.zst"
    national = snapshots = failed = 0
    rows, waiting = [], []

    def collect(job):
        nonlocal national, snapshots, failed
        try:
            count, found = job.result()
        except Exception as error:  # a damaged snapshot should not lose the day
            failed += 1
            print("could not read a snapshot:", type(error).__name__, error)
            return
        national += count
        snapshots += 1
        rows.extend(found)

    workers = os.cpu_count() or 2
    with urllib.request.urlopen(url) as response, ProcessPoolExecutor(workers) as pool:
        stream = zstandard.ZstdDecompressor(max_window_size=2**31).stream_reader(response)
        with tarfile.open(fileobj=stream, mode="r|") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                if snapshots + len(waiting) < 3:
                    print("snapshot:", member.name, member.size)
                waiting.append(
                    pool.submit(read_snapshot, member.name, tar.extractfile(member).read())
                )
                if len(waiting) >= workers * 4:
                    collect(waiting.pop(0))
        for job in waiting:
            collect(job)
    print(f"{snapshots} snapshots, {failed} unreadable, {national:,} records nationally")
    pl.DataFrame(rows, schema=POSITIONS, orient="row").write_parquet(folder / "positions.parquet")
    pl.DataFrame(
        {"snapshots": [snapshots], "failed": [failed], "national": [national]}
    ).write_parquet(folder / "counts.parquet")


def timetable(day: date, folder: Path, region: str = "south_west") -> None:
    """Keep every table of the region's timetable that says when a bus should be where."""
    saved = folder / "timetables.zip"
    urllib.request.urlretrieve(f"{ARCHIVE}/timetables/timetables-{day:%Y%m%d}.zip", saved)
    with zipfile.ZipFile(saved) as z:
        print("timetable files:", z.namelist())
        name = next(n for n in z.namelist() if region in n.lower().replace("-", "_"))
        z.extract(name, folder)
    saved.unlink()
    with zipfile.ZipFile(folder / name) as z:
        for table in ("stops", "stop_times", "trips", "routes", "calendar", "calendar_dates"):
            with z.open(f"{table}.txt") as f:
                text = pl.read_csv(f.read(), infer_schema=False)
            text.write_parquet(folder / f"{table}.parquet")
            print(table, f"{len(text):,}")
    (folder / name).unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--day", type=date.fromisoformat, default=date(2026, 9, 23))
    parser.add_argument("--folder", type=Path, default=Path("data"))
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    timetable(args.day, args.folder)
    positions(args.day, args.folder)


if __name__ == "__main__":
    main()
