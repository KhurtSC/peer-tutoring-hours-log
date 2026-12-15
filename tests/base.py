"""Shared setup for tests that need the Flask app and a database.

Each test gets a brand-new empty SQLite file in a temporary folder, so tests
never touch the real database and never affect each other.
"""

import os
import tempfile

# app.py builds a module-level app the moment it is imported. Point that app at
# a throwaway file and turn auto-seeding off BEFORE importing it.
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(prefix="tutoring-tests-"), "import.db")
os.environ["AUTO_SEED"] = "0"
os.environ["SECRET_KEY"] = "test-only-secret"
# Blank (not missing) so a SEED_PASSWORD in someone's .env cannot leak into tests:
# load_dotenv() never overrides a variable that already exists.
os.environ["SEED_PASSWORD"] = ""

import unittest  # noqa: E402  (imports below must come after the environment setup)
from unittest.mock import patch  # noqa: E402

from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from services import db  # noqa: E402

TEST_PASSWORD = "Strong#Test2026"
# Hashing is deliberately slow, so hash the shared test password only once.
TEST_PASSWORD_HASH = generate_password_hash(TEST_PASSWORD)


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self._temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._temp_dir.cleanup)
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-only-secret",
            "DATABASE_PATH": os.path.join(self._temp_dir.name, "test.db"),
            "AUTO_SEED": False,
        })
        self.client = self.app.test_client()

        # Never call a real holiday service from tests; tests that need a
        # holiday set self.mock_is_holiday.return_value = True.
        patcher = patch("services.holidays.is_holiday", return_value=False)
        self.mock_is_holiday = patcher.start()
        self.addCleanup(patcher.stop)

        self.coordinator = self.make_user("coordinator", "Cora Lim")
        self.tutor = self.make_user("tutor", "Tomas Reyes")
        self.other_tutor = self.make_user("tutor", "Tina Cruz")
        self.tutee = self.make_user("tutee", "Ella Santos")
        self.other_tutee = self.make_user("tutee", "Ely Ramos")

    # ---- database helpers (run inside an app context so db uses the test file)

    def run_db(self, function, *args, **kwargs):
        with self.app.app_context():
            return function(*args, **kwargs)

    def make_user(self, role, full_name):
        username = full_name.lower().replace(" ", ".")  # "Cora Lim" -> "cora.lim"
        return self.run_db(db.add_user, {"username": username, "full_name": full_name,
                                         "email": username + "@test.example.com",
                                         "password_hash": TEST_PASSWORD_HASH, "role": role})

    def username_of(self, user_id):
        return self.run_db(db.get_user, user_id)["username"]

    def email_of(self, user_id):
        return self.run_db(db.get_user, user_id)["email"]

    def make_slot(self, tutor_id, subject="Math", day="tue", start_time="13:00", end_time="17:00"):
        return self.run_db(db.add_availability, {"tutor_id": tutor_id, "subject": subject, "day": day,
                                                 "start_time": start_time, "end_time": end_time})

    def make_request(self, tutee_id, subject="Math", date="2027-02-02",
                     start_time="14:00", end_time="15:00", status="pending"):
        return self.run_db(db.add_request, {"tutee_id": tutee_id, "subject": subject, "date": date,
                                            "start_time": start_time, "end_time": end_time,
                                            "status": status})

    def make_session(self, tutor_id, tutee_id, date="2027-02-02", start_time="14:00",
                     end_time="15:00", status="scheduled", request_id=None):
        return self.run_db(db.add_session, {"request_id": request_id, "tutor_id": tutor_id,
                                            "tutee_id": tutee_id, "date": date,
                                            "start_time": start_time, "end_time": end_time,
                                            "status": status})

    # ---- login helpers

    def login_as(self, user_id):
        """Log in without the slow password check (login itself is tested in test_auth)."""
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = user_id

    def assert_error(self, response, status_code):
        """Check the status code and the one error format: {"error": "..."}."""
        self.assertEqual(response.status_code, status_code, response.get_json())
        body = response.get_json()
        self.assertEqual(list(body.keys()), ["error"])
        self.assertTrue(body["error"])
