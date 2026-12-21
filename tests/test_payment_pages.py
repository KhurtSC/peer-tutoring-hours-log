"""Payment pages: tutor pricing, Pay, Paid/Unpaid labels and return routes.
Xendit (services/payments.py) is always faked."""

from unittest.mock import patch

from services import db, payments
from tests.base import ApiTestCase


class PaymentPageTestCase(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.run_db(db.set_tutor_price, self.tutor, 15000)
        self.session = self.make_session(self.tutor, self.tutee, status="completed")

    def html(self, response):
        return response.get_data(as_text=True)

    def add_payment(self, checkout_id="ps_test_1"):
        return self.run_db(db.add_payment, self.session, 15000, checkout_id, "2026-12-21T10:00:00")

    def mark_paid(self, payment_id):
        return self.run_db(db.mark_payment_paid, payment_id, "2026-12-21T10:05:00")

    def follow(self, response):
        """The page a redirect leads to, with its flashed message."""
        self.assertEqual(response.status_code, 302)
        return self.html(self.client.get(response.headers["Location"]))


class PriceTests(PaymentPageTestCase):
    def test_tutor_sees_and_changes_price(self):
        self.login_as(self.tutor)
        self.assertIn("₱150.00", self.html(self.client.get("/availability")))
        page = self.follow(self.client.post("/availability/price", data={"price": "200.50"}))
        self.assertIn("Price per session saved.", page)
        self.assertEqual(self.run_db(db.get_tutor_price, self.tutor), 20050)

    def test_bad_prices_are_refused(self):
        self.login_as(self.tutor)
        for text, message in (("99.99", "at least ₱100"), ("abc", "number of pesos"),
                              ("", "number of pesos"), ("150.555", "number of pesos"),
                              ("NaN", "number of pesos"), ("1000000", "at most")):
            with self.subTest(price=text):
                page = self.follow(self.client.post("/availability/price", data={"price": text}))
                self.assertIn(message, page)
                self.assertEqual(self.run_db(db.get_tutor_price, self.tutor), 15000)

    def test_only_tutors_set_prices(self):
        self.login_as(self.tutee)
        self.assertEqual(self.client.post("/availability/price", data={"price": "150"}).status_code, 403)

    def test_new_tutor_is_told_to_set_a_price(self):
        self.login_as(self.other_tutor)
        self.assertIn("You have not set a price yet", self.html(self.client.get("/availability")))


class LabelTests(PaymentPageTestCase):
    def test_tutee_sees_pay_button_and_unpaid(self):
        self.login_as(self.tutee)
        page = self.html(self.client.get("/sessions"))
        self.assertIn("Unpaid", page)
        self.assertIn("Pay ₱150.00", page)

    def test_paid_session_has_label_and_no_button(self):
        self.mark_paid(self.add_payment())
        self.login_as(self.tutee)
        page = self.html(self.client.get("/sessions"))
        self.assertIn('badge paid">Paid', page)
        self.assertNotIn("Pay ₱", page)

    def test_tutor_sees_label_but_no_button(self):
        self.login_as(self.tutor)
        page = self.html(self.client.get("/sessions"))
        self.assertIn("Unpaid", page)
        self.assertNotIn("Pay ₱", page)

    def test_scheduled_session_has_no_pay_button(self):
        self.run_db(db.delete_session, self.session)
        self.make_session(self.tutor, self.tutee, status="scheduled")
        self.login_as(self.tutee)
        page = self.html(self.client.get("/sessions"))
        self.assertNotIn("Pay ₱", page)
        self.assertNotIn("Unpaid", page)

    def test_no_price_means_no_button(self):
        self.run_db(db.delete_session, self.session)
        self.make_session(self.other_tutor, self.tutee, status="completed")
        self.login_as(self.tutee)
        page = self.html(self.client.get("/sessions"))
        self.assertIn("Tutor has not set a price", page)
        self.assertNotIn("Pay ₱", page)


class PayRouteTests(PaymentPageTestCase):
    @patch("services.payments.start_checkout", return_value="https://checkout-staging.xendit.co/sessions/ps-test")
    def test_pay_sends_tutee_to_checkout(self, start):
        self.login_as(self.tutee)
        response = self.client.post(f"/sessions/{self.session}/pay")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"],
                         "https://checkout-staging.xendit.co/sessions/ps-test")
        session_id, user_id, success_url, cancel_url = start.call_args.args
        self.assertEqual((session_id, user_id), (self.session, self.tutee))
        self.assertTrue(success_url.endswith(f"/sessions/{self.session}/pay/success"))
        self.assertTrue(cancel_url.endswith(f"/sessions/{self.session}/pay/cancel"))

    @patch("services.payments.start_checkout",
           side_effect=payments.PaymentError("Online payment is not available right now."))
    def test_xendit_down_shows_friendly_message(self, start):
        self.login_as(self.tutee)
        page = self.follow(self.client.post(f"/sessions/{self.session}/pay"))
        self.assertIn("Online payment is not available right now.", page)

    def test_missing_xendit_key_shows_setup_message(self):
        self.login_as(self.tutee)
        page = self.follow(self.client.post(f"/sessions/{self.session}/pay"))
        self.assertIn("not configured yet", page)

    @patch("services.payments.start_checkout")
    def test_rules_are_checked_before_xendit(self, start):
        self.mark_paid(self.add_payment())
        self.login_as(self.tutee)
        self.assertIn("already paid", self.follow(self.client.post(f"/sessions/{self.session}/pay")))
        self.login_as(self.other_tutee)
        self.assertIn("was not found", self.follow(self.client.post(f"/sessions/{self.session}/pay")))
        start.assert_not_called()

    def test_tutor_cannot_pay(self):
        self.login_as(self.tutor)
        self.assertEqual(self.client.post(f"/sessions/{self.session}/pay").status_code, 403)


class ReturnRouteTests(PaymentPageTestCase):
    def test_success_confirms_with_xendit(self):
        payment = self.add_payment()

        def confirm(payment_id):
            self.mark_paid(payment_id)
            return "paid"

        self.login_as(self.tutee)
        with patch("services.payments.confirm_payment", side_effect=confirm) as fake:
            page = self.follow(self.client.get(f"/sessions/{self.session}/pay/success"))
        fake.assert_called_once_with(payment)
        self.assertIn("Payment received", page)

    def test_refresh_after_paying_is_not_an_error(self):
        self.mark_paid(self.add_payment())
        self.login_as(self.tutee)
        with patch("services.payments.confirm_payment") as fake:
            page = self.follow(self.client.get(f"/sessions/{self.session}/pay/success"))
        fake.assert_not_called()
        self.assertIn("This session is paid", page)

    def test_failed_payment(self):
        payment = self.add_payment()

        def confirm(payment_id):
            self.run_db(db.mark_payment_failed, payment_id)
            return "failed"

        self.login_as(self.tutee)
        with patch("services.payments.confirm_payment", side_effect=confirm):
            page = self.follow(self.client.get(f"/sessions/{self.session}/pay/success"))
        self.assertIn("did not go through", page)

    def test_still_pending(self):
        self.add_payment()
        self.login_as(self.tutee)
        with patch("services.payments.confirm_payment", return_value="pending"):
            page = self.follow(self.client.get(f"/sessions/{self.session}/pay/success"))
        self.assertIn("still being processed", page)

    def test_xendit_down_on_return(self):
        self.add_payment()
        self.login_as(self.tutee)
        with patch("services.payments.confirm_payment", side_effect=payments.PaymentError("Xendit is down.")):
            page = self.follow(self.client.get(f"/sessions/{self.session}/pay/success"))
        self.assertIn("could not confirm your payment yet", page)

    def test_cancel(self):
        self.login_as(self.tutee)
        page = self.follow(self.client.get(f"/sessions/{self.session}/pay/cancel"))
        self.assertIn("You were not charged", page)

    def test_other_users_session_is_not_found(self):
        self.login_as(self.other_tutee)
        for path in ("success", "cancel"):
            self.assertEqual(self.client.get(f"/sessions/{self.session}/pay/{path}").status_code, 404)
