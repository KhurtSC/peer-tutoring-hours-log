"""PayMongo checkout. Member 2 owns this file.

PLACEHOLDER written by Member 3 so the pages can be built and tested first.
Member 2: replace the inside of these functions, but keep their names,
arguments and return values, because pages.py calls them:

    start_checkout(session_id, user_id, success_url, cancel_url) -> checkout URL
        Calls payment_rules.amount_due (which may raise NotFoundError,
        ValidationError or ConflictError), creates the PayMongo checkout,
        saves it with db.add_payment, and returns the URL to send the tutee to.

    confirm_payment(payment_id) -> "paid", "failed" or "pending"
        Asks PayMongo about the payment's checkout and marks it with
        db.mark_payment_paid / db.mark_payment_failed.

Both raise PaymentError when PayMongo cannot be reached or is not set up;
the pages show its message instead of crashing.
"""


class PaymentError(Exception):
    def __init__(self, message="Online payment is not available right now. Please try again later."):
        super().__init__(message)
        self.message = message


def start_checkout(session_id, user_id, success_url, cancel_url):
    raise PaymentError("Online payment is not set up on this server yet.")


def confirm_payment(payment_id):
    raise PaymentError("Online payment is not set up on this server yet.")
