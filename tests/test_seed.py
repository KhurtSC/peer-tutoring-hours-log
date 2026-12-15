"""scripts/seed.py: enough data, no double-booking, and safe to run twice."""

import unittest

from models.constants import REQUEST_STATUSES, ROLES, SESSION_STATUSES
from scripts.seed import DEMO_PASSWORD, seed
from services import db
from services.matching import overlaps
from tests.base import ApiTestCase

TABLES = ("users", "availability", "requests", "sessions", "pipeline_runs")


class SeedTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.first_run = self.run_db(seed, verbose=False)

    def counts(self):
        return {table: self.run_db(db.count_rows, table) for table in TABLES}

    def test_at_least_20_users_per_role(self):
        for role in ROLES:
            self.assertGreaterEqual(len(self.run_db(db.get_users, role)), 20, role)

    def test_at_least_20_rows_per_main_table(self):
        counts = self.counts()
        for table in ("availability", "requests", "sessions"):
            self.assertGreaterEqual(counts[table], 20, table)
        self.assertGreater(counts["pipeline_runs"], 0)

    def test_running_twice_adds_nothing(self):
        before = self.counts()
        second_run = self.run_db(seed, verbose=False)
        self.assertEqual(self.counts(), before)
        self.assertEqual(set(second_run.values()), {0})

    def test_no_double_booking(self):
        active = [s for s in self.run_db(db.get_sessions) if s["status"] != "cancelled"]
        for index, first in enumerate(active):
            for second in active[index + 1:]:
                shares_person = (first["tutor_id"] == second["tutor_id"]
                                 or first["tutee_id"] == second["tutee_id"])
                self.assertFalse(shares_person and overlaps(first, second), (first, second))

    def test_every_status_appears(self):
        request_statuses = {row["status"] for row in self.run_db(db.get_requests)}
        session_statuses = {row["status"] for row in self.run_db(db.get_sessions)}
        self.assertEqual(request_statuses, set(REQUEST_STATUSES))
        self.assertEqual(session_statuses, set(SESSION_STATUSES))

    def test_demo_logins_work(self):
        for role in ROLES:
            response = self.client.post("/api/login", json={"email": f"{role}1@example.com",
                                                            "password": DEMO_PASSWORD})
            self.assertEqual(response.status_code, 200, role)

    def test_only_made_up_emails(self):
        emails = [row["email"] for row in self.run_db(db.get_users)]
        seeded = [email for email in emails if not email.endswith("@test.example.com")]
        self.assertTrue(all(email.endswith("@example.com") for email in seeded))


if __name__ == "__main__":
    unittest.main()
