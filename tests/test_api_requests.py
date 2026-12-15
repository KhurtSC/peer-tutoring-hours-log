"""/api/requests and /api/requests/<id>/matches."""

import unittest

from tests.base import ApiTestCase

NEW_REQUEST = {"subject": "math", "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"}


class RequestsApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.own = self.make_request(self.tutee)
        self.others = self.make_request(self.other_tutee, status="matched")

    def test_create_request(self):
        self.login_as(self.tutee)
        response = self.client.post("/api/requests", json={**NEW_REQUEST, "status": "matched"})
        self.assertEqual(response.status_code, 201)
        body = response.get_json()
        self.assertEqual(body["tutee_id"], self.tutee)
        self.assertEqual(body["subject"], "Math")
        self.assertEqual(body["status"], "pending")  # New requests always start pending.

    def test_create_request_invalid(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.post("/api/requests", json={**NEW_REQUEST, "subject": "Cooking"}), 400)
        self.assert_error(self.client.post("/api/requests", json={**NEW_REQUEST, "date": "02/02/2027"}), 400)
        self.assert_error(self.client.post("/api/requests", json={**NEW_REQUEST, "end_time": "14:00"}), 400)

    def test_tutee_lists_only_own_requests(self):
        self.login_as(self.tutee)
        rows = self.client.get("/api/requests").get_json()
        self.assertEqual([row["id"] for row in rows], [self.own])

    def test_coordinator_lists_all_requests(self):
        self.login_as(self.coordinator)
        self.assertEqual(len(self.client.get("/api/requests").get_json()), 2)
        rows = self.client.get("/api/requests?status=matched").get_json()
        self.assertEqual([row["id"] for row in rows], [self.others])

    def test_tutor_lists_only_pending_requests(self):
        self.login_as(self.tutor)
        rows = self.client.get("/api/requests").get_json()
        self.assertEqual([row["id"] for row in rows], [self.own])

    def test_bad_status_filter(self):
        self.login_as(self.coordinator)
        self.assert_error(self.client.get("/api/requests?status=done"), 400)

    def test_get_own_request(self):
        self.login_as(self.tutee)
        self.assertEqual(self.client.get(f"/api/requests/{self.own}").status_code, 200)

    def test_get_someone_elses_request(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.get(f"/api/requests/{self.others}"), 403)

    def test_get_missing_request(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.get("/api/requests/9999"), 404)

    def test_update_own_request(self):
        self.login_as(self.tutee)
        response = self.client.put(f"/api/requests/{self.own}", json={"subject": "Physics"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["subject"], "Physics")

    def test_tutee_can_cancel(self):
        self.login_as(self.tutee)
        response = self.client.put(f"/api/requests/{self.own}", json={"status": "cancelled"})
        self.assertEqual(response.get_json()["status"], "cancelled")

    def test_tutee_cannot_set_matched(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.put(f"/api/requests/{self.own}", json={"status": "matched"}), 400)

    def test_update_invalid(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.put(f"/api/requests/{self.own}", json={"date": "2027-13-01"}), 400)

    def test_update_someone_elses_request(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.put(f"/api/requests/{self.others}", json={}), 403)

    def test_update_missing_request(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.put("/api/requests/9999", json={}), 404)

    def test_delete_own_request(self):
        self.login_as(self.tutee)
        self.assertEqual(self.client.delete(f"/api/requests/{self.own}").status_code, 204)
        self.assert_error(self.client.get(f"/api/requests/{self.own}"), 404)

    def test_delete_someone_elses_request(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.delete(f"/api/requests/{self.others}"), 403)

    def test_coordinator_cannot_change_requests(self):
        self.login_as(self.coordinator)
        self.assert_error(self.client.put(f"/api/requests/{self.own}", json={}), 403)
        self.assert_error(self.client.delete(f"/api/requests/{self.own}"), 403)


class MatchesApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        # 2027-02-02 is a Tuesday; the default slot is Math on Tuesday 13:00-17:00.
        self.make_slot(self.tutor)
        self.make_slot(self.other_tutor, subject="Physics")
        self.request_id = self.make_request(self.tutee)

    def test_tutee_sees_matching_tutors(self):
        self.login_as(self.tutee)
        response = self.client.get(f"/api/requests/{self.request_id}/matches")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([match["tutor_id"] for match in response.get_json()], [self.tutor])

    def test_coordinator_can_see_matches(self):
        self.login_as(self.coordinator)
        self.assertEqual(self.client.get(f"/api/requests/{self.request_id}/matches").status_code, 200)

    def test_busy_tutor_is_left_out(self):
        self.make_session(self.tutor, self.other_tutee, start_time="14:30", end_time="15:30")
        self.login_as(self.tutee)
        self.assertEqual(self.client.get(f"/api/requests/{self.request_id}/matches").get_json(), [])

    def test_holiday_has_no_matches(self):
        self.mock_is_holiday.return_value = True
        self.login_as(self.tutee)
        response = self.client.get(f"/api/requests/{self.request_id}/matches")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), [])
        self.mock_is_holiday.assert_called_with("2027-02-02")

    def test_other_tutee_is_forbidden(self):
        self.login_as(self.other_tutee)
        self.assert_error(self.client.get(f"/api/requests/{self.request_id}/matches"), 403)

    def test_missing_request(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.get("/api/requests/9999/matches"), 404)


if __name__ == "__main__":
    unittest.main()
