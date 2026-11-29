This script generates an GTFS file for the Optima Express Villach <> Edirne from the timetable data from https://optimatours.de/timetable

Download here:
https://github.com/jonaes/gtfs/raw/refs/heads/main/output/optima_gtfs.zip

The [feed report](output/README.md) lists all departures in the ZIP with local
times, the feed validity period, and any confirmed seasonal break.

GitHub Actions checks the timetable every Monday. During a confirmed seasonal
break, it retains the most recent service dates. Validity ends 120 days after
the last departure date or 21 days after the latest successful check, whichever
is later. The next timetable is picked up when Optima publishes it. Fetch and
parser failures leave the last published ZIP and report in place.

Not an official feed.
