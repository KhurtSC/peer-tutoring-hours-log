"""Every custom exception: its status code, and that the API turns it into {"error": ...}."""

import unittest

from models.errors import (
    AppError, ConflictError, NotFoundError, PermissionDeniedError, ScheduleConflictError,
    ValidationError,
)
from tests.base import ApiTestCase  # Must come before importing app (it sets the test settings).

from app import MAX_REQUEST_BYTES  # noqa: E402


class ExceptionClassTests(unittest.TestCase):
    def test_status_codes(self):
        self.assertEqual(ValidationError.status_code, 400)
        self.assertEqual(PermissionDeniedError.status_code, 403)
        self.assertEqual(NotFoundError.status_code, 404)
        self.assertEqual(ConflictError.status_code, 409)
        self.assertEqual(ScheduleConflictError.status_code, 409)

    def test_all_inherit_from_app_error(self):
        for error_class in (ValidationError, PermissionDeniedError, NotFoundError,
                            ConflictError, ScheduleConflictError):
            self.assertTrue(issubclass(error_class, AppError))

    def test_schedule_conflict_is_a_conflict(self):
        # Inherited status code: ScheduleConflictError does not set its own.
        self.assertTrue(issubclass(ScheduleConflictError, ConflictError))
        self.assertNotIn("status_code", ScheduleConflictError.__dict__)

    def test_message_is_kept(self):
        error = ValidationError("date is required.")
        self.assertEqual(error.message, "date is required.")
        self.assertEqual(str(error), "date is required.")

    def test_default_message(self):
        self.assertEqual(AppError().message, "Something went wrong.")

    def test_can_be_raised_and_caught_as_base_class(self):
        with self.assertRaises(AppError):
            raise NotFoundError("missing")


class ErrorFormatTests(ApiTestCase):
    def test_validation_error_is_400(self):
        self.login_as(self.coordinator)
        self.assert_error(self.client.post("/api/users", json={"email": "bad"}), 400)

    def test_body_that_is_not_json_is_400(self):
        self.login_as(self.coordinator)
        response = self.client.post("/api/users", data="not json", content_type="text/plain")
        self.assert_error(response, 400)

    def test_not_logged_in_is_401(self):
        self.assert_error(self.client.get("/api/users"), 401)

    def test_permission_denied_is_403(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.get("/api/users"), 403)

    def test_not_found_is_404(self):
        self.login_as(self.coordinator)
        self.assert_error(self.client.get("/api/users/9999"), 404)

    def test_conflict_is_409(self):
        self.login_as(self.coordinator)
        response = self.client.post("/api/users", json={
            "username": "copy.cat", "full_name": "Copy Cat", "email": self.email_of(self.tutor),
            "password": "Strong#Pass2026", "role": "tutor"})
        self.assert_error(response, 409)

    def test_schedule_conflict_is_409(self):
        self.make_session(self.tutor, self.tutee)
        self.login_as(self.tutor)
        response = self.client.post("/api/sessions", json={
            "tutee_id": self.other_tutee, "date": "2027-02-02",
            "start_time": "14:30", "end_time": "15:30"})
        self.assert_error(response, 409)

    def test_too_large_body_is_413_json(self):
        self.assertEqual(self.app.config["MAX_CONTENT_LENGTH"], MAX_REQUEST_BYTES)
        too_big = "x" * (MAX_REQUEST_BYTES + 1)
        response = self.client.post("/api/login", data=too_big, content_type="application/json")
        self.assert_error(response, 413)

    def test_body_at_the_limit_is_read(self):
        # Boundary: exactly the limit is accepted (and then fails validation, 400).
        at_limit = "x" * MAX_REQUEST_BYTES
        response = self.client.post("/api/login", data=at_limit, content_type="application/json")
        self.assert_error(response, 400)

    def test_unknown_api_url_is_404_json(self):
        self.assert_error(self.client.get("/api/does-not-exist"), 404)

    def test_wrong_method_is_405_json(self):
        self.assert_error(self.client.get("/api/login"), 405)

    def test_unexpected_error_is_500_without_details(self):
        def broken_view():
            raise RuntimeError("secret internal detail")
        self.app.add_url_rule("/api/test-broken", "test_broken", broken_view)

        with self.assertLogs(self.app.logger, level="ERROR"):  # The bug is logged for us...
            response = self.client.get("/api/test-broken")
        self.assert_error(response, 500)
        self.assertNotIn("secret internal detail", response.get_data(as_text=True))  # ...not shown.


if __name__ == "__main__":
    unittest.main()
