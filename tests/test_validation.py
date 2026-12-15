"""Validation of users and sessions (services/validation.py) and the
request/availability validators the API reuses (pipeline/validate.py)."""

import unittest

from models.errors import ValidationError
from pipeline.validate import validate_availability, validate_request
from services.validation import (
    clean_date, clean_id, clean_time, validate_password, validate_session, validate_user,
    validate_username,
)


def user_data(**changes):
    data = {"username": "ana.cruz", "full_name": "Ana Cruz", "email": "Ana@Example.com",
            "password": "Strong#Pass2026", "role": "tutee"}
    data.update(changes)
    return data


def session_data(**changes):
    data = {"tutee_id": 3, "date": "2027-02-02", "start_time": "13:00", "end_time": "14:00"}
    data.update(changes)
    return data


class HelperTests(unittest.TestCase):
    def test_clean_time_pads_hours(self):
        self.assertEqual(clean_time("9:05", "start_time"), "09:05")

    def test_clean_time_rejects_bad_format(self):
        for value in ("9am", "25:00", "", None, "12:60"):
            with self.assertRaises(ValidationError):
                clean_time(value, "start_time")

    def test_clean_date_rejects_impossible_day(self):
        with self.assertRaises(ValidationError):
            clean_date("2027-02-30")

    def test_clean_date_accepts_leap_day(self):
        self.assertEqual(clean_date("2028-02-29"), "2028-02-29")

    def test_clean_id(self):
        self.assertEqual(clean_id("7", "tutee_id"), 7)
        for value in (0, -1, "abc", None, True):
            with self.assertRaises(ValidationError):
                clean_id(value, "tutee_id")


class UserValidationTests(unittest.TestCase):
    def test_valid_user_is_cleaned(self):
        cleaned = validate_user(user_data(full_name="  Ana Cruz  ", username=" Ana.Cruz "))
        self.assertEqual(cleaned["username"], "ana.cruz")
        self.assertEqual(cleaned["email"], "ana@example.com")
        self.assertEqual(cleaned["full_name"], "Ana Cruz")

    def test_bad_email(self):
        with self.assertRaises(ValidationError):
            validate_user(user_data(email="not-an-email"))

    def test_unknown_role(self):
        with self.assertRaises(ValidationError):
            validate_user(user_data(role="admin"))

    def test_missing_username(self):
        with self.assertRaises(ValidationError):
            validate_user(user_data(username=None))

    def test_weak_password_is_refused(self):
        with self.assertRaises(ValidationError):
            validate_user(user_data(password="longenough"))

    def test_password_optional_when_editing(self):
        data = user_data()
        del data["password"]
        self.assertNotIn("password", validate_user(data, password_required=False))
        with self.assertRaises(ValidationError):
            validate_user(data, password_required=True)

    def test_name_too_short(self):
        with self.assertRaises(ValidationError):
            validate_user(user_data(full_name="A"))


class UsernameTests(unittest.TestCase):
    def test_valid_usernames(self):
        for username in ("tutor7", "ana.cruz", "j_dela-cruz", "abc"):
            self.assertEqual(validate_username(username), username)

    def test_length_boundaries(self):
        self.assertEqual(validate_username("a" * 30), "a" * 30)  # 30 is the maximum
        for username in ("ab", "a" * 31):                          # 2 and 31 are out
            with self.assertRaises(ValidationError):
                validate_username(username)

    def test_invalid_usernames(self):
        for username in ("7tutor", "ana cruz", "ana@cruz", "", None, 42):
            with self.subTest(username=username):
                with self.assertRaises(ValidationError):
                    validate_username(username)


class PasswordTests(unittest.TestCase):
    def test_strong_password(self):
        self.assertEqual(validate_password("Strong#Pass2026"), "Strong#Pass2026")

    def test_length_boundaries(self):
        self.assertEqual(validate_password("Abcdefgh#123"), "Abcdefgh#123")  # exactly 12
        with self.assertRaises(ValidationError):
            validate_password("Abcdefg#123")                                  # 11 is too short
        validate_password("Aa1#" + "x" * 124)                                 # exactly 128
        with self.assertRaises(ValidationError):
            validate_password("Aa1#" + "x" * 125)                             # 129 is too long

    def test_each_character_kind_is_required(self):
        cases = {"lowercase": "ABCDEFGH#1234", "uppercase": "abcdefgh#1234",
                 "digit": "Abcdefgh#xyzw", "symbol": "Abcdefgh12345"}
        for missing, password in cases.items():
            with self.subTest(missing=missing):
                with self.assertRaises(ValidationError) as caught:
                    validate_password(password)
                self.assertIn(missing, caught.exception.message)

    def test_common_password_is_refused(self):
        with self.assertRaises(ValidationError):
            validate_password("P@ssw0rd1234")

    def test_password_containing_username_is_refused(self):
        with self.assertRaises(ValidationError):
            validate_password("Tutor7#Secret2026", username="tutor7")

    def test_not_text_is_refused(self):
        with self.assertRaises(ValidationError):
            validate_password(123456789012)


class SessionValidationTests(unittest.TestCase):
    def test_valid_session(self):
        cleaned = validate_session(session_data(request_id=""))
        self.assertEqual(cleaned["status"], "scheduled")
        self.assertIsNone(cleaned["request_id"])

    def test_end_equal_to_start_boundary(self):
        with self.assertRaises(ValidationError):
            validate_session(session_data(end_time="13:00"))

    def test_missing_tutee(self):
        data = session_data()
        del data["tutee_id"]
        with self.assertRaises(ValidationError):
            validate_session(data)

    def test_bad_status(self):
        with self.assertRaises(ValidationError):
            validate_session(session_data(status="done"))


class RequestAndAvailabilityValidationTests(unittest.TestCase):
    def test_valid_request_is_cleaned(self):
        cleaned = validate_request({"tutee_id": 3, "subject": "math", "date": "2027-02-02",
                                    "start_time": "9:00", "end_time": "10:00"})
        self.assertEqual(cleaned["subject"], "Math")
        self.assertEqual(cleaned["start_time"], "09:00")
        self.assertEqual(cleaned["status"], "pending")

    def test_request_unknown_subject(self):
        with self.assertRaises(ValidationError):
            validate_request({"tutee_id": 3, "subject": "Cooking", "date": "2027-02-02",
                              "start_time": "09:00", "end_time": "10:00"})

    def test_availability_day_is_cleaned(self):
        cleaned = validate_availability({"tutor_id": 2, "subject": "Physics", "day": "Monday",
                                         "start_time": "08:00", "end_time": "12:00"})
        self.assertEqual(cleaned["day"], "mon")

    def test_availability_bad_day(self):
        with self.assertRaises(ValidationError):
            validate_availability({"tutor_id": 2, "subject": "Physics", "day": "someday",
                                   "start_time": "08:00", "end_time": "12:00"})


if __name__ == "__main__":
    unittest.main()
