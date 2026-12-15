"""services/db.py: the functions Members 1 and 3 call, plus the table rules."""

import sqlite3
import unittest

from models.errors import ValidationError
from services import db
from tests.base import ApiTestCase


class DatabaseTests(ApiTestCase):
    def test_get_users_filters_by_role(self):
        self.assertEqual(len(self.run_db(db.get_users)), 5)
        tutors = self.run_db(db.get_users, "tutor")
        self.assertEqual({row["id"] for row in tutors}, {self.tutor, self.other_tutor})

    def test_rows_are_plain_dicts_with_contract_keys(self):
        row = self.run_db(db.get_users, "tutee")[0]
        self.assertIsInstance(row, dict)
        self.assertEqual(set(row), {"id", "username", "full_name", "email", "password_hash", "role"})

    def test_get_user_by_username_ignores_case_and_spaces(self):
        username = self.username_of(self.tutor)
        self.assertEqual(self.run_db(db.get_user_by_username, f" {username.upper()} ")["id"], self.tutor)
        self.assertIsNone(self.run_db(db.get_user_by_username, "nobody"))

    def test_username_must_be_unique(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.run_db(db.add_user, {"username": self.username_of(self.tutor), "full_name": "Dup",
                                      "email": "dup@example.com", "password_hash": "x", "role": "tutor"})

    def test_get_user_by_email_ignores_case_and_spaces(self):
        email = self.email_of(self.tutor)
        self.assertEqual(self.run_db(db.get_user_by_email, "  " + email.upper())["id"], self.tutor)

    def test_add_request_defaults_to_pending(self):
        request_id = self.run_db(db.add_request, {"tutee_id": self.tutee, "subject": "Math",
                                                  "date": "2027-02-02", "start_time": "09:00",
                                                  "end_time": "10:00"})
        self.assertEqual(self.run_db(db.get_request, request_id)["status"], "pending")

    def test_get_requests_filters_by_status(self):
        self.make_request(self.tutee, status="pending")
        self.make_request(self.tutee, status="cancelled")
        self.assertEqual(len(self.run_db(db.get_requests)), 2)
        self.assertEqual(len(self.run_db(db.get_requests, "cancelled")), 1)

    def test_update_request_status(self):
        request_id = self.make_request(self.tutee)
        self.assertTrue(self.run_db(db.update_request_status, request_id, "matched"))
        self.assertEqual(self.run_db(db.get_request, request_id)["status"], "matched")

    def test_update_request_status_rejects_unknown_status(self):
        request_id = self.make_request(self.tutee)
        with self.assertRaises(ValidationError):
            self.run_db(db.update_request_status, request_id, "done")

    def test_update_missing_row_returns_false(self):
        self.assertFalse(self.run_db(db.update_request_status, 9999, "matched"))

    def test_get_sessions_filters(self):
        self.make_session(self.tutor, self.tutee, status="completed")
        self.make_session(self.other_tutor, self.tutee, date="2027-02-03")
        self.assertEqual(len(self.run_db(db.get_sessions, tutor_id=self.tutor)), 1)
        self.assertEqual(len(self.run_db(db.get_sessions, status="scheduled")), 1)
        self.assertEqual(len(self.run_db(db.get_sessions, tutor_id=self.tutor, status="scheduled")), 0)

    def test_get_last_run_empty(self):
        self.assertEqual(self.run_db(db.get_last_run), [])

    def test_get_last_run_returns_only_the_latest_run(self):
        for run_id in ("run-1", "run-2"):
            for stage in ("acquire", "validate"):
                self.run_db(db.add_pipeline_run, {"run_id": run_id, "stage": stage, "status": "done",
                                                  "records_in": 1, "records_out": 1, "errors": 0,
                                                  "duration_ms": 1.5, "ran_at": "2026-12-15T10:00:00"})
        last = self.run_db(db.get_last_run)
        self.assertEqual([row["run_id"] for row in last], ["run-2", "run-2"])
        self.assertEqual([row["stage"] for row in last], ["acquire", "validate"])

    def test_foreign_keys_are_enforced(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.make_slot(9999)

    def test_end_time_must_be_after_start_time(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.make_slot(self.tutor, start_time="13:00", end_time="13:00")

    def test_unknown_status_is_blocked_by_the_table(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.make_session(self.tutor, self.tutee, status="done")

    def test_deleting_a_user_deletes_their_records(self):
        self.make_slot(self.tutor)
        self.make_session(self.tutor, self.tutee)
        self.run_db(db.delete_user, self.tutor)
        self.assertEqual(self.run_db(db.get_availability, self.tutor), [])
        self.assertEqual(self.run_db(db.get_sessions, tutor_id=self.tutor), [])

    def test_count_rows_rejects_unknown_table(self):
        with self.assertRaises(ValueError):
            self.run_db(db.count_rows, "users; DROP TABLE users")


if __name__ == "__main__":
    unittest.main()
