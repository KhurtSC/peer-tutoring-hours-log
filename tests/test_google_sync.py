"""Google Calendar sync (services/google_sync.py and the /calendar pages).

Google is never called: requests.post (token, revoke) and requests.request
(Calendar events) are replaced by fakes that record what was sent.
"""

import time
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import requests

from services import db, google_sync
from tests.base import ApiTestCase


def reply(status_code=200, body=None):
    response = MagicMock(status_code=status_code, ok=status_code < 400)
    response.json.return_value = body or {}
    return response


class GoogleTestCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.app.config.update(GOOGLE_CLIENT_ID="test-client", GOOGLE_CLIENT_SECRET="test-secret",
                               GOOGLE_REDIRECT_URI="http://localhost/calendar/callback")
        post_patcher = patch.object(google_sync.requests, "post",
                                    return_value=reply(body={"access_token": "new-access", "expires_in": 3600}))
        self.mock_post = post_patcher.start()
        self.addCleanup(post_patcher.stop)
        request_patcher = patch.object(google_sync.requests, "request",
                                       return_value=reply(body={"id": "evt1"}))
        self.mock_request = request_patcher.start()
        self.addCleanup(request_patcher.stop)

    def connect_user(self, user_id, expires_at=None):
        """Store tokens as if the user had connected (expires_at=None means still valid)."""
        self.run_db(db.save_google_token, user_id, "refresh-1", "access-1",
                    time.time() + 3000 if expires_at is None else expires_at, "2026-12-15T00:00:00+00:00")

    def calls(self, method):
        return [call for call in self.mock_request.call_args_list if call.args[0] == method]


class ConnectTests(GoogleTestCase):
    def test_not_configured(self):
        self.app.config.update(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET="")
        self.login_as(self.tutor)
        self.assertIn("Not set up yet", self.client.get("/calendar").get_data(as_text=True))
        response = self.client.post("/calendar/connect")
        self.assertIn("/calendar", response.headers["Location"])
        self.assertNotIn("google", response.headers["Location"])

    def test_connect_sends_user_to_google_with_a_state(self):
        self.login_as(self.tutee)
        response = self.client.post("/calendar/connect")
        url = urlparse(response.headers["Location"])
        self.assertEqual(url.netloc, "accounts.google.com")
        query = parse_qs(url.query)
        self.assertEqual(query["client_id"], ["test-client"])
        self.assertEqual(query["scope"], [google_sync.SCOPE])
        self.assertEqual(query["access_type"], ["offline"])
        with self.client.session_transaction() as flask_session:
            self.assertEqual(flask_session["google_state"], query["state"][0])

    def test_callback_saves_tokens_and_adds_scheduled_sessions(self):
        self.make_session(self.tutor, self.tutee)
        self.login_as(self.tutee)
        with self.client.session_transaction() as flask_session:
            flask_session["google_state"] = "abc"
        self.mock_post.return_value = reply(body={"access_token": "a", "refresh_token": "r", "expires_in": 3600})
        response = self.client.get("/calendar/callback?state=abc&code=the-code", follow_redirects=True)
        self.assertIn("Google Calendar connected. 1 scheduled session added.", response.get_data(as_text=True))
        token = self.run_db(db.get_google_token, self.tutee)
        self.assertEqual(token["refresh_token"], "r")
        self.assertEqual(self.mock_post.call_args.kwargs["data"]["code"], "the-code")
        self.assertEqual(len(self.calls("POST")), 1)

    def test_callback_with_wrong_state_is_refused(self):
        self.login_as(self.tutee)
        with self.client.session_transaction() as flask_session:
            flask_session["google_state"] = "abc"
        response = self.client.get("/calendar/callback?state=forged&code=x", follow_redirects=True)
        self.assertIn("was not started here", response.get_data(as_text=True))
        self.assertIsNone(self.run_db(db.get_google_token, self.tutee))
        self.mock_post.assert_not_called()

    def test_user_pressed_cancel_at_google(self):
        self.login_as(self.tutee)
        with self.client.session_transaction() as flask_session:
            flask_session["google_state"] = "abc"
        response = self.client.get("/calendar/callback?state=abc&error=access_denied", follow_redirects=True)
        self.assertIn("Google Calendar was not connected.", response.get_data(as_text=True))

    def test_disconnect_revokes_and_forgets(self):
        self.connect_user(self.tutor)
        self.login_as(self.tutor)
        self.client.post("/calendar/disconnect")
        self.assertEqual(self.mock_post.call_args.args[0], google_sync.REVOKE_URL)
        self.assertIsNone(self.run_db(db.get_google_token, self.tutor))

    def test_page_shows_connected(self):
        self.connect_user(self.tutor)
        self.login_as(self.tutor)
        html = self.client.get("/calendar").get_data(as_text=True)
        self.assertIn("Sync my sessions now", html)
        self.assertIn("Disconnect", html)


class SyncTests(GoogleTestCase):
    def setUp(self):
        super().setUp()
        self.connect_user(self.tutor)
        self.login_as(self.tutor)

    def book(self, **fields):
        data = {"tutee_id": str(self.tutee), "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00",
                **fields}
        return self.client.post("/sessions/new", data=data)

    def only_session_id(self):
        return self.run_db(db.get_sessions, tutor_id=self.tutor)[0]["id"]

    def test_booking_adds_an_event_for_the_connected_tutor_only(self):
        self.assertEqual(self.book().status_code, 302)
        posts = self.calls("POST")
        self.assertEqual(len(posts), 1)  # The tutee has not connected.
        body = posts[0].kwargs["json"]
        self.assertEqual(body["start"], {"dateTime": "2027-02-02T14:00:00", "timeZone": "Asia/Manila"})
        self.assertIn("Tutee: Ella Santos", body["description"])
        self.assertEqual(posts[0].kwargs["headers"]["Authorization"], "Bearer access-1")
        self.assertEqual(self.run_db(db.get_calendar_event, self.only_session_id(), self.tutor), "evt1")

    def test_both_connected_get_an_event(self):
        self.connect_user(self.tutee)
        self.book()
        self.assertEqual(len(self.calls("POST")), 2)

    def test_editing_updates_the_same_event(self):
        self.book()
        session_id = self.only_session_id()
        self.client.post(f"/sessions/{session_id}/edit", data={"date": "2027-02-02", "start_time": "14:00",
                                                               "end_time": "15:30", "status": "scheduled"})
        patches = self.calls("PATCH")
        self.assertEqual(len(patches), 1)
        self.assertTrue(patches[0].args[1].endswith("/events/evt1"))
        self.assertEqual(patches[0].kwargs["json"]["end"]["dateTime"], "2027-02-02T15:30:00")

    def test_event_deleted_in_google_is_added_again(self):
        self.book()
        session_id = self.only_session_id()
        self.mock_request.side_effect = [reply(404), reply(body={"id": "evt2"})]
        self.client.post(f"/sessions/{session_id}/complete")
        self.assertEqual(self.run_db(db.get_calendar_event, session_id, self.tutor), "evt2")

    def test_cancelling_removes_the_event(self):
        self.book()
        session_id = self.only_session_id()
        self.client.post(f"/sessions/{session_id}/cancel")
        self.assertEqual(len(self.calls("DELETE")), 1)
        self.assertIsNone(self.run_db(db.get_calendar_event, session_id, self.tutor))

    def test_deleting_removes_the_event(self):
        self.book()
        self.client.post(f"/sessions/{self.only_session_id()}/delete")
        self.assertEqual(len(self.calls("DELETE")), 1)

    def test_google_down_never_breaks_a_booking(self):
        self.mock_request.side_effect = requests.ConnectionError()
        with self.assertLogs("services.google_sync", level="WARNING"):
            response = self.book()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(self.run_db(db.get_sessions, tutor_id=self.tutor)), 1)  # Saved anyway.

    def test_google_error_status_never_breaks_a_booking(self):
        self.mock_request.return_value = reply(500)
        with self.assertLogs("services.google_sync", level="WARNING"):
            self.assertEqual(self.book().status_code, 302)

    def test_expired_access_token_is_refreshed(self):
        self.connect_user(self.tutor, expires_at=0)
        self.book()
        self.assertEqual(self.mock_post.call_args.kwargs["data"]["grant_type"], "refresh_token")
        self.assertEqual(self.calls("POST")[0].kwargs["headers"]["Authorization"], "Bearer new-access")
        self.assertEqual(self.run_db(db.get_google_token, self.tutor)["access_token"], "new-access")

    def test_revoked_access_disconnects_the_user(self):
        self.connect_user(self.tutor, expires_at=0)
        self.mock_post.return_value = reply(400, {"error": "invalid_grant"})
        self.assertEqual(self.book().status_code, 302)
        self.assertIsNone(self.run_db(db.get_google_token, self.tutor))
        self.mock_request.assert_not_called()

    def test_api_booking_syncs_too(self):
        response = self.client.post("/api/sessions", json={"tutee_id": self.tutee, "date": "2027-02-02",
                                                           "start_time": "14:00", "end_time": "15:00"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(self.calls("POST")), 1)

    def test_not_configured_means_no_calls(self):
        self.app.config.update(GOOGLE_CLIENT_ID="")
        self.book()
        self.mock_request.assert_not_called()

    def test_sessions_page_says_connected_and_hides_manual_buttons(self):
        self.book()
        html = self.client.get("/sessions").get_data(as_text=True)
        self.assertIn("Your Google Calendar is connected", html)
        self.assertNotIn("Add to Google Calendar", html)
