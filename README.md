# Bus Reliability Platform

**How late will my bus be, and how sure can we be?**

This project turns England's live bus positions into tested tables, a report and a delay forecast with
an honest range.

**Status:** Spark and dbt run on Databricks for four weeks of Bristol buses. Next: the Power BI report.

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

## Four weeks on Databricks

About 2.2 billion national records were read for 7 September to 4 October 2026, and the Bristol area was kept.
Lateness was measured at 3,562,431 stops.

| Result | Share of stops |
| --- | --- |
| On time | 66.5% |
| 6 minutes late or more | 18.8% |
| More than 1 minute early | 14.7% |

- On time means up to 1 minute early or less than 6 minutes late.
- Weekdays were worst from 4pm to 6pm, with about 57.5% on time. From 5am to 6am it was 83.3%.
- Between 76% and 84% of planned journeys were seen each day. 71 of 151 routes have enough data to compare.

**This is not the official punctuality figure.** It covers every stop after the first, using the moment a bus
was nearest. Early running grows along a route, so some of it may come from how timetables fill in the stops
between timing points.

## Problems found in the data

- **Mondays list too many journeys.** One operator's Monday also lists its Sunday timetable, probably for bank
  holidays. They are marked and left out: 6,184 journeys over four Mondays, of which 6 were seen. The rule was
  written from one Monday and then held on the other three. A test fails if it ever catches buses that did
  run. The working is in [`queries/monday.sql`](queries/monday.sql).
- **Two afternoons have gaps.** Bristol reports fell by up to about 90% between noon and 6pm on 10 September,
  and by up to about 60% between 1pm and 5pm on 16 September. National records were normal on both days, so
  the cause is probably local. See [`queries/odd_days.sql`](queries/odd_days.sql).
- **Some operators sent no usable positions.** Their journeys count as not seen, which does not mean cancelled.
- **A few journeys may still be listed twice,** about 1% on the two days checked.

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
3. Run the **dbt** workflow. It builds the tables below and tests them.

| Table | What it holds |
| --- | --- |
| `journeys` | Every planned journey, and whether it was seen |
| `measured_calls` | Lateness at each stop |
| `daily_coverage` | How much of each day could be measured |
| `route_reliability` | Lateness by route, and whether there is enough data to compare it |
| `hourly_reliability` | Lateness by hour, for weekdays and weekends |

## Data

- Bus positions and timetables: [Bus Open Data Service](https://www.bus-data.dft.gov.uk/), Department for
  Transport.
- Past days: the [archive](https://data.datalibrary.uk/transport/BODS-ARCHIVE/) run for the National Data
  Library.

Contains public sector information licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

Matching positions to stops follows the approach in
[this 2026 study](https://arxiv.org/abs/2603.11477) of the same data.
