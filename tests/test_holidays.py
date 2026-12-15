"""services/holidays.py with Nager.Date mocked: tests never use the internet.

ApiTestCase mocks is_holiday itself, so these tests patch requests.get instead
and call the real function.
"""

import unittest
from unittest.mock import MagicMock, patch

import requests

from services import holidays

SAMPLE_REPLY = [
    {"date": "2027-01-01", "name": "New Year's Day", "holidayTypes": ["Public"]},
    {"date": "2027-02-14", "name": "Valentine's Day", "holidayTypes": ["Observance"]},
]


def fake_response(status_code=200, body=None):
    response = MagicMock(status_code=status_code)
    response.json.return_value = SAMPLE_REPLY if body is None else body
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(f"{status_code} error")
    return response


class HolidayTests(unittest.TestCase):
    def setUp(self):
        holidays.clear_cache()
        self.addCleanup(holidays.clear_cache)
        patcher = patch("services.holidays.requests.get", return_value=fake_response())
        self.mock_get = patcher.start()
        self.addCleanup(patcher.stop)

    def test_holiday_and_normal_day(self):
        self.assertTrue(holidays.is_holiday("2027-01-01"))
        self.assertFalse(holidays.is_holiday("2027-01-04"))
        self.assertIsNone(holidays.last_error())

    def test_only_public_holidays_count(self):
        self.assertFalse(holidays.is_holiday("2027-02-14"))  # An observance, not a day off.

    def test_calls_version_4_with_a_timeout(self):
        holidays.is_holiday("2027-01-01")
        url = self.mock_get.call_args.args[0]
        self.assertIn("/api/v4/Holidays/PH/2027", url)
        self.assertEqual(self.mock_get.call_args.kwargs["timeout"], holidays.TIMEOUT_SECONDS)

    def test_cache_fetches_each_year_once(self):
        for _ in range(22):  # Like one pipeline run of 22 rows.
            holidays.is_holiday("2027-03-01")
        holidays.is_holiday("2027-01-01")
        self.assertEqual(self.mock_get.call_count, 1)
        holidays.is_holiday("2026-12-25")  # A different year is a new fetch.
        self.assertEqual(self.mock_get.call_count, 2)

    def assert_fails_softly(self):
        with self.assertLogs("services.holidays", level="WARNING"):
            self.assertFalse(holidays.is_holiday("2027-01-01"))  # False, never an exception.
        self.assertEqual(holidays.last_error(), holidays.UNAVAILABLE_MESSAGE)

    def test_timeout(self):
        self.mock_get.side_effect = requests.Timeout()
        self.assert_fails_softly()

    def test_connection_error(self):
        self.mock_get.side_effect = requests.ConnectionError()
        self.assert_fails_softly()

    def test_error_response(self):
        self.mock_get.return_value = fake_response(500)
        self.assert_fails_softly()

    def test_rate_limited_429(self):
        self.mock_get.return_value = fake_response(429)
        self.assert_fails_softly()

    def test_bad_json(self):
        self.mock_get.return_value.json.side_effect = ValueError("not JSON")
        self.assert_fails_softly()

    def test_failure_is_not_retried_at_once_then_recovers(self):
        self.mock_get.side_effect = requests.Timeout()
        with self.assertLogs("services.holidays", level="WARNING"):
            holidays.is_holiday("2027-01-01")
        holidays.is_holiday("2027-01-02")
        self.assertEqual(self.mock_get.call_count, 1)  # Waits RETRY_SECONDS before trying again.

        self.mock_get.side_effect = None
        with patch("services.holidays.time.monotonic", return_value=10 ** 9):
            self.assertTrue(holidays.is_holiday("2027-01-01"))
        self.assertIsNone(holidays.last_error())

    def test_not_a_date(self):
        self.assertFalse(holidays.is_holiday("soon"))
        self.mock_get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
