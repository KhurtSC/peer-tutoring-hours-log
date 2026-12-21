"""PayMongo hosted checkout for a completed tutoring session.

The browser is redirected to PayMongo's hosted page; the secret key and any
payment credentials stay on the server. A return from that page is only a
hint: the service retrieves the checkout from PayMongo before changing local
payment state.
"""

from datetime import datetime, timezone
from urllib.parse import quote

import requests
from flask import current_app

from models.errors import NotFoundError
from services import db
from services.payment_rules import amount_due

API_URL = "https://api.paymongo.com/v2/checkout_sessions"
TIMEOUT_SECONDS = 8


class PaymentError(Exception):
    """A PayMongo request failed; message is safe to show to a user."""

    def __init__(self, message="Online payment is not available right now. Please try again later."):
        super().__init__(message)
        self.message = message


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _secret_key():
    key = current_app.config.get("PAYMONGO_SECRET_KEY", "").strip()
    if not key:
        raise PaymentError("Online payments are not configured yet. Please try again later.")
    if not key.startswith("sk_test_"):
        raise PaymentError("Payments are restricted to a PayMongo test key for this project.")
    return key


def _request(method, url, **kwargs):
    try:
        response = requests.request(method, url, auth=(_secret_key(), ""),
                                    timeout=TIMEOUT_SECONDS, **kwargs)
    except requests.RequestException as error:
        raise PaymentError("PayMongo is unavailable right now. Please try again later.") from error
    if not response.ok:
        # Do not forward provider response bodies or credentials to the browser.
        raise PaymentError("PayMongo could not process the payment right now. Please try again later.")
    try:
        return response.json()
    except (ValueError, AttributeError) as error:
        raise PaymentError("PayMongo returned an invalid response. Please try again later.") from error


def create_checkout(session_id, tutee_id, success_url, cancel_url):
    """Create a hosted checkout and persist its id and immutable amount."""
    amount = amount_due(session_id, tutee_id)
    payload = {
        "data": {"attributes": {
            "line_items": [{
                "currency": "PHP",
                "amount": amount,
                "name": f"Peer tutoring session {session_id}",
                "quantity": 1,
            }],
            "payment_method_types": ["card", "gcash", "qrph"],
            "success_url": success_url,
            "cancel_url": cancel_url,
            "reference_number": f"tutoring-session-{session_id}",
            "metadata": {"session_id": str(session_id), "tutee_id": str(tutee_id)},
        }},
    }
    body = _request("POST", API_URL, json=payload)
    data = body.get("data") if isinstance(body, dict) else None
    attributes = data.get("attributes", {}) if isinstance(data, dict) else {}
    checkout_id = data.get("id") if isinstance(data, dict) else None
    checkout_url = attributes.get("checkout_url")
    if not checkout_id or not checkout_url:
        raise PaymentError("PayMongo did not return a checkout link. Please try again later.")
    db.add_payment(session_id, amount, checkout_id, _now())
    return {"checkout_id": checkout_id, "checkout_url": checkout_url, "amount_centavos": amount}


def start_checkout(session_id, user_id, success_url, cancel_url):
    """Member 3 page contract: create a checkout and return its redirect URL."""
    return create_checkout(session_id, user_id, success_url, cancel_url)["checkout_url"]


def confirm_checkout(checkout_id, tutee_id):
    """Verify a checkout with PayMongo and return ``paid``, ``pending`` or ``failed``.

    Redirect parameters are never accepted as evidence of payment. A paid
    result must be present in PayMongo's retrieved checkout and match the
    amount saved when the checkout was created.
    """
    payment = db.get_payment_by_checkout(checkout_id)
    if payment is None:
        raise NotFoundError("Payment not found.")
    session = db.get_session(payment["session_id"])
    if session is None or session["tutee_id"] != tutee_id:
        raise NotFoundError("Payment not found.")
    if db.is_session_paid(session["id"]):
        return "paid"

    body = _request("GET", f"{API_URL}/{quote(checkout_id, safe='')}")
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict) or data.get("id") != checkout_id:
        raise PaymentError("PayMongo returned an invalid checkout. Please try again later.")
    attributes = data.get("attributes") or {}
    payments = attributes.get("payments") or []
    paid_payment = next((item for item in payments
                         if (item.get("attributes") or {}).get("status") == "paid"), None)
    if paid_payment is not None:
        paid_attributes = paid_payment.get("attributes") or {}
        if (paid_attributes.get("amount") != payment["amount_centavos"]
                or paid_attributes.get("currency") != "PHP"):
            raise PaymentError("The PayMongo payment amount did not match this session.")
        if db.mark_payment_paid(payment["id"], _now()):
            return "paid"
        # Another checkout for the same session may have completed first.
        return "paid" if db.is_session_paid(session["id"]) else "pending"

    if attributes.get("status") == "expired":
        db.mark_payment_failed(payment["id"])
        return "failed"
    # An active checkout can still be paid, including after a failed attempt.
    return "pending"


def confirm_payment(payment_id):
    """Member 3 page contract: verify one pending local payment by its id."""
    payment = db.get_payment(payment_id)
    if payment is None:
        raise NotFoundError("Payment not found.")
    session = db.get_session(payment["session_id"])
    if session is None:
        raise NotFoundError("Payment not found.")
    return confirm_checkout(payment["checkout_id"], session["tutee_id"])
