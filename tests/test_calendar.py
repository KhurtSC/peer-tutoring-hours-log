"""Calendar event details, and the sessions page without the old manual buttons."""

import unittest

from services import calendar
from tests.base import ApiTestCase

SESSION = {"id": 7, "date": "2027-02-02", "start_time": "14:00", "end_time": "15:30"}


class EventDetailsTests(unittest.TestCase):
    def test_title_and_description(self):
        title, description = calendar.event_details(SESSION, "Tomas Reyes", "Ella Santos", "Physics")
        self.assertEqual(title, "Peer tutoring: Physics")
        self.assertIn("Tutor: Tomas Reyes\nTutee: Ella Santos", description)

    def test_without_subject(self):
        title, _ = calendar.event_details(SESSION, "A", "B")
        self.assertEqual(title, "Peer tutoring session")


class SessionsPageTests(ApiTestCase):
    def test_no_manual_calendar_buttons(self):
        self.make_session(self.tutor, self.tutee)
        for user_id in (self.tutor, self.tutee, self.coordinator):
            self.login_as(user_id)
            html = self.client.get("/sessions").get_data(as_text=True)
            self.assertNotIn("Add to Google Calendar", html)
            self.assertNotIn(".ics", html)

    def test_ics_download_is_gone(self):
        session_id = self.make_session(self.tutor, self.tutee)
        self.login_as(self.tutor)
        self.assertEqual(self.client.get(f"/sessions/{session_id}/calendar.ics").status_code, 404)
