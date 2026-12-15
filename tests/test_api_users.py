"""/api/users: coordinator-only user management."""

import unittest

from tests.base import ApiTestCase


class UsersApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.login_as(self.coordinator)

    def new_user(self, **changes):
        data = {"username": "nina.garcia", "full_name": "Nina Garcia", "email": "nina@example.com",
                "password": "Strong#Pass2026", "role": "tutor"}
        data.update(changes)
        return data

    def test_list_users(self):
        response = self.client.get("/api/users")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()), 5)
        self.assertNotIn("password_hash", response.get_json()[0])

    def test_list_users_by_role(self):
        roles = {user["role"] for user in self.client.get("/api/users?role=tutee").get_json()}
        self.assertEqual(roles, {"tutee"})

    def test_list_users_bad_role_filter(self):
        self.assert_error(self.client.get("/api/users?role=admin"), 400)

    def test_get_one_user(self):
        response = self.client.get(f"/api/users/{self.tutor}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["role"], "tutor")

    def test_get_missing_user(self):
        self.assert_error(self.client.get("/api/users/9999"), 404)

    def test_create_user_and_log_in_with_it(self):
        response = self.client.post("/api/users", json=self.new_user(username="Nina.Garcia",
                                                                     email="Nina@Example.com"))
        self.assertEqual(response.status_code, 201)
        created = response.get_json()
        self.assertEqual(created["username"], "nina.garcia")
        self.assertEqual(created["email"], "nina@example.com")
        self.assertNotIn("password", created)
        self.assertNotIn("password_hash", created)

        login = self.client.post("/api/login", json={"username": "nina.garcia",
                                                     "password": "Strong#Pass2026"})
        self.assertEqual(login.status_code, 200)

    def test_create_user_invalid(self):
        self.assert_error(self.client.post("/api/users", json=self.new_user(email="nina")), 400)
        self.assert_error(self.client.post("/api/users", json=self.new_user(username="1nina")), 400)
        self.assert_error(self.client.post("/api/users", json=self.new_user(username="")), 400)
        self.assert_error(self.client.post("/api/users", json=self.new_user(role="admin")), 400)

    def test_weak_passwords_are_refused(self):
        weak = ["Sh0rt#pw", "alllowercase#2026", "ALLUPPERCASE#2026", "NoDigits#Here!",
                "NoSymbols2026Abc", "Password@123", "Nina.Garcia#2026"]
        for password in weak:
            with self.subTest(password=password):
                self.assert_error(self.client.post("/api/users", json=self.new_user(password=password)), 400)

    def test_create_user_duplicate_username(self):
        response = self.client.post("/api/users", json=self.new_user(username=self.username_of(self.tutee)))
        self.assert_error(response, 409)
        self.assertIn("username", response.get_json()["error"])

    def test_create_user_duplicate_email(self):
        response = self.client.post("/api/users", json=self.new_user(email=self.email_of(self.tutee)))
        self.assert_error(response, 409)

    def test_update_user(self):
        response = self.client.put(f"/api/users/{self.tutor}", json={"full_name": "Tomas R. Reyes"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["full_name"], "Tomas R. Reyes")

    def test_update_password(self):
        response = self.client.put(f"/api/users/{self.tutor}", json={"password": "Brand#New2026pw"})
        self.assertEqual(response.status_code, 200)
        login = self.client.post("/api/login", json={"username": self.username_of(self.tutor),
                                                     "password": "Brand#New2026pw"})
        self.assertEqual(login.status_code, 200)

    def test_update_to_weak_password_is_refused(self):
        self.assert_error(self.client.put(f"/api/users/{self.tutor}", json={"password": "weakpass"}), 400)

    def test_update_username(self):
        response = self.client.put(f"/api/users/{self.tutor}", json={"username": "tomas.r"})
        self.assertEqual(response.get_json()["username"], "tomas.r")

    def test_update_to_used_username(self):
        response = self.client.put(f"/api/users/{self.tutor}", json={"username": self.username_of(self.tutee)})
        self.assert_error(response, 409)

    def test_update_user_invalid(self):
        self.assert_error(self.client.put(f"/api/users/{self.tutor}", json={"email": "bad"}), 400)

    def test_update_role_is_blocked(self):
        self.assert_error(self.client.put(f"/api/users/{self.tutor}", json={"role": "tutee"}), 400)

    def test_update_to_used_email(self):
        response = self.client.put(f"/api/users/{self.tutor}", json={"email": self.email_of(self.tutee)})
        self.assert_error(response, 409)

    def test_update_missing_user(self):
        self.assert_error(self.client.put("/api/users/9999", json={"full_name": "No One"}), 404)

    def test_delete_user(self):
        response = self.client.delete(f"/api/users/{self.tutee}")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.get_data(), b"")
        self.assert_error(self.client.get(f"/api/users/{self.tutee}"), 404)

    def test_delete_own_account_is_blocked(self):
        self.assert_error(self.client.delete(f"/api/users/{self.coordinator}"), 400)

    def test_delete_missing_user(self):
        self.assert_error(self.client.delete("/api/users/9999"), 404)

    def test_other_roles_are_forbidden(self):
        for user_id in (self.tutor, self.tutee):
            self.login_as(user_id)
            self.assert_error(self.client.get(f"/api/users/{self.tutor}"), 403)
            self.assert_error(self.client.post("/api/users", json=self.new_user()), 403)
            self.assert_error(self.client.put(f"/api/users/{self.tutor}", json={}), 403)
            self.assert_error(self.client.delete(f"/api/users/{self.tutor}"), 403)


if __name__ == "__main__":
    unittest.main()
