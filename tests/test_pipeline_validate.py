"""Validation of request and availability rows (pipeline/validate.py)."""

import csv
import os
import unittest

from models.errors import ValidationError
from pipeline.validate import clean_day, validate_availability, validate_csv_request

CSV_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "raw", "requests.csv")
# The seed's tutees are tutee1..tutee20@example.com; the ids here are made up.
TUTEE_IDS = {f"tutee{n}@example.com": n for n in range(1, 21)}


def csv_row(**changes):
    row = {"tutee_email": "tutee1@example.com", "subject": "Math", "date": "2027-02-02",
           "start_time": "14:00", "end_time": "15:00"}
    row.update(changes)
    return row


class CsvRequestTests(unittest.TestCase):
    def test_valid_row_gets_tutee_id_and_pending_status(self):
        cleaned = validate_csv_request(csv_row(tutee_email=" Tutee1@Example.com "), TUTEE_IDS)
        self.assertEqual(cleaned["tutee_id"], 1)
        self.assertEqual(cleaned["status"], "pending")
        self.assertNotIn("tutee_email", cleaned)

    def test_status_in_file_is_ignored(self):
        cleaned = validate_csv_request(csv_row(status="matched"), TUTEE_IDS)
        self.assertEqual(cleaned["status"], "pending")

    def test_formats_are_fixed(self):
        cleaned = validate_csv_request(csv_row(subject=" physics ", start_time="9:00",
                                               end_time="10:30"), TUTEE_IDS)
        self.assertEqual((cleaned["subject"], cleaned["start_time"]), ("Physics", "09:00"))

    def test_unknown_tutee(self):
        with self.assertRaisesRegex(ValidationError, "No tutee has the email ghost@example.com"):
            validate_csv_request(csv_row(tutee_email="ghost@example.com"), TUTEE_IDS)

    def test_missing_email(self):
        with self.assertRaisesRegex(ValidationError, "tutee_email is required"):
            validate_csv_request(csv_row(tutee_email=""), TUTEE_IDS)

    def test_one_minute_session_is_allowed(self):
        cleaned = validate_csv_request(csv_row(start_time="14:00", end_time="14:01"), TUTEE_IDS)
        self.assertEqual(cleaned["end_time"], "14:01")

    def test_end_equal_to_start_is_rejected(self):
        with self.assertRaisesRegex(ValidationError, "end_time must be after start_time"):
            validate_csv_request(csv_row(start_time="14:00", end_time="14:00"), TUTEE_IDS)

    def test_leap_day(self):
        self.assertEqual(validate_csv_request(csv_row(date="2028-02-29"), TUTEE_IDS)["date"],
                         "2028-02-29")
        with self.assertRaisesRegex(ValidationError, "real date"):
            validate_csv_request(csv_row(date="2027-02-29"), TUTEE_IDS)


class SampleCsvTests(unittest.TestCase):
    """data/raw/requests.csv has 22 good rows and 5 bad ones on lines 24-28."""

    def setUp(self):
        self.valid = []
        self.reasons = {}
        with open(CSV_PATH, newline="", encoding="utf-8") as csv_file:
            for line, row in enumerate(csv.DictReader(csv_file), start=2):
                try:
                    self.valid.append(validate_csv_request(row, TUTEE_IDS))
                except ValidationError as error:
                    self.reasons[line] = error.message

    def test_good_rows_pass(self):
        self.assertEqual(len(self.valid), 22)

    def test_each_bad_row_has_its_reason(self):
        expected = {24: "subject is required", 25: "real date", 26: "end_time must be after",
                    27: "No tutee has the email", 28: "start_time must be a 24-hour time"}
        self.assertEqual(sorted(self.reasons), sorted(expected))
        for line, words in expected.items():
            self.assertIn(words, self.reasons[line])


class DayTests(unittest.TestCase):
    def test_short_and_full_names(self):
        for text in ("mon", "Mon", " MONDAY ", "monday"):
            self.assertEqual(clean_day(text), "mon")
        self.assertEqual(clean_day("Sunday"), "sun")

    def test_words_that_only_start_like_a_day_are_rejected(self):
        for text in ("monkey", "tues", "", None):
            with self.assertRaises(ValidationError):
                clean_day(text)

    def test_availability_uses_clean_day(self):
        cleaned = validate_availability({"tutor_id": 2, "subject": "math", "day": "Friday",
                                         "start_time": "13:00", "end_time": "17:00"})
        self.assertEqual((cleaned["day"], cleaned["subject"]), ("fri", "Math"))


if __name__ == "__main__":
    unittest.main()
