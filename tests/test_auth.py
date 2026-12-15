"""Login by username, logout, lockout after failed logins, and the 401/403 checks."""

import unittest
from unittest.mock import patch

from auth import SESSION_LIFETIME
from models.constants import MAX_FAILED_LOGINS
from services import db
from tests.base import TEST_PASSWORD, ApiTestCase


class LoginTests(ApiTestCase):
    def login(self, username, password):
        return self.client.post("/api/login", json={"username": username, "password": password})

    def test_login_success_returns_user_without_hash(self):
        response = self.login(self.username_of(self.coordinator), TEST_PASSWORD)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["user"]["role"], "coordinator")
        self.assertEqual(body["user"]["username"], "cora.lim")
        self.assertEqual(body["dashboard"], "Coordinator Dashboard")
        self.assertNotIn("password_hash", body["user"])
        # The login cookie now works for a coordinator-only endpoint.
        self.assertEqual(self.client.get("/api/users").status_code, 200)

    def test_login_username_is_not_case_sensitive(self):
        response = self.login("  " + self.username_of(self.tutor).upper() + " ", TEST_PASSWORD)
        self.assertEqual(response.status_code, 200)

    def test_email_cannot_be_used_to_log_in(self):
        self.assert_error(self.login(self.email_of(self.tutor), TEST_PASSWORD), 401)
        response = self.client.post("/api/login", json={"email": self.email_of(self.tutor),
                                                        "password": TEST_PASSWORD})
        self.assert_error(response, 400)

    def test_wrong_password_is_401(self):
        self.assert_error(self.login(self.username_of(self.tutor), "Wrong#Pass2026"), 401)

    def test_password_is_case_sensitive(self):
        self.assert_error(self.login(self.username_of(self.tutor), TEST_PASSWORD.lower()), 401)

    def test_unknown_username_gets_the_same_message(self):
        wrong_password = self.login(self.username_of(self.tutor), "Wrong#Pass2026").get_json()
        unknown_user = self.login("nobody", TEST_PASSWORD).get_json()
        self.assertEqual(wrong_password, unknown_user)

    def test_unknown_username_still_checks_a_hash(self):
        # Equal work for unknown and known usernames, so timing reveals nothing.
        with patch("auth.check_password_hash", return_value=False) as fake_check:
            self.login("nobody", TEST_PASSWORD)
        fake_check.assert_called_once()

    def test_missing_fields_is_400(self):
        self.assert_error(self.client.post("/api/login", json={"username": "cora.lim"}), 400)
        self.assert_error(self.client.post("/api/login", json={"username": "  ", "password": "x"}), 400)
        self.assert_error(self.client.post("/api/login", json={}), 400)

    def test_login_starts_an_expiring_session(self):
        self.login(self.username_of(self.tutee), TEST_PASSWORD)
        with self.client.session_transaction() as flask_session:
            self.assertTrue(flask_session.permanent)
        self.assertEqual(self.app.config["PERMANENT_SESSION_LIFETIME"], SESSION_LIFETIME)
        self.assertTrue(self.app.config["SESSION_COOKIE_HTTPONLY"])

    def test_logout_ends_the_session(self):
        self.login_as(self.coordinator)
        self.assertEqual(self.client.post("/api/logout").status_code, 200)
        self.assert_error(self.client.get("/api/users"), 401)

    def test_logout_without_login_is_fine(self):
        self.assertEqual(self.client.post("/api/logout").status_code, 200)

    def test_deleted_user_is_logged_out(self):
        self.login_as(self.tutee)
        self.run_db(db.delete_user, self.tutee)
        self.assert_error(self.client.get("/api/requests"), 401)


class LockoutTests(ApiTestCase):
    def fail_logins(self, username, times):
        for _ in range(times):
            self.client.post("/api/login", json={"username": username, "password": "Wrong#Pass2026"})

    def test_locked_after_too_many_failures(self):
        username = self.username_of(self.tutor)
        self.fail_logins(username, MAX_FAILED_LOGINS)
        # Even the right password is refused while locked.
        response = self.client.post("/api/login", json={"username": username, "password": TEST_PASSWORD})
        self.assert_error(response, 429)
        self.assertIn("Too many failed logins", response.get_json()["error"])

    def test_one_failure_below_the_limit_still_logs_in(self):
        # Boundary: MAX - 1 failures is still allowed.
        username = self.username_of(self.tutor)
        self.fail_logins(username, MAX_FAILED_LOGINS - 1)
        response = self.client.post("/api/login", json={"username": username, "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)

    def test_success_resets_the_count(self):
        username = self.username_of(self.tutor)
        self.fail_logins(username, MAX_FAILED_LOGINS - 1)
        self.client.post("/api/login", json={"username": username, "password": TEST_PASSWORD})
        self.fail_logins(username, MAX_FAILED_LOGINS - 1)
        response = self.client.post("/api/login", json={"username": username, "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)

    def test_lockout_only_affects_that_username(self):
        self.fail_logins(self.username_of(self.tutor), MAX_FAILED_LOGINS)
        response = self.client.post("/api/login", json={"username": self.username_of(self.tutee),
                                                        "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)

    def test_lockout_ends_after_the_waiting_time(self):
        username = self.username_of(self.tutor)
        with patch("auth.time.monotonic", return_value=1000.0):
            self.fail_logins(username, MAX_FAILED_LOGINS)
        with patch("auth.time.monotonic", return_value=1000.0 + 15 * 60 + 1):
            response = self.client.post("/api/login", json={"username": username, "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)


class AccessTests(ApiTestCase):
    def test_every_protected_endpoint_needs_login(self):
        for url in ("/api/users", "/api/availability", "/api/requests", "/api/sessions",
                    "/api/pipeline/last-run", "/api/requests/1/matches"):
            with self.subTest(url=url):
                self.assert_error(self.client.get(url), 401)

    def test_wrong_role_is_403(self):
        cases = [
            (self.tutor, "get", "/api/users"),
            (self.tutee, "get", "/api/pipeline/last-run"),
            (self.tutee, "post", "/api/availability"),
            (self.coordinator, "post", "/api/availability"),
            (self.tutor, "post", "/api/requests"),
            (self.coordinator, "post", "/api/requests"),
            (self.tutee, "post", "/api/sessions"),
            (self.coordinator, "post", "/api/sessions"),
            (self.tutor, "get", "/api/requests/1/matches"),
        ]
        for user_id, method, url in cases:
            with self.subTest(user=user_id, url=url):
                self.login_as(user_id)
                self.assert_error(getattr(self.client, method)(url, json={}), 403)


if __name__ == "__main__":
    unittest.main()
