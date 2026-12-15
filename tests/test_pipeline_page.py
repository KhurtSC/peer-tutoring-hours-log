"""The Pipeline page (/pipeline in pages.py)."""

import io
import os

from services import db
from tests.base import ApiTestCase

GOOD_ROW = "2027-02-02,14:00,15:00"


class PipelinePageTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.app.config["REJECTED_PATH"] = os.path.join(self._temp_dir.name, "rejected.csv")
        self.make_slot(self.tutor)
        self.login_as(self.coordinator)

    def upload(self, text):
        data = {"csv_file": (io.BytesIO(text.encode("utf-8")), "requests.csv")}
        return self.client.post("/pipeline", data=data, content_type="multipart/form-data")

    def page(self):
        response = self.client.get("/pipeline")
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def test_page_before_any_run(self):
        html = self.page()
        self.assertIn("flowchart LR", html)  # the diagram, read from docs/pipeline.md
        self.assertIn("The pipeline has not run yet.", html)

    def test_upload_runs_and_shows_stages_and_reasons(self):
        email = self.email_of(self.tutee)
        text = (f"tutee_email,subject,date,start_time,end_time\n"
                f"{email},Math,{GOOD_ROW}\nghost@example.com,Math,{GOOD_ROW}\n")
        response = self.upload(text)
        self.assertEqual(response.status_code, 302)
        html = self.page()
        for stage in ("Acquire", "Validate", "Clean", "Process", "Store", "Serve"):
            self.assertIn(stage, html)
        self.assertIn("No tutee has the email ghost@example.com.", html)

    def test_sample_run_without_saved_reasons(self):
        # Like the seed's sample run: the log counts rejected rows, but rejected.csv has none.
        self.run_db(db.add_pipeline_run, {"run_id": "seed-sample", "stage": "validate", "status": "done",
                                          "records_in": 27, "records_out": 22, "errors": 5,
                                          "duration_ms": 1.0, "ran_at": "2026-12-01T09:00:00"})
        html = self.page()
        self.assertIn("The reasons for this run were not saved", html)
        self.assertNotIn("No rows were rejected", html)

    def test_wrong_columns_show_where_it_stopped(self):
        self.upload("name,subject\nAna,Math\n")
        self.assertIn("The run stopped at the acquire stage.", self.page())

    def test_file_that_is_not_text(self):
        data = {"csv_file": (io.BytesIO(b"\xff\xfe\x00bad"), "requests.csv")}
        response = self.client.post("/pipeline", data=data, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 200)
        self.assertIn("UTF-8", response.get_data(as_text=True))

    def test_only_coordinators(self):
        self.login_as(self.tutor)
        self.assertEqual(self.client.get("/pipeline").status_code, 403)
        with self.client.session_transaction() as flask_session:
            flask_session.clear()
        # Logged out: a page sends the browser to the login page instead of a 401.
        response = self.client.get("/pipeline")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])
