"""Domain classes: constructors, access modifiers, inheritance and polymorphism."""

import unittest

from werkzeug.security import generate_password_hash

from models.errors import ValidationError
from models.session import Session
from models.user import Coordinator, Tutee, Tutor, User

# A fast hash method is fine in tests; the app itself uses the secure default.
FAST_HASH = generate_password_hash("secret123", method="pbkdf2:sha256:1000")


class UserTests(unittest.TestCase):
    def setUp(self):
        self.coordinator = Coordinator(1, "cora", "Cora Lim", "cora@example.com", FAST_HASH)
        self.tutor = Tutor(2, "tomas", "Tomas Reyes", "tomas@example.com", FAST_HASH)
        self.tutee = Tutee(3, "ella", "Ella Santos", "ella@example.com", FAST_HASH)

    def test_constructor_sets_fields_and_role(self):
        self.assertEqual(self.tutor.id, 2)
        self.assertEqual(self.tutor.username, "tomas")
        self.assertEqual(self.tutor.full_name, "Tomas Reyes")
        self.assertEqual(self.tutor.role, "tutor")
        self.assertEqual(self.coordinator.role, "coordinator")
        self.assertEqual(self.tutee.role, "tutee")

    def test_role_property_is_read_only(self):
        with self.assertRaises(AttributeError):
            self.tutor.role = "coordinator"

    def test_protected_field_is_reachable_by_convention(self):
        # One underscore is only a "please don't" sign; Python allows access.
        self.assertEqual(self.tutor._role, "tutor")

    def test_private_field_is_name_mangled(self):
        # Two underscores: the plain name does not exist outside the class.
        self.assertFalse(hasattr(self.tutor, "__password_hash"))
        with self.assertRaises(AttributeError):
            getattr(self.tutor, "__password_hash")
        self.assertTrue(hasattr(self.tutor, "_User__password_hash"))

    def test_check_password(self):
        self.assertTrue(self.tutor.check_password("secret123"))
        self.assertFalse(self.tutor.check_password("wrong-password"))

    def test_check_password_without_hash_is_false(self):
        # Boundary: a user built without a hash can never log in.
        self.assertFalse(Tutor(9, "nohash", "No Hash", "nohash@example.com").check_password(""))

    def test_to_dict_hides_password_hash(self):
        data = self.tutee.to_dict()
        self.assertEqual(data, {"id": 3, "username": "ella", "full_name": "Ella Santos",
                                "email": "ella@example.com", "role": "tutee"})
        self.assertNotIn(FAST_HASH, str(data))

    def test_subclasses_inherit_from_user(self):
        for user in (self.coordinator, self.tutor, self.tutee):
            self.assertIsInstance(user, User)

    def test_inherited_can_method_answers_per_role(self):
        # can() is defined once in User and inherited unchanged...
        self.assertIs(Tutor.can, User.can)
        self.assertIs(Coordinator.can, User.can)
        # ...yet it answers differently because ALLOWED_ACTIONS differs.
        self.assertTrue(self.coordinator.can("manage_users"))
        self.assertFalse(self.tutor.can("manage_users"))
        self.assertTrue(self.tutor.can("manage_sessions"))
        self.assertTrue(self.tutee.can("manage_requests"))
        self.assertFalse(self.tutee.can("manage_sessions"))

    def test_base_user_denies_everything(self):
        user = User(5, "plain", "Plain User", "plain@example.com", "tutee")
        self.assertFalse(user.can("manage_requests"))
        self.assertFalse(user.can_view_request({"tutee_id": 5, "status": "pending"}))
        self.assertFalse(user.can_view_session({"tutor_id": 5, "tutee_id": 5}))
        self.assertEqual(user.dashboard_name(), "Dashboard")

    def test_overridden_dashboard_name_differs_per_subclass(self):
        self.assertIsNot(Tutor.dashboard_name, User.dashboard_name)
        names = {user.dashboard_name() for user in (self.coordinator, self.tutor, self.tutee)}
        self.assertEqual(names, {"Coordinator Dashboard", "Tutor Dashboard", "Tutee Dashboard"})

    def test_overridden_can_view_request(self):
        own = {"tutee_id": 3, "status": "matched"}
        open_request = {"tutee_id": 99, "status": "pending"}
        self.assertTrue(self.coordinator.can_view_request(own))
        self.assertTrue(self.tutee.can_view_request(own))
        self.assertFalse(self.tutee.can_view_request(open_request))
        self.assertTrue(self.tutor.can_view_request(open_request))
        self.assertFalse(self.tutor.can_view_request(own))  # Not pending.

    def test_overridden_can_view_session(self):
        session_row = {"tutor_id": 2, "tutee_id": 3}
        self.assertTrue(self.coordinator.can_view_session(session_row))
        self.assertTrue(self.tutor.can_view_session(session_row))
        self.assertTrue(self.tutee.can_view_session(session_row))
        other_row = {"tutor_id": 20, "tutee_id": 30}
        self.assertFalse(self.tutor.can_view_session(other_row))
        self.assertFalse(self.tutee.can_view_session(other_row))

    def test_from_row_builds_the_right_subclass(self):
        expected = {"coordinator": Coordinator, "tutor": Tutor, "tutee": Tutee}
        for role, user_class in expected.items():
            row = {"id": 1, "username": "someone", "full_name": "Some One", "email": "a@example.com",
                   "password_hash": FAST_HASH, "role": role}
            self.assertIsInstance(User.from_row(row), user_class)

    def test_from_row_unknown_role(self):
        with self.assertRaises(ValueError):
            User.from_row({"id": 1, "username": "xy", "full_name": "X Y", "email": "x@example.com",
                           "role": "admin"})


class SessionTests(unittest.TestCase):
    def make(self, start_time, end_time):
        return Session(1, None, 2, 3, "2027-02-02", start_time, end_time, "completed")

    def test_duration_hours_normal(self):
        self.assertEqual(self.make("13:00", "14:30").duration_hours(), 1.5)

    def test_duration_hours_one_minute_boundary(self):
        self.assertAlmostEqual(self.make("13:00", "13:01").duration_hours(), 1 / 60)

    def test_duration_hours_whole_day_boundary(self):
        self.assertAlmostEqual(self.make("00:00", "23:59").duration_hours(), 23 + 59 / 60)

    def test_end_equal_to_start_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.make("13:00", "13:00")

    def test_end_before_start_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.make("15:00", "14:00")

    def test_to_dict_rounds_duration(self):
        data = self.make("13:00", "14:20").to_dict()
        self.assertEqual(data["duration_hours"], 1.33)
        self.assertEqual(data["status"], "completed")

    def test_from_row(self):
        row = {"id": 7, "request_id": 4, "tutor_id": 2, "tutee_id": 3, "date": "2027-02-02",
               "start_time": "09:00", "end_time": "11:00", "status": "scheduled"}
        session = Session.from_row(row)
        self.assertEqual(session.id, 7)
        self.assertEqual(session.duration_minutes(), 120)


if __name__ == "__main__":
    unittest.main()
