"""Service hours (services/reports.py) and the hours report pages."""

import csv
import io
import unittest

from models.constants import REQUIRED_HOURS
from services import db, reports
from tests.base import ApiTestCase


def tutor(tutor_id, name):
    return {"id": tutor_id, "username": name.lower(), "full_name": name}


def session(tutor_id, start, end, status="completed", date="2026-11-03"):
    return {"id": None, "request_id": None, "tutor_id": tutor_id, "tutee_id": 9, "date": date,
            "start_time": start, "end_time": end, "status": status}


class HoursTests(unittest.TestCase):  # No app or database needed.
    TUTORS = [tutor(1, "Ana"), tutor(2, "Ben")]

    def test_only_completed_sessions_count(self):
        rows = [session(1, "13:00", "14:30"),               # 1.5 hours
                session(1, "09:00", "10:00", "cancelled"),  # not counted
                session(1, "10:00", "11:00", "scheduled"),  # not counted
                session(2, "08:00", "09:00")]
        report = {row["tutor_id"]: row for row in reports.hours_by_tutor(self.TUTORS, rows)}
        self.assertEqual(report[1]["hours"], 1.5)
        self.assertEqual(report[1]["completed_sessions"], 1)
        self.assertEqual(report[2]["hours"], 1.0)

    def test_tutor_without_sessions_has_zero_and_order_is_most_hours_first(self):
        report = reports.hours_by_tutor(self.TUTORS, [session(2, "08:00", "10:00")])
        self.assertEqual([row["full_name"] for row in report], ["Ben", "Ana"])
        self.assertEqual(report[1]["hours"], 0)

    def test_certificate_boundary(self):
        rows = [session(1, "08:00", "11:00"),   # 3 hours: exactly the threshold
                session(2, "08:00", "10:45")]   # 2.75 hours: just below
        report = reports.hours_by_tutor(self.TUTORS, rows, required=3)
        names = [row["full_name"] for row in reports.certificate_list(report)]
        self.assertEqual(names, ["Ana"])

    def test_default_threshold_is_required_hours(self):
        hours = REQUIRED_HOURS
        rows = [session(1, f"{8 + day % 10:02d}:00", f"{9 + day % 10:02d}:00", date=f"2026-11-{day + 1:02d}")
                for day in range(int(hours))]  # REQUIRED_HOURS one-hour sessions
        report = reports.hours_by_tutor(self.TUTORS, rows)
        self.assertTrue(report[0]["certificate"])
        self.assertFalse(report[1]["certificate"])

    def test_csv_columns_and_totals(self):
        report = reports.hours_by_tutor(self.TUTORS, [session(1, "13:00", "14:30")])
        rows = list(csv.DictReader(io.StringIO(reports.report_csv(report))))
        self.assertEqual(tuple(rows[0].keys()), reports.CSV_COLUMNS)
        self.assertEqual(rows[0]["full_name"], "Ana")
        self.assertEqual(rows[0]["hours"], "1.50")
        self.assertEqual(rows[1]["hours"], "0.00")

    def test_chart_is_a_png(self):
        report = reports.hours_by_tutor(self.TUTORS, [session(1, "13:00", "14:30")])
        self.assertTrue(reports.chart_png(report).startswith(b"\x89PNG"))
        self.assertTrue(reports.chart_png([]).startswith(b"\x89PNG"))  # No tutors: still an image.
        self.assertNotEqual(reports.chart_png(report, theme="dark"), reports.chart_png(report))


class ReportPageTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.make_session(self.tutor, self.tutee, start_time="13:00", end_time="14:30", status="completed")
        self.make_session(self.other_tutor, self.tutee, date="2027-02-03", status="completed")
        self.make_session(self.tutor, self.tutee, date="2027-02-04", status="cancelled")

    def test_coordinator_sees_everyone(self):
        self.login_as(self.coordinator)
        html = self.client.get("/reports").get_data(as_text=True)
        self.assertIn("Tomas Reyes", html)
        self.assertIn("Tina Cruz", html)
        self.assertIn(">2.5<", html)  # 1.5 + 1, the cancelled session left out

    def test_tutor_sees_own_hours_only(self):
        self.login_as(self.tutor)
        response = self.client.get("/reports/hours.csv")
        self.assertEqual(response.mimetype, "text/csv")
        self.assertIn("attachment", response.headers["Content-Disposition"])
        rows = list(csv.DictReader(io.StringIO(response.get_data(as_text=True))))
        self.assertEqual([row["full_name"] for row in rows], ["Tomas Reyes"])
        self.assertEqual(rows[0]["hours"], "1.50")

    def test_chart_route(self):
        self.login_as(self.coordinator)
        response = self.client.get("/reports/chart.png")
        self.assertEqual(response.mimetype, "image/png")

    def test_tutee_refused(self):
        self.login_as(self.tutee)
        for path in ("/reports", "/reports/chart.png", "/reports/hours.csv"):
            self.assertEqual(self.client.get(path).status_code, 403, path)

    def test_hours_follow_session_changes(self):
        self.login_as(self.coordinator)
        self.run_db(db.add_session, {"request_id": None, "tutor_id": self.tutor, "tutee_id": self.tutee,
                                     "date": "2027-02-05", "start_time": "09:00", "end_time": "11:00",
                                     "status": "completed"})
        rows = list(csv.DictReader(io.StringIO(self.client.get("/reports/hours.csv").get_data(as_text=True))))
        self.assertEqual(rows[0]["hours"], "3.50")
