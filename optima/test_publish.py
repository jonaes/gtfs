import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

from dl_timetable import AGENCY_TIMEZONE, parse_source
from feed_report import read_zip_table
from publish import ZIP_NAME, publish


WINTER_NOTICE = """
<main id="ote-main">
  <div>
    <p>Der Optima Express Saisons endet am 15.11.2026.</p>
    <p>Wir werden Sie rechtzeitig über das Programm 2027 informieren.</p>
  </div>
  <div class="card fp-card"></div>
</main>
"""

TRIP_MARKUP = """
<div class="card fp-card">
  <div class="card-header"><div>Edirne - Villach</div></div>
  <a class="calc-day" data-dep="24.04.2027 17:45" data-arr="26.04.2027 08:19"></a>
</div>
"""


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.checked_at = datetime(2026, 11, 29, 14, tzinfo=AGENCY_TIMEZONE)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.output = Path(self.directory.name)
        self.feed = self.output / ZIP_NAME
        self.report = self.output / "README.md"
        files = {
            "agency.txt": "agency_timezone\nEurope/Berlin\n",
            "stops.txt": "stop_id,stop_name,stop_timezone\n"
                         "VILLACH,Villach,Europe/Vienna\nEDIRNE,Edirne,Europe/Istanbul\n",
            "routes.txt": "route_id\nOPTIMA\n",
            "trips.txt": "route_id,trip_id,service_id\nOPTIMA,T1,S1\n",
            "calendar_dates.txt": "service_id,date,exception_type\nS1,20261113,1\n",
            "stop_times.txt": "trip_id,stop_id,stop_sequence,departure_time,arrival_time\n"
                              "T1,VILLACH,1,21:00:00,21:00:00\nT1,EDIRNE,2,58:00:00,58:00:00\n",
            "shapes.txt": "shape_id\nEDIRNE\n",
            "feed_info.txt": "feed_start_date,feed_end_date,feed_version\n20260425,20270313,initial\n",
        }
        with ZipFile(self.feed, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        self.original = self.feed.read_bytes()

    def test_confirmed_winter_updates_only_validity_and_report(self):
        publish(WINTER_NOTICE, self.checked_at, self.output)
        previous = self.output / "previous.zip"
        previous.write_bytes(self.original)
        with ZipFile(self.feed) as archive, ZipFile(previous) as original:
            info = read_zip_table(archive, "feed_info.txt")[0]
            self.assertEqual(info["feed_end_date"], "20270313")
            self.assertEqual(info["feed_start_date"], "20260425")
            for name in original.namelist():
                if name != "feed_info.txt":
                    self.assertEqual(archive.read(name), original.read(name), name)
        report = self.report.read_text(encoding="utf-8")
        self.assertIn("Winterpause bestätigt", report)
        self.assertIn("1 insgesamt, davon 0", report)
        self.assertIn("15.11.2026 12:00", report)

    def test_confirmed_late_winter_extends_past_baseline(self):
        late_winter = datetime(2027, 3, 8, 14, tzinfo=AGENCY_TIMEZONE)
        publish(WINTER_NOTICE, late_winter, self.output)
        with ZipFile(self.feed) as archive:
            self.assertEqual(read_zip_table(archive, "feed_info.txt")[0]["feed_end_date"], "20270329")

    def test_new_schedule_takes_precedence_over_winter_notice(self):
        html = WINTER_NOTICE.replace("</main>", TRIP_MARKUP + "</main>")
        trips, season_break = parse_source(html)
        self.assertIsNone(season_break)
        self.assertEqual(trips[0]["verkehrstage"], ["24.04.2027"])
        self.assertEqual(trips[0]["abfahrt_uhrzeit"], "16:45")

    def test_bad_trip_does_not_trigger_winter(self):
        markup = TRIP_MARKUP.replace('data-arr="26.04.2027 08:19"', "")
        html = WINTER_NOTICE.replace("</main>", markup + "</main>")
        with self.assertRaisesRegex(ValueError, "Fahrplaneintrag"):
            publish(html, self.checked_at, self.output)
        self.assertEqual(self.feed.read_bytes(), self.original)
        self.assertFalse(self.report.exists())

    def test_empty_page_without_notice_keeps_published_zip(self):
        with self.assertRaisesRegex(ValueError, "Weder Optima-Fahrten"):
            publish('<main id="ote-main"></main>', self.checked_at, self.output)
        self.assertEqual(self.feed.read_bytes(), self.original)

    def test_notice_inconsistent_with_schedule_keeps_published_zip(self):
        html = WINTER_NOTICE.replace("15.11.2026", "12.11.2026")
        with self.assertRaisesRegex(ValueError, "passt nicht"):
            publish(html, self.checked_at, self.output)
        self.assertEqual(self.feed.read_bytes(), self.original)

    def test_stale_notice_keeps_published_zip(self):
        later = self.checked_at.replace(year=2027)
        with self.assertRaisesRegex(ValueError, "veraltet"):
            publish(WINTER_NOTICE, later, self.output)
        self.assertEqual(self.feed.read_bytes(), self.original)
