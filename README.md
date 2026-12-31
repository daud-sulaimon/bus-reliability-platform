# Bus Reliability Platform

**How late will my bus be, and how sure can we be?**

This project turns England's live bus positions into tested tables, a report and a delay forecast with
an honest range.

**Status:** the Spark tables run on Databricks for one week of Bristol buses. Next: dbt tables and checks.

## First result: one day in Bristol

Wednesday 23 September 2026, from 80.7 million records nationally and 1.1 million in the Bristol area.

| Question | Result |
| --- | --- |
| How many live records match a trip timetabled that day? | 95.1% |
| How many different planned trips were seen? | 82.0% |
| How many raw records are repeats? | 48.8% |
| How late was a typical bus? | 1.7 minutes |

- Trips listed twice in the timetable are counted once. Without that, only 54% of trips would seem to have
  run.
- Not seen does not mean cancelled. Some operators sent no usable positions that day.
- Lateness is measured when a bus was nearest each stop. It is a first look, for one day only.

## First week on Databricks

545 million national records were read for 21 to 27 September 2026, and the Bristol area was kept. Typical
means the median.

| Day | Journeys planned | Seen | Typical minutes late |
| --- | --- | --- | --- |
| Mon 21 | 7,358 | 66.3% | 1.2 |
| Tue 22 | 5,955 | 81.9% | 1.6 |
| Wed 23 | 5,955 | 82.1% | 1.7 |
| Thu 24 | 5,957 | 81.9% | 1.6 |
| Fri 25 | 6,050 | 77.8% | 1.6 |
| Sat 26 | 5,191 | 77.3% | 1.8 |
| Sun 27 | 3,513 | 74.9% | 1.3 |

**Open question:** Monday lists about 1,400 more journeys than the other weekdays, yet about the same number
were seen. The timetable may hold two versions of some routes that day. Do not use Monday until this is
explained.

## Run the first check

It downloads about 4 GB and keeps only the Bristol area.

```bash
pip install -e ".[dev]"
python -m busreliability.extract   # 23 September 2026
python -m busreliability.check
```

## Build the tables on Databricks

`spark/build_tables.py` turns raw files into four tables: clean positions, planned stops, arrival times, and
how much of each day could be measured. `databricks.yml` creates everything it needs, on the free edition.

1. Add two repository secrets: `DATABRICKS_HOST` and `DATABRICKS_TOKEN`.
2. Run the **Load and build on Databricks** workflow.

## Data

- Bus positions and timetables: [Bus Open Data Service](https://www.bus-data.dft.gov.uk/), Department for
  Transport.
- Past days: the [archive](https://data.datalibrary.uk/transport/BODS-ARCHIVE/) run for the National Data
  Library.

Contains public sector information licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

Matching positions to stops follows the approach in
[this 2026 study](https://arxiv.org/abs/2603.11477) of the same data.
