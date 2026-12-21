"""Xendit checkout creation and server-side payment verification."""

from unittest.mock import Mock, patch

from models.errors import ConflictError, NotFoundError, ValidationError
from services import db, payments
from tests.base import ApiTestCase


class PaymentTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.app.config["XENDIT_SECRET_KEY"] = "xnd_development_unit_test_only"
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
        checkout_id = "ps-test-123456789012345678901234"
        request.return_value = self.reply({
            "payment_session_id": checkout_id,
            "payment_link_url": f"https://checkout-staging.xendit.co/sessions/{checkout_id}",
        })
        result = self.run_service(payments.create_checkout, self.session_id, self.tutee,
                                  "https://example.test/success",
                                  "https://example.test/cancel")

        self.assertEqual(result["checkout_id"], checkout_id)
        self.assertEqual(result["amount_centavos"], 12500)
        request.assert_called_once()
        args, kwargs = request.call_args
        self.assertEqual(args[:2], ("POST", payments.API_URL))
        self.assertEqual(kwargs["auth"], ("xnd_development_unit_test_only", ""))
        payload = kwargs["json"]
        self.assertEqual((payload["amount"], payload["currency"], payload["country"]),
                         (125.0, "PHP", "PH"))
        self.assertEqual(payload["session_type"], "PAY")
        self.assertEqual(payload["mode"], "PAYMENT_LINK")
        self.assertLessEqual(len(payload["reference_id"]), 64)
        self.assertEqual(payload["capture_method"], "AUTOMATIC")
        self.assertEqual(payload["allowed_payment_channels"], ["CARDS", "GCASH", "QRPH"])
        saved = self.run_db(db.get_payment_by_checkout, checkout_id)
        self.assertEqual(saved["status"], "pending")

    @patch("services.payments.requests.request")
    def test_redirect_alone_does_not_mark_payment_paid(self, request):
        checkout_id = "ps-test-pending123456789012345678"
        self.run_db(db.add_payment, self.session_id, 12500, checkout_id, "2026-12-20T00:00:00+00:00")
        request.return_value = self.reply({"payment_session_id": checkout_id,
                                           "status": "ACTIVE", "amount": 125.0, "currency": "PHP"})

        self.assertEqual(self.run_service(payments.confirm_checkout, checkout_id, self.tutee), "pending")
        self.assertFalse(self.run_db(db.is_session_paid, self.session_id))

    @patch("services.payments.requests.request")
    def test_verified_completed_session_marks_payment_paid_idempotently(self, request):
        checkout_id = "ps-test-paid1234567890123456789"
        self.run_db(db.add_payment, self.session_id, 12500, checkout_id, "2026-12-20T00:00:00+00:00")
        request.return_value = self.reply({"payment_session_id": checkout_id,
                                           "status": "COMPLETED", "amount": 125.0, "currency": "PHP"})

        self.assertEqual(self.run_service(payments.confirm_checkout, checkout_id, self.tutee), "paid")
        self.assertTrue(self.run_db(db.is_session_paid, self.session_id))
        saved = self.run_db(db.get_payment_by_checkout, checkout_id)
        self.assertEqual(saved["status"], "paid")
        self.assertIsNotNone(saved["paid_at"])
        self.assertEqual(self.run_service(payments.confirm_checkout, checkout_id, self.tutee), "paid")
        request.assert_called_once()

    @patch("services.payments.requests.request")
    def test_expired_or_cancelled_checkout_is_failed(self, request):
        checkout_id = "ps-test-expired1234567890123456"
        self.run_db(db.add_payment, self.session_id, 12500, checkout_id, "2026-12-20T00:00:00+00:00")
        request.return_value = self.reply({"payment_session_id": checkout_id,
                                           "status": "EXPIRED", "amount": 125.0, "currency": "PHP"})

        self.assertEqual(self.run_service(payments.confirm_checkout, checkout_id, self.tutee), "failed")
        self.assertEqual(self.run_db(db.get_payment_by_checkout, checkout_id)["status"], "failed")

    @patch("services.payments.requests.request")
    def test_wrong_amount_is_never_accepted_as_paid(self, request):
        checkout_id = "ps-test-amount123456789012345678"
        self.run_db(db.add_payment, self.session_id, 12500, checkout_id, "2026-12-20T00:00:00+00:00")
        request.return_value = self.reply({"payment_session_id": checkout_id,
                                           "status": "COMPLETED", "amount": 1, "currency": "PHP"})

        with self.assertRaises(payments.PaymentError):
            self.run_service(payments.confirm_checkout, checkout_id, self.tutee)
        self.assertFalse(self.run_db(db.is_session_paid, self.session_id))

    @patch("services.payments.requests.request")
    def test_provider_failure_has_a_safe_friendly_error(self, request):
        request.side_effect = payments.requests.Timeout("slow")
        with self.assertRaisesRegex(payments.PaymentError, "unavailable"):
            self.run_service(payments.create_checkout, self.session_id, self.tutee,
                             "https://example.test/success", "https://example.test/cancel")

    def test_already_paid_session_cannot_start_another_checkout(self):
        payment_id = self.run_db(db.add_payment, self.session_id, 12500,
                                 "ps-test-done123456789012345678", "2026-12-20T00:00:00+00:00")
        self.run_db(db.mark_payment_paid, payment_id, "2026-12-20T00:01:00+00:00")
        with self.assertRaises(ConflictError):
            self.run_service(payments.amount_due, self.session_id, self.tutee)

    def test_live_key_is_rejected_for_this_demo(self):
        self.app.config["XENDIT_SECRET_KEY"] = "xnd_production_not_allowed"
        with self.assertRaisesRegex(payments.PaymentError, "test key"):
            self.run_service(payments.create_checkout, self.session_id, self.tutee,
                             "https://example.test/success", "https://example.test/cancel")
