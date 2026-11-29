import csv
import io
from datetime import datetime, timedelta, timezone

from dl_timetable import AGENCY_TIMEZONE
from feed_report import read_departures

CHECK_INTERVAL_DAYS = 7
OUTPUT_FILE = "feed_info.txt"


def encode_feed_info(info):
    content = io.StringIO(newline="")
    writer = csv.DictWriter(content, fieldnames=list(info), lineterminator="\n")
    writer.writeheader()
    writer.writerow(info)
    return content.getvalue().encode("utf-8")


def feed_version(checked_at):
    return checked_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S")


def generate_feed_info(checked_at=None):
    if checked_at is None:
        checked_at = datetime.now(AGENCY_TIMEZONE)

    def read_table(name):
        with open(name, encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    departures = read_departures(read_table)
    first_day = min(trip.service_date for trip in departures)
    last_arrival = max(trip.arrival.astimezone(AGENCY_TIMEZONE).date() for trip in departures)
    today = checked_at.astimezone(AGENCY_TIMEZONE).date()
    if last_arrival < today:
        raise ValueError("Optima liefert nur vergangene Fahrten, der Saisonhinweis fehlt")

    # Bridge the next weekly source check. Transitous checks the end date at midnight.
    valid_to = last_arrival + timedelta(days=CHECK_INTERVAL_DAYS + 1)
    info = {
        "feed_publisher_name": "No official feed",
        "feed_publisher_url": "https://github.com/jonaes/gtfs/",
        "feed_lang": "de",
        "feed_start_date": f"{min(today, first_day):%Y%m%d}",
        "feed_end_date": f"{valid_to:%Y%m%d}",
        "feed_version": feed_version(checked_at),
        "feed_contact_email": "",
    }
    with open(OUTPUT_FILE, "wb") as handle:
        handle.write(encode_feed_info(info))
    print(f"{OUTPUT_FILE} geschrieben ({info['feed_version']})")


if __name__ == "__main__":
    generate_feed_info()
