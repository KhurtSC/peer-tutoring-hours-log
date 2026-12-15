"""/api/pipeline/last-run and the pages Member 2 owns (/architecture)."""

import os
import unittest

from pipeline.run import run_pipeline
from tests.base import ApiTestCase


class PipelineApiTests(ApiTestCase):
    def test_no_run_yet(self):
        self.login_as(self.coordinator)
        response = self.client.get("/api/pipeline/last-run")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"run_id": None, "stages": []})

    def test_last_run_has_every_stage(self):
        # Write the rejected rows to the test's temp folder, not the real data/processed/.
        rejected_path = os.path.join(self._temp_dir.name, "rejected.csv")
        run_id = self.run_db(run_pipeline, rejected_path=rejected_path)
        self.login_as(self.coordinator)
        body = self.client.get("/api/pipeline/last-run").get_json()
        self.assertEqual(body["run_id"], run_id)
        self.assertEqual([stage["stage"] for stage in body["stages"]],
                         ["acquire", "validate", "clean", "process", "store", "serve"])
        for stage in body["stages"]:
            self.assertIn(stage["status"], ("done", "failed"))
            for key in ("records_in", "records_out", "errors", "duration_ms", "ran_at"):
                self.assertIn(key, stage)

    def test_only_coordinator(self):
        for user_id in (self.tutor, self.tutee):
            self.login_as(user_id)
            self.assert_error(self.client.get("/api/pipeline/last-run"), 403)


class Member2PagesTests(ApiTestCase):
    def test_architecture_page(self):
        response = self.client.get("/architecture")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        response.close()
        for text in ("Live", "Simulated", "Planned", "Inactive", "Nager.Date", "Not built"):
            self.assertIn(text, html)

    def test_home_page_sends_logged_out_users_to_login(self):
        # The placeholder became the dashboard (Member 3); logged out, it opens the login page.
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_unknown_page_is_html_not_json(self):
        response = self.client.get("/no-such-page")
        self.assertEqual(response.status_code, 404)
        self.assertIn("text/html", response.content_type)


if __name__ == "__main__":
    unittest.main()
