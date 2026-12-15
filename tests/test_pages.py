"""Browser pages (pages.py): login, dashboards, and the create / edit / delete forms."""

from services import db
from tests.base import TEST_PASSWORD, ApiTestCase


class PageTestCase(ApiTestCase):
    def html(self, response):
        return response.get_data(as_text=True)

    def get_ok(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, path)
        return self.html(response)

    def log_out(self):
        with self.client.session_transaction() as flask_session:
            flask_session.clear()


class LoginPageTests(PageTestCase):
    def test_login_form_logs_in_and_out(self):
        response = self.client.post("/login", data={"username": self.username_of(self.tutor),
                                                    "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertIn("Tutor Dashboard", self.get_ok("/"))
        response = self.client.post("/logout")
        self.assertIn("/login", response.headers["Location"])
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_wrong_password_shows_message(self):
        response = self.client.post("/login", data={"username": self.username_of(self.tutor),
                                                    "password": "Wrong#Password1"})
        self.assertEqual(response.status_code, 401)
        self.assertIn("Invalid username or password.", self.html(response))

    def test_blank_fields(self):
        response = self.client.post("/login", data={"username": "", "password": ""})
        self.assertIn("Enter your username and password.", self.html(response))

    def test_lockout_after_five_wrong_passwords(self):
        data = {"username": self.username_of(self.tutee), "password": "Wrong#Password1"}
        for _ in range(5):
            self.client.post("/login", data=data)
        response = self.client.post("/login", data={**data, "password": TEST_PASSWORD})
        self.assertIn("Too many failed logins. Try again in 15 minutes.", self.html(response))

    def test_next_link_only_inside_the_site(self):
        data = {"username": self.username_of(self.tutor), "password": TEST_PASSWORD}
        response = self.client.post("/login?next=//evil.example.com", data=data)
        self.assertEqual(response.headers["Location"], "/")
        self.log_out()
        response = self.client.post("/login?next=/sessions", data=data)
        self.assertEqual(response.headers["Location"], "/sessions")


class AccessTests(PageTestCase):
    # page -> roles allowed to open it
    PAGES = {
        "/users": {"coordinator"},
        "/availability": {"tutor"},
        "/requests": {"coordinator", "tutor", "tutee"},
        "/sessions": {"coordinator", "tutor", "tutee"},
        "/sessions/new": {"tutor"},
        "/pipeline": {"coordinator"},
    }

    def test_each_role_gets_its_own_dashboard(self):
        for user_id, title in ((self.coordinator, "Coordinator Dashboard"),
                               (self.tutor, "Tutor Dashboard"), (self.tutee, "Tutee Dashboard")):
            self.login_as(user_id)
            self.assertIn(title, self.get_ok("/"))

    def test_pages_allowed_and_refused_per_role(self):
        users = {"coordinator": self.coordinator, "tutor": self.tutor, "tutee": self.tutee}
        for role, user_id in users.items():
            self.login_as(user_id)
            for path, allowed in self.PAGES.items():
                with self.subTest(role=role, path=path):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200 if role in allowed else 403)
                    if role not in allowed:
                        self.assertIn("text/html", response.content_type)  # A page, not JSON.

    def test_logged_out_goes_to_login(self):
        for path in self.PAGES:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 302, path)
            self.assertIn("/login", response.headers["Location"])


class UserPageTests(PageTestCase):
    GOOD = {"username": "new.tutor", "full_name": "New Tutor", "email": "new.tutor@example.com",
            "role": "tutor", "password": "Brand#New2026x"}

    def setUp(self):
        super().setUp()
        self.login_as(self.coordinator)

    def test_create_user_then_that_user_logs_in(self):
        response = self.client.post("/users", data=self.GOOD)
        self.assertEqual(response.status_code, 302)
        self.assertIsNotNone(self.run_db(db.get_user_by_username, "new.tutor"))
        self.log_out()
        response = self.client.post("/login", data={"username": "new.tutor", "password": "Brand#New2026x"})
        self.assertEqual(response.status_code, 302)

    def test_invalid_input_shows_message_and_keeps_values(self):
        response = self.client.post("/users", data={**self.GOOD, "email": "not-an-email"})
        self.assertEqual(response.status_code, 400)
        html = self.html(response)
        self.assertIn("email must look like name@example.com.", html)
        self.assertIn('value="New Tutor"', html)
        self.assertNotIn("Brand#New2026x", html)  # The password is never sent back.

    def test_duplicate_username(self):
        response = self.client.post("/users", data={**self.GOOD, "username": self.username_of(self.tutor)})
        self.assertIn("is already taken", self.html(response))

    def test_password_hash_never_on_the_page(self):
        self.assertNotIn("pbkdf2", self.get_ok("/users"))
        self.assertNotIn("scrypt", self.get_ok("/users"))

    def test_edit_and_delete(self):
        response = self.client.post(f"/users/{self.tutee}/edit",
                                    data={"full_name": "Ella S. Santos", "password": ""})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.run_db(db.get_user, self.tutee)["full_name"], "Ella S. Santos")
        self.client.post(f"/users/{self.tutee}/delete")
        self.assertIsNone(self.run_db(db.get_user, self.tutee))

    def test_cannot_delete_self(self):
        self.client.post(f"/users/{self.coordinator}/delete")
        self.assertIsNotNone(self.run_db(db.get_user, self.coordinator))


class AvailabilityPageTests(PageTestCase):
    def setUp(self):
        super().setUp()
        self.login_as(self.tutor)

    def test_add_edit_delete(self):
        data = {"subject": "Physics", "day": "wed", "start_time": "09:00", "end_time": "11:00"}
        self.assertEqual(self.client.post("/availability", data=data).status_code, 302)
        slot = self.run_db(db.get_availability, self.tutor)[0]
        self.client.post(f"/availability/{slot['id']}/edit", data={**data, "end_time": "12:00"})
        self.assertEqual(self.run_db(db.get_availability_slot, slot["id"])["end_time"], "12:00")
        self.client.post(f"/availability/{slot['id']}/delete")
        self.assertEqual(self.run_db(db.get_availability, self.tutor), [])

    def test_end_before_start(self):
        data = {"subject": "Math", "day": "mon", "start_time": "11:00", "end_time": "09:00"}
        response = self.client.post("/availability", data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("end_time must be after start_time.", self.html(response))

    def test_cannot_touch_another_tutors_slot(self):
        slot_id = self.make_slot(self.other_tutor)
        self.assertEqual(self.client.post(f"/availability/{slot_id}/delete").status_code, 403)
        self.assertIsNotNone(self.run_db(db.get_availability_slot, slot_id))


class RequestPageTests(PageTestCase):
    def setUp(self):
        super().setUp()
        self.login_as(self.tutee)

    def test_create_shows_matching_tutor(self):
        self.make_slot(self.tutor)  # Math, Tuesday 13:00-17:00
        data = {"subject": "Math", "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"}
        response = self.client.post("/requests", data=data, follow_redirects=True)
        self.assertIn("Tomas Reyes", self.html(response))

    def test_holiday_request_shows_warning_and_no_matches(self):
        self.make_slot(self.tutor)
        request_id = self.make_request(self.tutee)
        self.mock_is_holiday.return_value = True
        html = self.get_ok(f"/requests/{request_id}")
        self.assertIn("is a Philippine holiday", html)
        self.assertNotIn("Tomas Reyes", html)

    def test_invalid_date(self):
        data = {"subject": "Math", "date": "2027-02-30", "start_time": "14:00", "end_time": "15:00"}
        response = self.client.post("/requests", data=data)
        self.assertEqual(response.status_code, 400)
        self.assertIn("date must be a real date", self.html(response))

    def test_edit_cancel_delete(self):
        request_id = self.make_request(self.tutee)
        self.client.post(f"/requests/{request_id}/edit",
                         data={"subject": "English", "date": "2027-02-03",
                               "start_time": "10:00", "end_time": "11:00"})
        self.assertEqual(self.run_db(db.get_request, request_id)["subject"], "English")
        self.client.post(f"/requests/{request_id}/cancel")
        self.assertEqual(self.run_db(db.get_request, request_id)["status"], "cancelled")
        self.client.post(f"/requests/{request_id}/delete")
        self.assertIsNone(self.run_db(db.get_request, request_id))

    def test_other_tutees_request_is_refused(self):
        request_id = self.make_request(self.other_tutee)
        self.assertEqual(self.client.get(f"/requests/{request_id}").status_code, 403)
        self.assertEqual(self.client.post(f"/requests/{request_id}/delete").status_code, 403)

    def test_tutee_sees_only_own_requests(self):
        self.make_request(self.tutee, subject="Physics")
        self.make_request(self.other_tutee, subject="Chemistry")
        html = self.get_ok("/requests")
        self.assertIn("Physics", html.split("<tbody>")[1])
        self.assertNotIn("Chemistry", html.split("<tbody>")[1])


class SessionPageTests(PageTestCase):
    def setUp(self):
        super().setUp()
        self.login_as(self.tutor)

    def test_book_from_request(self):
        request_id = self.make_request(self.tutee)
        response = self.client.post("/sessions/new", data={"request_id": str(request_id),
                                                           "tutee_id": "", "date": ""})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.run_db(db.get_request, request_id)["status"], "matched")
        self.assertEqual(len(self.run_db(db.get_sessions, tutor_id=self.tutor)), 1)

    def test_clash_shows_409_message(self):
        self.make_session(self.tutor, self.other_tutee)  # 2027-02-02 14:00-15:00
        response = self.client.post("/sessions/new", data={
            "tutee_id": str(self.tutee), "date": "2027-02-02", "start_time": "14:30", "end_time": "15:30"})
        self.assertEqual(response.status_code, 409)
        self.assertIn("The tutor already has a session", self.html(response))

    def test_holiday_shows_400_message(self):
        self.mock_is_holiday.return_value = True
        response = self.client.post("/sessions/new", data={
            "tutee_id": str(self.tutee), "date": "2027-01-01", "start_time": "10:00", "end_time": "11:00"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("is a Philippine holiday", self.html(response))

    def test_complete_edit_cancel_delete(self):
        request_id = self.make_request(self.tutee, status="matched")
        session_id = self.make_session(self.tutor, self.tutee, request_id=request_id)
        self.client.post(f"/sessions/{session_id}/edit",
                         data={"date": "2027-02-02", "start_time": "14:00", "end_time": "15:30",
                               "status": "scheduled"})
        self.assertEqual(self.run_db(db.get_session, session_id)["end_time"], "15:30")
        self.client.post(f"/sessions/{session_id}/complete")
        self.assertEqual(self.run_db(db.get_session, session_id)["status"], "completed")

        other_id = self.make_session(self.tutor, self.tutee, date="2027-02-09", request_id=request_id)
        self.client.post(f"/sessions/{other_id}/cancel")
        self.assertEqual(self.run_db(db.get_session, other_id)["status"], "cancelled")
        self.assertEqual(self.run_db(db.get_request, request_id)["status"], "pending")  # Reopened.
        self.client.post(f"/sessions/{other_id}/delete")
        self.assertIsNone(self.run_db(db.get_session, other_id))

    def test_cannot_change_another_tutors_session(self):
        session_id = self.make_session(self.other_tutor, self.tutee)
        self.assertEqual(self.client.post(f"/sessions/{session_id}/complete").status_code, 403)

    def test_tutee_and_coordinator_view_only(self):
        self.make_session(self.tutor, self.tutee)
        self.make_session(self.other_tutor, self.other_tutee, date="2027-02-03")
        self.login_as(self.tutee)
        html = self.get_ok("/sessions")
        self.assertIn("Tomas Reyes", html)
        self.assertNotIn("Tina Cruz", html)
        self.assertNotIn("Delete", html)
        self.login_as(self.coordinator)
        html = self.get_ok("/sessions")
        self.assertIn("Tomas Reyes", html)
        self.assertIn("Tina Cruz", html)
