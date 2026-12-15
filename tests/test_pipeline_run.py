"""The pipeline stages (pipeline/stages.py) and full runs (pipeline/run.py)."""

import csv
import os

from models.errors import ValidationError
from pipeline.run import run_pipeline
from pipeline.stages import Acquire, Clean, Process, Stage, Validate
from services import db
from tests.base import ApiTestCase

HEADER = "tutee_email,subject,date,start_time,end_time"


class PipelineTestCase(ApiTestCase):
    """The tutor teaches Math on Tuesdays 13:00-17:00; 2027-02-02 is a Tuesday."""

    def setUp(self):
        super().setUp()
        self.make_slot(self.tutor)
        self.email = self.email_of(self.tutee)
        self.rejected_path = os.path.join(self._temp_dir.name, "rejected.csv")

    def write_csv(self, *lines):
        path = os.path.join(self._temp_dir.name, "requests.csv")
        with open(path, "w", encoding="utf-8") as csv_file:
            csv_file.write("\n".join((HEADER,) + lines) + "\n")
        return path

    def run_csv(self, *lines):
        self.run_db(run_pipeline, self.write_csv(*lines), rejected_path=self.rejected_path)
        return {row["stage"]: row for row in self.run_db(db.get_last_run)}

    def rejections(self):
        with open(self.rejected_path, newline="", encoding="utf-8") as report:
            return list(csv.DictReader(report))

    def record(self, line=2, **changes):
        row = {"tutee_email": self.email, "subject": "Math", "date": "2027-02-02",
               "start_time": "14:00", "end_time": "15:00"}
        row.update(changes)
        return {"line": line, "row": row}


class StageTests(PipelineTestCase):
    def test_base_stage_must_be_overridden(self):
        with self.assertRaises(NotImplementedError):
            Stage([]).run([])

    def test_acquire_numbers_csv_lines_from_2(self):
        path = self.write_csv(f"{self.email},Math,2027-02-02,14:00,15:00")
        records = Acquire([], csv_path=path).run([])
        self.assertEqual([r["line"] for r in records], [2])

    def test_acquire_header_only_gives_no_records(self):
        self.assertEqual(Acquire([], csv_path=self.write_csv()).run([]), [])

    def test_acquire_reads_uploaded_text(self):
        records = Acquire([], csv_text=f"{HEADER}\n{self.email},Math,2027-02-02,14:00,15:00\n").run([])
        self.assertEqual(records[0]["row"]["tutee_email"], self.email)

    def test_acquire_missing_columns_raises(self):
        with self.assertRaisesRegex(ValidationError, "missing the columns: end_time, start_time"):
            Acquire([], csv_text="tutee_email,subject,date\n").run([])

    def test_acquire_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            Acquire([], csv_path="no-such-file.csv").run([])

    def test_validate_keeps_good_rows_and_rejects_bad_ones(self):
        rejected = []
        good, bad = self.record(2), self.record(3, subject="")
        valid = self.run_db(Validate(rejected).run, [good, bad])
        self.assertEqual([r["line"] for r in valid], [2])
        self.assertEqual(valid[0]["request"]["tutee_id"], self.tutee)
        self.assertEqual([(r["line"], r["reason"]) for r in rejected], [(3, "subject is required.")])

    def test_validate_rejects_holidays(self):
        self.mock_is_holiday.return_value = True
        rejected = []
        self.assertEqual(self.run_db(Validate(rejected).run, [self.record()]), [])
        self.assertIn("Philippine holiday", rejected[0]["reason"])

    def test_validate_with_no_rows(self):
        self.assertEqual(self.run_db(Validate([]).run, []), [])

    def test_clean_ignores_cancelled_requests(self):
        self.make_request(self.tutee, status="cancelled")
        valid = self.run_db(Validate([]).run, [self.record()])
        self.assertEqual(len(self.run_db(Clean([]).run, valid)), 1)

    def test_process_sets_pending_or_unmatched(self):
        valid = self.run_db(Validate([]).run, [self.record(2), self.record(3, subject="English")])
        processed = self.run_db(Process([]).run, valid)
        self.assertEqual([r["request"]["status"] for r in processed], ["pending", "unmatched"])


class FullRunTests(PipelineTestCase):
    def test_valid_row_reaches_the_database(self):
        stages = self.run_csv(f"{self.email},math,2027-02-02,14:00,15:00")
        self.assertEqual(list(stages), ["acquire", "validate", "clean", "process", "store", "serve"])
        self.assertTrue(all(s["status"] == "done" for s in stages.values()))
        saved = self.run_db(db.get_requests, tutee_id=self.tutee)
        self.assertEqual([(r["subject"], r["status"]) for r in saved], [("Math", "pending")])

    def test_counts_and_reasons_for_bad_rows(self):
        stages = self.run_csv(f"{self.email},Math,2027-02-02,14:00,15:00",
                              f"{self.email},Math,2027-02-30,14:00,15:00",
                              "ghost@example.com,Math,2027-02-02,14:00,15:00")
        self.assertEqual((stages["acquire"]["records_in"], stages["acquire"]["records_out"]), (3, 3))
        self.assertEqual((stages["validate"]["records_out"], stages["validate"]["errors"]), (1, 2))
        self.assertEqual(stages["store"]["records_out"], 1)
        reasons = {int(r["line"]): r["reason"] for r in self.rejections()}
        self.assertIn("real date", reasons[3])
        self.assertIn("No tutee has the email ghost@example.com", reasons[4])

    def test_running_twice_does_not_save_twice(self):
        line = f"{self.email},Math,2027-02-02,14:00,15:00"
        self.run_csv(line)
        stages = self.run_csv(line)
        self.assertEqual((stages["clean"]["errors"], stages["store"]["records_out"]), (1, 0))
        self.assertEqual(len(self.run_db(db.get_requests, tutee_id=self.tutee)), 1)
        self.assertIn("Duplicate", self.rejections()[0]["reason"])

    def test_header_only_file(self):
        stages = self.run_csv()
        self.assertTrue(all(s["status"] == "done" and s["records_out"] == 0
                            for s in stages.values()))
        self.assertEqual(self.rejections(), [])

    def test_missing_file_fails_at_acquire_and_stops(self):
        self.run_db(run_pipeline, "no-such-file.csv", rejected_path=self.rejected_path)
        stages = self.run_db(db.get_last_run)
        self.assertEqual([(s["stage"], s["status"]) for s in stages], [("acquire", "failed")])

    def test_uploaded_csv_text(self):
        text = f"{HEADER}\n{self.email},Math,2027-02-02,14:00,15:00\n{self.email},Cooking,2027-02-02,14:00,15:00\n"
        self.run_db(run_pipeline, csv_text=text, rejected_path=self.rejected_path)
        self.assertEqual(len(self.run_db(db.get_requests, tutee_id=self.tutee)), 1)
        self.assertEqual([r["line"] for r in self.rejections()], ["3"])

    def test_missing_columns_fail_at_acquire(self):
        self.run_db(run_pipeline, csv_text="email,subject\nx@example.com,Math\n",
                    rejected_path=self.rejected_path)
        stages = self.run_db(db.get_last_run)
        self.assertEqual([(s["stage"], s["status"]) for s in stages], [("acquire", "failed")])
