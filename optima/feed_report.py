import csv
import io
from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from dl_timetable import URL, SeasonBreak
from gtfs_time import gtfs_minutes_to_datetime, gtfs_time_to_minutes


@dataclass(frozen=True)
class Departure:
    trip_id: str
    service_date: date
    origin: str
    destination: str
    departure: datetime
    arrival: datetime


def read_zip_table(archive, name):
    return list(csv.DictReader(io.StringIO(archive.read(name).decode("utf-8-sig"))))


def read_departures(read_table):
    """Expand the published trip variants into individual dated departures."""
    timezone = ZoneInfo(read_table("agency.txt")[0]["agency_timezone"])
    stops = {row["stop_id"]: row for row in read_table("stops.txt")}
    times = {}
    for row in read_table("stop_times.txt"):
        times.setdefault(row["trip_id"], []).append(row)

    days = {}
    for row in read_table("calendar_dates.txt"):
        if row["exception_type"] == "1":
            day = datetime.strptime(row["date"], "%Y%m%d").date()
            days.setdefault(row["service_id"], set()).add(day)

    departures = []
    for trip in read_table("trips.txt"):
        trip_id = trip["trip_id"]
        bounds = sorted(times[trip_id], key=lambda row: int(row["stop_sequence"]))
        first, last = bounds[0], bounds[-1]
        origin, destination = stops[first["stop_id"]], stops[last["stop_id"]]
        start = gtfs_time_to_minutes(first["departure_time"])
        end = gtfs_time_to_minutes(last["arrival_time"])
        for day in days[trip["service_id"]]:
            departures.append(Departure(
                trip_id, day, origin["stop_name"], destination["stop_name"],
                gtfs_minutes_to_datetime(start, day, timezone).astimezone(ZoneInfo(origin["stop_timezone"])),
                gtfs_minutes_to_datetime(end, day, timezone).astimezone(ZoneInfo(destination["stop_timezone"])),
            ))

    if not departures:
        raise ValueError("Der GTFS-Feed enthält keine datierten Abfahrten")
    return sorted(departures, key=lambda trip: trip.departure)


def write_report(path, feed_path, checked_at, season_break: SeasonBreak | None):
    with ZipFile(feed_path) as archive:
        info = read_zip_table(archive, "feed_info.txt")[0]
        departures = read_departures(lambda name: read_zip_table(archive, name))

    remaining = sum(trip.departure >= checked_at for trip in departures)
    latest = max(trip.service_date for trip in departures)
    valid_from = datetime.strptime(info["feed_start_date"], "%Y%m%d").date()
    valid_to = datetime.strptime(info["feed_end_date"], "%Y%m%d").date()
    lines = [
        "# Optima Express · GTFS-Feed",
        "",
        f"[GTFS herunterladen](optima_gtfs.zip) · [Fahrplanquelle]({URL})",
        "",
        f"- **Stand** {checked_at:%d.%m.%Y, %H:%M %Z}",
        f"- **Status** {'Winterpause bestätigt' if season_break else 'Fahrplan eingelesen'}",
        f"- **Feed gültig** {valid_from:%d.%m.%Y} bis {valid_to:%d.%m.%Y}",
        f"- **Abfahrten im Feed** {len(departures)} insgesamt, davon {remaining} ab Berichtszeitpunkt",
        f"- **Letzter Verkehrstag im Feed** {latest:%d.%m.%Y}",
    ]

    if season_break:
        lines += [
            f"- **Saisonende laut Optima** {season_break.end:%d.%m.%Y}",
            f"- **Nächste Saison** {season_break.next_year} angekündigt, Termine ausstehend",
            "",
            "> " + escape(season_break.notice),
            "",
            "Die unten aufgeführten Abfahrten stammen aus dem zuletzt veröffentlichten Saisonfahrplan.",
        ]

    lines += [
        "",
        "## Abfahrten im veröffentlichten ZIP",
        "",
        "Abfahrt und Ankunft erscheinen jeweils in Ortszeit. Die Zielankunft ist ein Circa-Wert.",
        "",
        "| Start | Abfahrt | Ziel | Ankunft ca. | GTFS-Fahrt |",
        "| --- | --- | --- | --- | --- |",
    ]
    for trip in departures:
        lines.append(
            f"| {trip.origin} | {trip.departure:%d.%m.%Y %H:%M} | {trip.destination} | "
            f"{trip.arrival:%d.%m.%Y %H:%M} | `{trip.trip_id}` |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
