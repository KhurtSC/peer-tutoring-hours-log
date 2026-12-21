"""PayMongo checkout creation and server-side payment verification."""

from unittest.mock import Mock, patch

from models.errors import ConflictError, NotFoundError, ValidationError
from services import db, payments
from tests.base import ApiTestCase


class PaymentTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.app.config["PAYMONGO_SECRET_KEY"] = "sk_test_unit_test_only"
        self.session_id = self.make_session(self.tutor, self.tutee, status="completed")
        self.run_db(db.set_tutor_price, self.tutor, 12500)

    @staticmethod
    def reply(body, status_code=200):
        response = Mock()
        response.ok = 200 <= status_code < 300
        response.status_code = status_code
        response.json.return_value = body
        return response

    def run_service(self, function, *args, **kwargs):
        with self.app.app_context():
            return function(*args, **kwargs)

    def test_amount_due_checks_owner_completion_and_price(self):
        self.assertEqual(self.run_service(payments.amount_due, self.session_id, self.tutee), 12500)
        with self.assertRaises(NotFoundError):
            self.run_service(payments.amount_due, self.session_id, self.other_tutee)
        with self.assertRaises(NotFoundError):
            self.run_service(payments.amount_due, 9999, self.tutee)

        scheduled = self.make_session(self.tutor, self.tutee, status="scheduled")
        with self.assertRaises(ValidationError):
            self.run_service(payments.amount_due, scheduled, self.tutee)

        no_price = self.make_session(self.other_tutor, self.tutee, status="completed")
        with self.assertRaises(ValidationError):
            self.run_service(payments.amount_due, no_price, self.tutee)

    @patch("services.payments.requests.request")
    def test_checkout_is_created_remotely_then_saved_as_pending(self, request):
        request.return_value = self.reply({"data": {"id": "cs_test_123", "attributes": {
            "checkout_url": "https://checkout.paymongo.com/cs_test_123"}}})
        result = self.run_service(payments.create_checkout, self.session_id, self.tutee,
                                  "https://example.test/success",
                                  "https://example.test/cancel")

        self.assertEqual(result["checkout_id"], "cs_test_123")
        self.assertEqual(result["amount_centavos"], 12500)
        request.assert_called_once()
        args, kwargs = request.call_args
        self.assertEqual(args[:2], ("POST", payments.API_URL))
        self.assertEqual(kwargs["auth"], ("sk_test_unit_test_only", ""))
        item = kwargs["json"]["data"]["attributes"]["line_items"][0]
        self.assertEqual((item["amount"], item["currency"]), (12500, "PHP"))
        saved = self.run_db(db.get_payment_by_checkout, "cs_test_123")
        self.assertEqual(saved["status"], "pending")

    @patch("services.payments.requests.request")
    def test_redirect_alone_does_not_mark_payment_paid(self, request):
        self.run_db(db.add_payment, self.session_id, 12500, "cs_test_pending", "2026-12-20T00:00:00+00:00")
        request.return_value = self.reply({"data": {"id": "cs_test_pending", "attributes": {
            "status": "active", "payments": []}}})

        self.assertEqual(self.run_service(payments.confirm_checkout, "cs_test_pending", self.tutee), "pending")
        self.assertFalse(self.run_db(db.is_session_paid, self.session_id))

    @patch("services.payments.requests.request")
    def test_verified_paid_payment_marks_session_paid_idempotently(self, request):
        self.run_db(db.add_payment, self.session_id, 12500, "cs_test_paid", "2026-12-20T00:00:00+00:00")
        paid = {"data": {"id": "cs_test_paid", "attributes": {"status": "active", "payments": [
            {"id": "pay_test_1", "attributes": {"status": "paid", "amount": 12500, "currency": "PHP"}}
        ]}}}
        request.return_value = self.reply(paid)

        self.assertEqual(self.run_service(payments.confirm_checkout, "cs_test_paid", self.tutee), "paid")
        self.assertTrue(self.run_db(db.is_session_paid, self.session_id))
        saved = self.run_db(db.get_payment_by_checkout, "cs_test_paid")
        self.assertEqual(saved["status"], "paid")
        self.assertIsNotNone(saved["paid_at"])
        # A refreshed success page can safely show the same result.
        self.assertEqual(self.run_service(payments.confirm_checkout, "cs_test_paid", self.tutee), "paid")
        request.assert_called_once()

    @patch("services.payments.requests.request")
    def test_expired_checkout_is_failed_but_active_checkout_is_not(self, request):
        self.run_db(db.add_payment, self.session_id, 12500, "cs_test_expired", "2026-12-20T00:00:00+00:00")
        request.return_value = self.reply({"data": {"id": "cs_test_expired", "attributes": {
            "status": "expired", "payments": []}}})

        self.assertEqual(self.run_service(payments.confirm_checkout, "cs_test_expired", self.tutee), "failed")
        self.assertEqual(self.run_db(db.get_payment_by_checkout, "cs_test_expired")["status"], "failed")

    @patch("services.payments.requests.request")
    def test_wrong_amount_is_never_accepted_as_paid(self, request):
        self.run_db(db.add_payment, self.session_id, 12500, "cs_test_amount", "2026-12-20T00:00:00+00:00")
        request.return_value = self.reply({"data": {"id": "cs_test_amount", "attributes": {"payments": [
            {"attributes": {"status": "paid", "amount": 1, "currency": "PHP"}}
        ]}}})

        with self.assertRaises(payments.PaymentError):
            self.run_service(payments.confirm_checkout, "cs_test_amount", self.tutee)
        self.assertFalse(self.run_db(db.is_session_paid, self.session_id))

    @patch("services.payments.requests.request")
    def test_provider_failure_has_a_safe_friendly_error(self, request):
        request.side_effect = payments.requests.Timeout("slow")
        with self.assertRaisesRegex(payments.PaymentError, "unavailable"):
            self.run_service(payments.create_checkout, self.session_id, self.tutee,
                             "https://example.test/success", "https://example.test/cancel")

    def test_already_paid_session_cannot_start_another_checkout(self):
        payment_id = self.run_db(db.add_payment, self.session_id, 12500, "cs_test_done", "2026-12-20T00:00:00+00:00")
        self.run_db(db.mark_payment_paid, payment_id, "2026-12-20T00:01:00+00:00")
        with self.assertRaises(ConflictError):
            self.run_service(payments.amount_due, self.session_id, self.tutee)

    def test_live_key_is_rejected_for_this_demo(self):
        self.app.config["PAYMONGO_SECRET_KEY"] = "sk_live_not_allowed"
        with self.assertRaisesRegex(payments.PaymentError, "test key"):
            self.run_service(payments.create_checkout, self.session_id, self.tutee,
                             "https://example.test/success", "https://example.test/cancel")\n