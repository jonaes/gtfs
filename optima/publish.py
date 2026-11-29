from copy import copy
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from dl_timetable import AGENCY_TIMEZONE, URL, fetch_html, parse_source, write_timetable
from enrich import enrich_stop_times
from feed_report import read_departures, read_zip_table, write_report
from generate_info import CHECK_INTERVAL_DAYS, encode_feed_info, feed_version, generate_feed_info
from generate_shapes import main as generate_shapes
from pack_gtfs import GTFS_FILES, build_zip
from process_timetable import main as process_timetable

OUTPUT_DIR = Path(__file__).resolve().parents[1] / "output"
ZIP_NAME = "optima_gtfs.zip"
WINTER_VALIDITY_DAYS = 3 * CHECK_INTERVAL_DAYS
WINTER_BASELINE_DAYS = 120


def refresh_winter_feed(previous, target, season_break, checked_at):
    today = checked_at.astimezone(AGENCY_TIMEZONE).date()
    stale_on = season_break.end + timedelta(days=365)
    if not season_break.end <= today < stale_on:
        raise ValueError(f"Saisonhinweis ist noch nicht wirksam oder veraltet: {season_break.end:%d.%m.%Y}")

    with ZipFile(previous) as source:
        missing = set(GTFS_FILES) - set(source.namelist())
        if missing:
            raise ValueError(f"Im bisherigen GTFS fehlen Dateien: {', '.join(sorted(missing))}")
        departures = read_departures(lambda name: read_zip_table(source, name))
        last_day = max(trip.service_date for trip in departures)
        if last_day.year != season_break.end.year or last_day > season_break.end:
            raise ValueError(
                f"Saisonende {season_break.end:%d.%m.%Y} passt nicht zum letzten "
                f"GTFS-Verkehrstag {last_day:%d.%m.%Y}"
            )
        if any(trip.departure > checked_at for trip in departures):
            raise ValueError("Das veröffentlichte GTFS enthält noch zukünftige Abfahrten")

        info = read_zip_table(source, "feed_info.txt")[0]
        baseline = last_day + timedelta(days=WINTER_BASELINE_DAYS)
        rolling_end = today + timedelta(days=WINTER_VALIDITY_DAYS)
        valid_to = min(max(baseline, rolling_end), stale_on)
        info["feed_end_date"] = f"{valid_to:%Y%m%d}"
        info["feed_version"] = feed_version(checked_at)
        with ZipFile(target, "w") as archive:
            for entry in source.infolist():
                content = encode_feed_info(info) if entry.filename == "feed_info.txt" else source.read(entry)
                archive.writestr(copy(entry), content)
    print(f"Winterpause bestätigt. Saisonende {season_break.end:%d.%m.%Y}, Feed gültig bis {valid_to:%d.%m.%Y}.")


def publish(html, checked_at, output_dir=OUTPUT_DIR, previous_feed=None):
    trips, season_break = parse_source(html)
    output_dir.mkdir(parents=True, exist_ok=True)
    published_feed = output_dir / ZIP_NAME
    with TemporaryDirectory(dir=output_dir) as temp:
        staging = Path(temp)
        staged_feed = staging / ZIP_NAME
        staged_report = staging / "README.md"
        if season_break:
            refresh_winter_feed(previous_feed or published_feed, staged_feed, season_break, checked_at)
        else:
            write_timetable(trips)
            process_timetable()
            generate_shapes()
            enrich_stop_times()
            generate_feed_info(checked_at)
            build_zip(staged_feed)

        write_report(staged_report, staged_feed, checked_at, season_break)
        staged_feed.replace(published_feed)
        staged_report.replace(output_dir / "README.md")


if __name__ == "__main__":
    publish(fetch_html(URL), datetime.now(AGENCY_TIMEZONE))
