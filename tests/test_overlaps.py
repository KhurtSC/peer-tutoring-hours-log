"""overlaps() and the find_matches() contract that the booking API relies on.
Member 1's real find_matches must still pass these basic checks."""

import unittest

from services.matching import find_matches, overlaps


def booking(date="2027-02-02", start_time="13:00", end_time="14:00", **extra):
    return {"date": date, "start_time": start_time, "end_time": end_time, **extra}


class OverlapsTests(unittest.TestCase):
    def test_same_time_overlaps(self):
        self.assertTrue(overlaps(booking(), booking()))

    def test_partial_overlap(self):
        self.assertTrue(overlaps(booking(), booking(start_time="13:30", end_time="14:30")))

    def test_one_inside_the_other(self):
        self.assertTrue(overlaps(booking(start_time="12:00", end_time="16:00"), booking()))

    def test_back_to_back_is_allowed(self):
        # Boundary: one ends exactly when the other starts.
        self.assertFalse(overlaps(booking(), booking(start_time="14:00", end_time="15:00")))
        self.assertFalse(overlaps(booking(start_time="14:00", end_time="15:00"), booking()))

    def test_different_dates_never_overlap(self):
        self.assertFalse(overlaps(booking(), booking(date="2027-02-03")))


class FindMatchesContractTests(unittest.TestCase):
    def setUp(self):
        # 2027-02-02 is a Tuesday.
        self.request = {"id": 1, "tutee_id": 9, "subject": "Math", "date": "2027-02-02",
                        "start_time": "14:00", "end_time": "15:00", "status": "pending"}
        self.availability = [
            {"id": 1, "tutor_id": 2, "subject": "Math", "day": "tue", "start_time": "13:00", "end_time": "17:00"},
            {"id": 2, "tutor_id": 3, "subject": "Physics", "day": "tue", "start_time": "13:00", "end_time": "17:00"},
            {"id": 3, "tutor_id": 4, "subject": "Math", "day": "wed", "start_time": "13:00", "end_time": "17:00"},
            {"id": 4, "tutor_id": 5, "subject": "Math", "day": "tue", "start_time": "14:30", "end_time": "17:00"},
        ]

    def test_only_subject_and_schedule_fits_are_returned(self):
        matches = find_matches(self.request, self.availability, [])
        self.assertEqual(matches, [{"tutor_id": 2, "date": "2027-02-02",
                                    "start_time": "14:00", "end_time": "15:00"}])

    def test_busy_tutor_is_not_matched(self):
        sessions = [booking(start_time="14:30", end_time="15:30", tutor_id=2, tutee_id=7,
                            status="scheduled")]
        self.assertEqual(find_matches(self.request, self.availability, sessions), [])

    def test_no_match_returns_empty_list(self):
        self.request["subject"] = "English"
        self.assertEqual(find_matches(self.request, self.availability, []), [])


if __name__ == "__main__":
    unittest.main()
