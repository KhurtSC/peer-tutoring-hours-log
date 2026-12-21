import os
import tempfile
import unittest

from models.errors import ConflictError, NotFoundError, ValidationError
from services import db
from services.payment_rules import amount_due


class PaymentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        old = os.environ.get("DATABASE_PATH")
        self.addCleanup(lambda: os.environ.pop("DATABASE_PATH", None) if old is None
                        else os.environ.update(DATABASE_PATH=old))
        os.environ["DATABASE_PATH"] = os.path.join(folder.name, "test.db")
        db.init_db()
        self.tutor = self.make_user("tutor1", "tutor")
        self.tutee = self.make_user("tutee1", "tutee")
        db.set_tutor_price(self.tutor, 15000)

    def make_user(self, name, role):
        return db.add_user({"username": name, "full_name": name, "role": role,
                            "email": f"{name}@example.com", "password_hash": "x"})

    def make_session(self, end="14:30", status="completed"):
        return db.add_session({"tutor_id": self.tutor, "tutee_id": self.tutee,
                               "date": "2026-12-14", "start_time": "13:00",
                               "end_time": end, "status": status})

    def test_price_is_the_same_for_any_length(self):
        for end in ("13:30", "15:00"):
            self.assertEqual(amount_due(self.make_session(end=end), self.tutee), 15000)

    def test_other_user_cannot_pay(self):
        with self.assertRaises(NotFoundError):
            amount_due(self.make_session(), self.tutor)

    def test_unfinished_session_cannot_be_paid(self):
        with self.assertRaises(ValidationError):
            amount_due(self.make_session(status="scheduled"), self.tutee)

    def test_cannot_pay_twice(self):
        session = self.make_session()
        first = db.add_payment(session, 15000, "cs_1", "2026-12-21T10:00:00")
        second = db.add_payment(session, 15000, "cs_2", "2026-12-21T10:01:00")
        self.assertTrue(db.mark_payment_paid(first, "2026-12-21T10:02:00"))
        self.assertFalse(db.mark_payment_paid(second, "2026-12-21T10:03:00"))
        with self.assertRaises(ConflictError):
            amount_due(session, self.tutee)


if __name__ == "__main__":
    unittest.main()