"""The week calendar on the request form (static/slot_picker.js) and the two
JSON routes it reads: /calendar/busy.json (Google events) and
/calendar/holidays/<year>.json. Google and Nager.Date are never called."""

import json
import re
from unittest.mock import patch

from services import db, google_sync, holidays
from tests.test_google_sync import GoogleTestCase, reply


def picker_data(html):
    found = re.search(r'<script type="application/json" id="picker-data">(.*?)</script>', html, re.S)
    return json.loads(found.group(1)) if found else None


class PickerPageTests(GoogleTestCase):
    def test_tutee_form_carries_calendar_data(self):
        self.login_as(self.tutee)
        html = self.client.get("/requests").get_data(as_text=True)
        self.assertIn("slot_picker.js", html)
        self.assertIn('data-slot-picker', html)
        data = picker_data(html)
        self.assertRegex(data["today"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertFalse(data["google_connected"])
        self.assertTrue(data["google_configured"])
        self.assertTrue(data["holidays_url"].endswith("/calendar/holidays/"))

    def test_typed_inputs_stay_for_browsers_without_javascript(self):
        self.login_as(self.tutee)
        html = self.client.get("/requests").get_data(as_text=True)
        for name in ("date", "start_time", "end_time"):
            self.assertRegex(html, rf'name="{name}"[^>]*required')

    def test_only_own_open_requests_are_drawn_and_edit_skips_itself(self):
        mine = self.make_request(self.tutee)
        other_tutee = self.make_user("tutee", "other_tutee")
        self.make_request(other_tutee)
        self.login_as(self.tutee)
        data = picker_data(self.client.get("/requests").get_data(as_text=True))
        self.assertEqual(len(data["events"]), 1)
        self.assertEqual(data["mode"], "request")
        data = picker_data(self.client.get(f"/requests/{mine}/edit").get_data(as_text=True))
        self.assertEqual(data["events"], [])

    def test_tutors_free_times_are_listed(self):
        self.make_slot(self.tutor)
        self.login_as(self.tutee)
        data = picker_data(self.client.get("/requests").get_data(as_text=True))
        self.assertEqual(len(data["free"]), 1)
        self.assertEqual(set(data["free"][0]), {"subject", "day", "start", "end"})

    def test_tutor_page_has_no_picker(self):
        self.login_as(self.tutor)
        self.assertIsNone(picker_data(self.client.get("/requests").get_data(as_text=True)))


class BookingPickerTests(GoogleTestCase):
    def test_booking_form_shows_own_free_time_sessions_and_open_requests(self):
        self.make_slot(self.tutor)
        other_tutor = self.make_user("tutor", "Other Tutor")
        self.make_slot(other_tutor, subject="English")
        self.make_session(self.tutor, self.tutee, date="2027-02-03")
        open_id = self.make_request(self.tutee, date="2027-02-09")
        self.login_as(self.tutor)
        html = self.client.get(f"/sessions/new?request_id={open_id}").get_data(as_text=True)
        self.assertIn("data-slot-picker", html)
        data = picker_data(html)
        self.assertEqual(data["mode"], "session")
        self.assertEqual([f["subject"] for f in data["free"]], ["Math"])  # Only this tutor's.
        kinds = sorted(e["kind"] for e in data["events"])
        self.assertEqual(kinds, ["open", "session"])
        session_event = next(e for e in data["events"] if e["kind"] == "session")
        self.assertIn("Ella Santos", session_event["clash"])
        self.assertEqual(data["requests"][str(open_id)]["tutee_id"], self.tutee)

    def test_other_tutors_sessions_show_only_as_tutee_busy_times(self):
        other_tutor = self.make_user("tutor", "Other Tutor")
        self.make_session(other_tutor, self.tutee, date="2027-02-03")
        self.login_as(self.tutor)
        data = picker_data(self.client.get("/sessions/new").get_data(as_text=True))
        self.assertEqual(data["events"], [])
        self.assertEqual(data["tutee_busy"][str(self.tutee)],
                         [{"date": "2027-02-03", "start": "14:00", "end": "15:00"}])

    def test_edit_form_leaves_out_the_session_being_edited(self):
        session_id = self.make_session(self.tutor, self.tutee)
        self.login_as(self.tutor)
        data = picker_data(self.client.get(f"/sessions/{session_id}/edit").get_data(as_text=True))
        self.assertEqual(data["events"], [])
        self.assertEqual(data["requests"], {})

    def test_calendar_is_no_longer_in_the_menu(self):
        for user in (self.tutor, self.tutee, self.coordinator):
            self.login_as(user)
            html = self.client.get("/").get_data(as_text=True)
            self.assertNotIn('href="/calendar"', html)


class BusyTests(GoogleTestCase):
    def test_not_connected(self):
        self.login_as(self.tutee)
        body = self.client.get("/calendar/busy.json?start=2026-12-14").get_json()
        self.assertEqual(body, {"connected": False, "events": []})
        self.mock_request.assert_not_called()

    def test_bad_start_date(self):
        self.login_as(self.tutee)
        self.assertEqual(self.client.get("/calendar/busy.json?start=soon").status_code, 400)

    def test_logged_out_goes_to_login(self):
        self.assertEqual(self.client.get("/calendar/busy.json?start=2026-12-14").status_code, 302)

    def test_events_are_read_and_the_apps_own_are_left_out(self):
        session_id = self.make_session(self.tutor, self.tutee)
        self.connect_user(self.tutee)
        self.run_db(db.save_calendar_event, session_id, self.tutee, "ours")
        self.mock_request.return_value = reply(body={"items": [
            {"id": "ours", "summary": "Peer tutoring", "start": {"dateTime": "2026-12-15T09:00:00+08:00"},
             "end": {"dateTime": "2026-12-15T10:00:00+08:00"}},
            {"id": "a", "summary": "Org meeting", "start": {"dateTime": "2026-12-15T13:00:00+08:00"},
             "end": {"dateTime": "2026-12-15T14:30:00+08:00"}},
            {"id": "b", "summary": "Lunch (free)", "transparency": "transparent",
             "start": {"dateTime": "2026-12-15T12:00:00+08:00"}, "end": {"dateTime": "2026-12-15T13:00:00+08:00"}},
            {"id": "c", "summary": "Trip", "start": {"date": "2026-12-17"}, "end": {"date": "2026-12-18"}},
            {"id": "d", "start": {"dateTime": "2026-12-16T22:00:00+08:00"},
             "end": {"dateTime": "2026-12-17T01:00:00+08:00"}},
        ]})
        self.login_as(self.tutee)
        body = self.client.get("/calendar/busy.json?start=2026-12-14&days=7").get_json()
        self.assertTrue(body["connected"])
        self.assertEqual(body["events"], [
            {"title": "Org meeting", "date": "2026-12-15", "start": "13:00", "end": "14:30"},
            {"title": "Trip", "date": "2026-12-17", "all_day": True},
            {"title": "Busy", "date": "2026-12-16", "start": "22:00", "end": "24:00"},
        ])
        method, url = self.mock_request.call_args.args[:2]
        self.assertEqual(method, "GET")
        self.assertIn("timeMin=2026-12-14T00%3A00%3A00%2B08%3A00", url)
        self.assertIn("timeMax=2026-12-21T00%3A00%3A00%2B08%3A00", url)

    def test_google_error_is_soft(self):
        self.connect_user(self.tutee)
        self.mock_request.return_value = reply(500)
        self.login_as(self.tutee)
        response = self.client.get("/calendar/busy.json?start=2026-12-14")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["events"], [])
        self.assertIn("500", response.get_json()["error"])


class HolidayJsonTests(GoogleTestCase):
    def test_dates_for_a_year(self):
        self.login_as(self.tutee)
        with patch.object(holidays, "holidays_for_year", return_value={"2026-12-25", "2026-12-30"}):
            body = self.client.get("/calendar/holidays/2026.json").get_json()
        self.assertEqual(body, {"year": 2026, "available": True, "dates": ["2026-12-25", "2026-12-30"]})

    def test_service_down(self):
        self.login_as(self.tutee)
        with patch.object(holidays, "holidays_for_year", return_value=None):
            body = self.client.get("/calendar/holidays/2026.json").get_json()
        self.assertEqual(body["available"], False)
        self.assertEqual(body["dates"], [])

    def test_year_out_of_range(self):
        self.login_as(self.tutee)
        self.assertEqual(self.client.get("/calendar/holidays/1900.json").status_code, 400)


class FreeTimePickerTests(GoogleTestCase):
    def test_free_time_form_uses_a_weekly_calendar(self):
        self.make_slot(self.tutor, subject="Physics", day="tue")
        self.login_as(self.tutor)
        html = self.client.get("/availability").get_data(as_text=True)
        self.assertIn("data-slot-picker", html)
        data = picker_data(html)
        self.assertEqual(data["mode"], "weekly")
        self.assertEqual(len(data["events"]), 1)
        self.assertEqual(data["events"][0]["day"], "tue")
        self.assertIn("Physics on Tuesdays", data["events"][0]["clash"])

    def test_edit_leaves_out_the_slot_being_edited(self):
        slot_id = self.make_slot(self.tutor)
        self.login_as(self.tutor)
        data = picker_data(self.client.get(f"/availability/{slot_id}/edit").get_data(as_text=True))
        self.assertEqual(data["events"], [])
