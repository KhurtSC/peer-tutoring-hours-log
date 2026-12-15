"""Matching rules and merge_slots (services/matching.py).
The overlaps() contract is tested in test_overlaps.py."""

import unittest

from services.matching import FreeTimeRule, MatchRule, NoClashRule, find_matches, merge_slots
from tests.base import ApiTestCase

# 2027-02-02 is a Tuesday.
REQUEST = {"id": 1, "tutee_id": 9, "subject": "Math", "date": "2027-02-02",
           "start_time": "14:00", "end_time": "16:00", "status": "pending"}


def slot(tutor_id, start_time="13:00", end_time="17:00", subject="Math", day="tue"):
    return {"tutor_id": tutor_id, "subject": subject, "day": day,
            "start_time": start_time, "end_time": end_time}


def session(tutor_id, tutee_id, start_time="14:00", end_time="15:00", status="scheduled"):
    return {"tutor_id": tutor_id, "tutee_id": tutee_id, "date": "2027-02-02",
            "start_time": start_time, "end_time": end_time, "status": status}


class MergeSlotsTests(unittest.TestCase):
    def test_empty_and_single(self):
        self.assertEqual(merge_slots([]), [])
        self.assertEqual(merge_slots([("13:00", "15:00")]), [("13:00", "15:00")])

    def test_touching_slots_join(self):
        self.assertEqual(merge_slots([("13:00", "15:00"), ("15:00", "17:00")]),
                         [("13:00", "17:00")])

    def test_overlapping_and_inside_slots_join(self):
        slots = [("08:00", "12:00"), ("09:00", "10:00"), ("11:00", "13:00")]
        self.assertEqual(merge_slots(slots), [("08:00", "13:00")])

    def test_gap_keeps_slots_apart(self):
        slots = [("08:00", "10:00"), ("10:01", "11:00")]
        self.assertEqual(merge_slots(slots), slots)


class FindMatchesTests(unittest.TestCase):
    def test_tutors_are_sorted_and_listed_once(self):
        availability = [slot(7), slot(3), slot(3, "08:00", "12:00")]
        self.assertEqual([m["tutor_id"] for m in find_matches(REQUEST, availability, [])], [3, 7])

    def test_request_across_two_touching_slots_matches(self):
        availability = [slot(2, "13:00", "15:00"), slot(2, "15:00", "17:00")]
        self.assertEqual(len(find_matches(REQUEST, availability, [])), 1)

    def test_request_across_a_gap_does_not_match(self):
        availability = [slot(2, "13:00", "15:00"), slot(2, "15:30", "17:00")]
        self.assertEqual(find_matches(REQUEST, availability, []), [])

    def test_slot_exactly_the_request_time_matches(self):
        self.assertEqual(len(find_matches(REQUEST, [slot(2, "14:00", "16:00")], [])), 1)

    def test_slots_of_another_subject_are_not_joined(self):
        availability = [slot(2, "13:00", "15:00"), slot(2, "15:00", "17:00", subject="Physics")]
        self.assertEqual(find_matches(REQUEST, availability, []), [])

    def test_busy_tutee_gets_no_matches(self):
        sessions = [session(tutor_id=5, tutee_id=9)]
        self.assertEqual(find_matches(REQUEST, [slot(2)], sessions), [])

    def test_only_the_busy_tutor_is_left_out(self):
        sessions = [session(tutor_id=2, tutee_id=4)]
        matches = find_matches(REQUEST, [slot(2), slot(3)], sessions)
        self.assertEqual([m["tutor_id"] for m in matches], [3])

    def test_cancelled_and_back_to_back_sessions_do_not_block(self):
        sessions = [session(2, 9, status="cancelled"), session(3, 9, "16:00", "17:00")]
        matches = find_matches(REQUEST, [slot(2), slot(3)], sessions)
        self.assertEqual([m["tutor_id"] for m in matches], [2, 3])


class MatchRuleTests(unittest.TestCase):
    def test_base_rule_must_be_overridden(self):
        with self.assertRaises(NotImplementedError):
            MatchRule(REQUEST).allowed_tutors({1})

    def test_rules_share_one_interface(self):
        rules = [FreeTimeRule(REQUEST, [slot(2)]), NoClashRule(REQUEST, [session(3, 4)])]
        for rule in rules:
            self.assertIsInstance(rule, MatchRule)
        self.assertEqual(rules[0].allowed_tutors({2, 3}), {2})
        self.assertEqual(rules[1].allowed_tutors({2, 3}), {2})


class MatchesApiTests(ApiTestCase):
    def test_tutee_with_a_session_at_that_time_gets_no_matches(self):
        self.make_slot(self.tutor)
        request_id = self.make_request(self.tutee)
        self.make_session(self.other_tutor, self.tutee, start_time="14:30", end_time="15:30")
        self.login_as(self.tutee)
        self.assertEqual(self.client.get(f"/api/requests/{request_id}/matches").get_json(), [])


if __name__ == "__main__":
    unittest.main()
