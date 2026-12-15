"""Login, logout and the 401/403 access checks."""

import unittest

from services import db
from tests.base import TEST_PASSWORD, ApiTestCase


class LoginTests(ApiTestCase):
    def login(self, email, password):
        return self.client.post("/api/login", json={"email": email, "password": password})

    def test_login_success_returns_user_without_hash(self):
        response = self.login(self.email_of(self.coordinator), TEST_PASSWORD)
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["user"]["role"], "coordinator")
        self.assertEqual(body["dashboard"], "Coordinator Dashboard")
        self.assertNotIn("password_hash", body["user"])
        # The login cookie now works for a coordinator-only endpoint.
        self.assertEqual(self.client.get("/api/users").status_code, 200)

    def test_login_email_is_not_case_sensitive(self):
        response = self.login(self.email_of(self.tutor).upper(), TEST_PASSWORD)
        self.assertEqual(response.status_code, 200)

    def test_wrong_password_is_401(self):
        self.assert_error(self.login(self.email_of(self.tutor), "wrong-password"), 401)

    def test_unknown_email_gets_the_same_message(self):
        wrong_password = self.login(self.email_of(self.tutor), "wrong-password").get_json()
        unknown_email = self.login("nobody@example.com", TEST_PASSWORD).get_json()
        self.assertEqual(wrong_password, unknown_email)

    def test_missing_fields_is_400(self):
        self.assert_error(self.client.post("/api/login", json={"email": "a@example.com"}), 400)
        self.assert_error(self.client.post("/api/login", json={}), 400)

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
