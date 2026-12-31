# Bus Reliability Platform

**How late will my bus be, and how sure can we be?**

This project turns England's live bus positions into tested tables, a report and a delay forecast with
an honest range.

**Status:** just started. The first step measures, for one day in Bristol, how many live records can be
matched to a timetabled trip. That decides whether the rest is worth building.

## Run the first check

It downloads about 4 GB and keeps only the Bristol area.

```bash
pip install -e ".[dev]"
python -m busreliability.extract   # 23 September 2026
python -m busreliability.check
```

## Data

- Bus positions and timetables: [Bus Open Data Service](https://www.bus-data.dft.gov.uk/), Department for
  Transport.
- Past days: the [archive](https://data.datalibrary.uk/transport/BODS-ARCHIVE/) run for the National Data
  Library.

Contains public sector information licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

Matching positions to stops follows the approach in
[this 2026 study](https://arxiv.org/abs/2603.11477) of the same data.
