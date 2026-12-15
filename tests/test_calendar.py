"""Add-to-calendar: the Google Calendar link, the .ics file, and the sessions page buttons."""

import unittest
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from services import calendar
from tests.base import ApiTestCase

SESSION = {"id": 7, "date": "2027-02-02", "start_time": "14:00", "end_time": "15:30"}


class CalendarHelperTests(unittest.TestCase):
    def test_google_link_has_title_times_in_utc_and_details(self):
        url = calendar.google_calendar_url(SESSION, "Tomas Reyes", "Ella Santos", "Math")
        parts = urlparse(url)
        self.assertEqual(f"{parts.scheme}://{parts.netloc}{parts.path}", calendar.GOOGLE_CALENDAR_URL)
        query = parse_qs(parts.query)
        self.assertEqual(query["action"], ["TEMPLATE"])
        self.assertEqual(query["text"], ["Peer tutoring: Math"])
        # 14:00-15:30 in the Philippines (UTC+8) is 06:00-07:30 UTC.
        self.assertEqual(query["dates"], ["20270202T060000Z/20270202T073000Z"])
        self.assertIn("Tutor: Tomas Reyes", query["details"][0])
        self.assertIn("Tutee: Ella Santos", query["details"][0])

    def test_without_subject(self):
        query = parse_qs(urlparse(calendar.google_calendar_url(SESSION, "A", "B")).query)
        self.assertEqual(query["text"], ["Peer tutoring session"])

    def test_early_morning_moves_to_the_previous_utc_day(self):
        early = {**SESSION, "start_time": "07:00", "end_time": "08:00"}
        query = parse_qs(urlparse(calendar.google_calendar_url(early, "A", "B")).query)
        self.assertEqual(query["dates"], ["20270201T230000Z/20270202T000000Z"])

    def test_ics_file(self):
        now = datetime(2026, 12, 15, 1, 2, 3, tzinfo=timezone.utc)
        text = calendar.ics_text(SESSION, "Tomas Reyes", "Reyes, Ella; Jr.", "Math", now=now)
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))
        for line in ("UID:session-7@peer-tutoring", "DTSTAMP:20261215T010203Z",
                     "DTSTART:20270202T060000Z", "DTEND:20270202T073000Z",
                     "SUMMARY:Peer tutoring: Math"):
            self.assertIn(line + "\r\n", text)
        # Commas, semicolons and newlines are escaped as iCalendar requires.
        self.assertIn("Tutee: Reyes\\, Ella\\; Jr.", text)
        self.assertIn("\\n", text)


class CalendarPageTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        request_id = self.make_request(self.tutee, subject="Physics", status="matched")
        self.session_id = self.make_session(self.tutor, self.tutee, request_id=request_id)

    def test_sessions_page_shows_buttons_for_scheduled_sessions(self):
        cancelled = self.make_session(self.tutor, self.tutee, date="2027-02-09", status="cancelled")
        for user_id in (self.tutor, self.tutee, self.coordinator):
            self.login_as(user_id)
            html = self.client.get("/sessions").get_data(as_text=True)
            self.assertEqual(html.count("Add to Google Calendar"), 1, user_id)  # Not for the cancelled one.
            self.assertIn("calendar.google.com/calendar/render", html)
            self.assertIn(f"/sessions/{self.session_id}/calendar.ics", html)
            self.assertNotIn(f"/sessions/{cancelled}/calendar.ics", html)

    def test_ics_download(self):
        self.login_as(self.tutee)
        response = self.client.get(f"/sessions/{self.session_id}/calendar.ics")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/calendar")
        self.assertIn("attachment", response.headers["Content-Disposition"])
        text = response.get_data(as_text=True)
        self.assertIn("SUMMARY:Peer tutoring: Physics", text)
        self.assertIn("Tutor: Tomas Reyes", text)

    def test_ics_refused_for_someone_elses_session(self):
        self.login_as(self.other_tutee)
        self.assertEqual(self.client.get(f"/sessions/{self.session_id}/calendar.ics").status_code, 403)

    def test_ics_not_for_completed_or_missing_sessions(self):
        done = self.make_session(self.tutor, self.tutee, date="2027-02-03", status="completed")
        self.login_as(self.tutor)
        self.assertEqual(self.client.get(f"/sessions/{done}/calendar.ics").status_code, 404)
        self.assertEqual(self.client.get("/sessions/999/calendar.ics").status_code, 404)

    def test_logged_out_goes_to_login(self):
        response = self.client.get(f"/sessions/{self.session_id}/calendar.ics")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])


if __name__ == "__main__":
    unittest.main()
