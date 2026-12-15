"""/api/availability: tutors manage their own free times; everyone logged in can read."""

import unittest

from tests.base import ApiTestCase

SLOT = {"subject": "Physics", "day": "wed", "start_time": "08:00", "end_time": "12:00"}


class AvailabilityApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.slot = self.make_slot(self.tutor)
        self.other_slot = self.make_slot(self.other_tutor, day="thu")

    def test_everyone_can_list(self):
        for user_id in (self.coordinator, self.tutor, self.tutee):
            self.login_as(user_id)
            response = self.client.get("/api/availability")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.get_json()), 2)

    def test_list_by_tutor(self):
        self.login_as(self.tutee)
        rows = self.client.get(f"/api/availability?tutor_id={self.tutor}").get_json()
        self.assertEqual([row["id"] for row in rows], [self.slot])

    def test_list_bad_tutor_filter(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.get("/api/availability?tutor_id=abc"), 400)

    def test_get_one(self):
        self.login_as(self.tutee)
        response = self.client.get(f"/api/availability/{self.slot}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["tutor_id"], self.tutor)

    def test_get_missing(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.get("/api/availability/9999"), 404)

    def test_create_uses_logged_in_tutor(self):
        self.login_as(self.tutor)
        # Trying to create a slot for someone else is ignored: tutor_id comes from the login.
        response = self.client.post("/api/availability", json={**SLOT, "tutor_id": self.other_tutor})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["tutor_id"], self.tutor)
        self.assertEqual(response.get_json()["day"], "wed")

    def test_create_invalid(self):
        self.login_as(self.tutor)
        self.assert_error(self.client.post("/api/availability", json={**SLOT, "day": "someday"}), 400)
        self.assert_error(self.client.post("/api/availability", json={**SLOT, "end_time": "08:00"}), 400)
        self.assert_error(self.client.post("/api/availability", json={**SLOT, "subject": ""}), 400)

    def test_update_own(self):
        self.login_as(self.tutor)
        response = self.client.put(f"/api/availability/{self.slot}", json={"end_time": "18:00"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["end_time"], "18:00")
        self.assertEqual(response.get_json()["subject"], "Math")  # Unchanged fields are kept.

    def test_update_invalid(self):
        self.login_as(self.tutor)
        self.assert_error(self.client.put(f"/api/availability/{self.slot}", json={"start_time": "25:00"}), 400)

    def test_update_someone_elses_slot(self):
        self.login_as(self.tutor)
        self.assert_error(self.client.put(f"/api/availability/{self.other_slot}", json={}), 403)

    def test_update_missing(self):
        self.login_as(self.tutor)
        self.assert_error(self.client.put("/api/availability/9999", json={}), 404)

    def test_delete_own(self):
        self.login_as(self.tutor)
        self.assertEqual(self.client.delete(f"/api/availability/{self.slot}").status_code, 204)
        self.assert_error(self.client.get(f"/api/availability/{self.slot}"), 404)

    def test_delete_someone_elses_slot(self):
        self.login_as(self.tutor)
        self.assert_error(self.client.delete(f"/api/availability/{self.other_slot}"), 403)

    def test_tutee_cannot_change_availability(self):
        self.login_as(self.tutee)
        self.assert_error(self.client.put(f"/api/availability/{self.slot}", json={}), 403)
        self.assert_error(self.client.delete(f"/api/availability/{self.slot}"), 403)


if __name__ == "__main__":
    unittest.main()
