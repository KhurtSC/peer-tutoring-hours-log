"""/api/sessions: booking rules (no double-booking, no holidays) and access."""

import unittest

from services import db
from tests.base import ApiTestCase


class SessionsApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.login_as(self.tutor)

    def book(self, **body):
        data = {"tutee_id": self.tutee, "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"}
        data.update(body)
        return self.client.post("/api/sessions", json=data)

    # ---- creating

    def test_book_from_request(self):
        request_id = self.make_request(self.tutee)
        response = self.client.post("/api/sessions", json={"request_id": request_id})
        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertEqual(body["tutor_id"], self.tutor)
        self.assertEqual(body["tutee_id"], self.tutee)
        self.assertEqual(body["status"], "scheduled")
        self.assertEqual(body["duration_hours"], 1.0)
        self.assertEqual(self.run_db(db.get_request, request_id)["status"], "matched")

    def test_book_without_request(self):
        response = self.book(start_time="13:00", end_time="14:30")
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.get_json()["request_id"])
        self.assertEqual(response.get_json()["duration_hours"], 1.5)

    def test_book_invalid_body(self):
        self.assert_error(self.book(end_time="13:00"), 400)
        self.assert_error(self.book(date="2027-02-30"), 400)
        self.assert_error(self.book(status="done"), 400)

    def test_tutee_id_must_be_a_tutee(self):
        self.assert_error(self.book(tutee_id=self.other_tutor), 400)

    def test_book_matched_request_is_409(self):
        request_id = self.make_request(self.tutee, status="matched")
        self.assert_error(self.client.post("/api/sessions", json={"request_id": request_id}), 409)

    def test_book_cancelled_request_is_400(self):
        request_id = self.make_request(self.tutee, status="cancelled")
        self.assert_error(self.client.post("/api/sessions", json={"request_id": request_id}), 400)

    def test_book_missing_request_is_404(self):
        self.assert_error(self.client.post("/api/sessions", json={"request_id": 9999}), 404)

    def test_book_with_wrong_tutee_for_request(self):
        request_id = self.make_request(self.tutee)
        response = self.client.post("/api/sessions", json={"request_id": request_id,
                                                           "tutee_id": self.other_tutee})
        self.assert_error(response, 400)

    # ---- double-booking

    def test_tutor_clash_is_409(self):
        self.make_session(self.tutor, self.other_tutee, start_time="13:30", end_time="14:30")
        self.assert_error(self.book(), 409)

    def test_tutee_clash_is_409(self):
        self.make_session(self.other_tutor, self.tutee, start_time="14:30", end_time="16:00")
        response = self.book()
        self.assert_error(response, 409)
        self.assertIn("tutee", response.get_json()["error"])

    def test_back_to_back_is_allowed(self):
        self.make_session(self.tutor, self.tutee, start_time="13:00", end_time="14:00")
        self.assertEqual(self.book(start_time="14:00", end_time="15:00").status_code, 201)

    def test_cancelled_session_does_not_block(self):
        self.make_session(self.tutor, self.tutee, status="cancelled")
        self.assertEqual(self.book().status_code, 201)

    def test_same_time_other_day_is_allowed(self):
        self.make_session(self.tutor, self.tutee, date="2027-02-03")
        self.assertEqual(self.book().status_code, 201)

    # ---- holidays (the holiday check is mocked in ApiTestCase)

    def test_holiday_is_400(self):
        self.mock_is_holiday.return_value = True
        response = self.book(date="2027-04-09")
        self.assert_error(response, 400)
        self.assertIn("holiday", response.get_json()["error"])
        self.mock_is_holiday.assert_called_with("2027-04-09")

    def test_normal_day_checks_holiday_and_passes(self):
        self.assertEqual(self.book().status_code, 201)
        self.mock_is_holiday.assert_called_once_with("2027-02-02")

    # ---- reading

    def test_each_role_sees_the_right_sessions(self):
        mine = self.make_session(self.tutor, self.tutee)
        theirs = self.make_session(self.other_tutor, self.other_tutee)
        expected = {self.tutor: [mine], self.tutee: [mine], self.other_tutee: [theirs],
                    self.coordinator: [mine, theirs]}
        for user_id, session_ids in expected.items():
            self.login_as(user_id)
            rows = self.client.get("/api/sessions").get_json()
            self.assertEqual([row["id"] for row in rows], session_ids)

    def test_list_by_status(self):
        self.make_session(self.tutor, self.tutee, status="completed")
        self.make_session(self.tutor, self.tutee, date="2027-02-03")
        rows = self.client.get("/api/sessions?status=completed").get_json()
        self.assertEqual([row["status"] for row in rows], ["completed"])
        self.assert_error(self.client.get("/api/sessions?status=pending"), 400)

    def test_get_one_and_access(self):
        session_id = self.make_session(self.other_tutor, self.tutee)
        self.assert_error(self.client.get(f"/api/sessions/{session_id}"), 403)  # Not this tutor's.
        self.login_as(self.tutee)
        self.assertEqual(self.client.get(f"/api/sessions/{session_id}").status_code, 200)
        self.assert_error(self.client.get("/api/sessions/9999"), 404)

    # ---- updating

    def test_mark_completed(self):
        session_id = self.make_session(self.tutor, self.tutee)
        response = self.client.put(f"/api/sessions/{session_id}", json={"status": "completed"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "completed")

    def test_moving_a_session_does_not_clash_with_itself(self):
        session_id = self.make_session(self.tutor, self.tutee)
        response = self.client.put(f"/api/sessions/{session_id}", json={"end_time": "15:30"})
        self.assertEqual(response.status_code, 200)

    def test_moving_into_a_clash_is_409(self):
        self.make_session(self.tutor, self.other_tutee, start_time="16:00", end_time="17:00")
        session_id = self.make_session(self.tutor, self.tutee)
        self.assert_error(self.client.put(f"/api/sessions/{session_id}", json={"end_time": "16:30"}), 409)

    def test_update_invalid(self):
        session_id = self.make_session(self.tutor, self.tutee)
        self.assert_error(self.client.put(f"/api/sessions/{session_id}", json={"start_time": "16:00"}), 400)

    def test_cancelling_reopens_the_request(self):
        request_id = self.make_request(self.tutee, status="matched")
        session_id = self.make_session(self.tutor, self.tutee, request_id=request_id)
        self.client.put(f"/api/sessions/{session_id}", json={"status": "cancelled"})
        self.assertEqual(self.run_db(db.get_request, request_id)["status"], "pending")

    def test_cancelled_session_cannot_be_reopened(self):
        session_id = self.make_session(self.tutor, self.tutee, status="cancelled")
        self.assert_error(self.client.put(f"/api/sessions/{session_id}", json={"status": "scheduled"}), 400)

    def test_update_someone_elses_session(self):
        session_id = self.make_session(self.other_tutor, self.tutee)
        self.assert_error(self.client.put(f"/api/sessions/{session_id}", json={}), 403)

    def test_update_missing_session(self):
        self.assert_error(self.client.put("/api/sessions/9999", json={}), 404)

    # ---- deleting

    def test_delete_session_reopens_the_request(self):
        request_id = self.make_request(self.tutee, status="matched")
        session_id = self.make_session(self.tutor, self.tutee, request_id=request_id)
        self.assertEqual(self.client.delete(f"/api/sessions/{session_id}").status_code, 204)
        self.assertEqual(self.run_db(db.get_request, request_id)["status"], "pending")
        self.assert_error(self.client.get(f"/api/sessions/{session_id}"), 404)

    def test_delete_someone_elses_session(self):
        session_id = self.make_session(self.other_tutor, self.tutee)
        self.assert_error(self.client.delete(f"/api/sessions/{session_id}"), 403)

    def test_delete_missing_session(self):
        self.assert_error(self.client.delete("/api/sessions/9999"), 404)

    def test_tutee_and_coordinator_cannot_change_sessions(self):
        session_id = self.make_session(self.tutor, self.tutee)
        for user_id in (self.tutee, self.coordinator):
            self.login_as(user_id)
            self.assert_error(self.client.put(f"/api/sessions/{session_id}", json={}), 403)
            self.assert_error(self.client.delete(f"/api/sessions/{session_id}"), 403)


if __name__ == "__main__":
    unittest.main()
