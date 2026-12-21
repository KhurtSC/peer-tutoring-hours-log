"""Tutor performance scores, qualified match ordering and page visibility."""

import unittest

from services import performance
from services.matching import find_matches
from tests.base import ApiTestCase


def tutor(tutor_id):
    return {"id": tutor_id, "username": f"tutor{tutor_id}", "full_name": f"Tutor {tutor_id}"}


def session(tutor_id, tutee_id, status="completed", start="13:00", end="14:00"):
    return {"id": None, "request_id": None, "tutor_id": tutor_id, "tutee_id": tutee_id,
            "date": "2027-01-20", "start_time": start, "end_time": end, "status": status}


class PerformanceCalculationTests(unittest.TestCase):
    def test_weighted_score_uses_hours_completion_and_distinct_tutees(self):
        rows = performance.performance_by_tutor(
            [tutor(1), tutor(2)],
            [session(1, 11, end="14:00"), session(1, 12, end="15:00"),
             session(1, 13, status="cancelled"), session(2, 21)],
        )
        by_id = {row["tutor_id"]: row for row in rows}
        self.assertEqual(by_id[1]["completed_hours"], 3)
        self.assertEqual(by_id[1]["completion_rate"], 2 / 3)
        self.assertEqual(by_id[1]["different_tutees"], 2)
        self.assertEqual(by_id[1]["score"], 90)
        self.assertEqual(by_id[2]["score"], 56.67)

    def test_new_tutor_with_only_scheduled_sessions_gets_neutral_score(self):
        row = performance.performance_by_tutor(
            [tutor(1)], [session(1, 11, status="scheduled")]
        )[0]
        self.assertEqual(row["score"], 50)
        self.assertEqual(row["label"], "New")

    def test_no_sessions_at_all_is_new_and_does_not_divide_by_zero(self):
        rows = performance.performance_by_tutor([tutor(7), tutor(3)], [])
        self.assertEqual([(row["tutor_id"], row["score"], row["label"]) for row in rows],
                         [(3, 50, "New"), (7, 50, "New")])

    def test_equal_scores_break_ties_by_tutor_id(self):
        rows = performance.performance_by_tutor(
            [tutor(9), tutor(2)], [session(9, 99), session(2, 22)]
        )
        self.assertEqual([row["tutor_id"] for row in rows], [2, 9])

    def test_rank_matches_sorts_by_score_then_id_and_keeps_original_fields(self):
        scores = performance.performance_by_tutor(
            [tutor(1), tutor(2)], [session(1, 10), session(2, 20), session(2, 21)]
        )
        matches = [{"tutor_id": 1, "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"},
                   {"tutor_id": 2, "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"}]
        ranked = performance.rank_matches(matches, scores)
        self.assertEqual([row["tutor_id"] for row in ranked], [2, 1])
        self.assertEqual([row["rank"] for row in ranked], [1, 2])
        self.assertEqual(set(ranked[0]) - {"rank", "score", "label"}, set(matches[0]))


class PerformanceIntegrationTests(ApiTestCase):
    def test_api_matches_are_score_ordered_without_changing_fields(self):
        self.make_slot(self.tutor)
        self.make_slot(self.other_tutor)
        request_id = self.make_request(self.tutee)
        self.make_session(self.tutor, self.other_tutee, date="2027-01-20", status="completed",
                          start_time="13:00", end_time="15:00")
        self.make_session(self.tutor, self.other_tutee, date="2027-01-21", status="cancelled")
        self.login_as(self.tutee)

        matches = self.client.get(f"/api/requests/{request_id}/matches").get_json()
        self.assertEqual([row["tutor_id"] for row in matches], [self.tutor, self.other_tutor])
        self.assertEqual(set(matches[0]), {"tutor_id", "date", "start_time", "end_time"})

    def test_busy_high_scoring_tutor_is_excluded_before_ranking(self):
        self.make_slot(self.tutor)
        self.make_slot(self.other_tutor)
        request_id = self.make_request(self.tutee)
        # This tutor has the strongest history but is booked at request time.
        for index in range(3):
            tutee_id = self.make_user("tutee", f"History Tutee {index}")
            self.make_session(self.tutor, tutee_id, date="2027-01-20", status="completed",
                              start_time="13:00", end_time="15:00")
        self.make_session(self.tutor, self.other_tutee, status="scheduled")

        self.login_as(self.tutee)
        response = self.client.get(f"/api/requests/{request_id}/matches")
        matches = response.get_json()
        self.assertEqual([row["tutor_id"] for row in matches], [self.other_tutor])
        self.assertEqual(set(matches[0]), {"tutor_id", "date", "start_time", "end_time"})

    def test_matching_page_shows_rank_score_and_top_recommendation_only(self):
        self.make_slot(self.tutor)
        self.make_slot(self.other_tutor)
        request_id = self.make_request(self.tutee)
        self.make_session(self.tutor, self.other_tutee, date="2027-01-20", status="completed",
                          start_time="13:00", end_time="15:00")
        self.make_session(self.tutor, self.other_tutee, date="2027-01-21", status="cancelled")
        self.login_as(self.tutee)

        html = self.client.get(f"/requests/{request_id}").get_data(as_text=True)
        self.assertIn("Top recommended", html)
        self.assertIn("/100", html)
        self.assertIn("1", html)
        self.assertNotIn("Completion rate", html)
        self.assertNotIn("Cancelled sessions", html)

    def test_coordinator_hours_page_shows_top_performance_metrics(self):
        self.make_session(self.tutor, self.tutee, date="2027-01-20", status="completed")
        self.make_session(self.tutor, self.other_tutee, date="2027-01-21", status="cancelled")
        self.login_as(self.coordinator)

        html = self.client.get("/reports").get_data(as_text=True)
        self.assertIn("Top performers", html)
        self.assertIn("Completed hours", html)
        self.assertIn("Completion rate", html)
        self.assertIn("Different tutees", html)
