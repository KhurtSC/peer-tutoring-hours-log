"""Xendit hosted checkout for a completed tutoring session.

The browser is redirected to Xendit's hosted page; the secret key and any
payment credentials stay on the server. A return from that page is only a
hint: the service retrieves the checkout from Xendit before changing local
payment state.
"""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4
from urllib.parse import quote

import requests
from flask import current_app

from models.errors import NotFoundError
from services import db
from services.payment_rules import amount_due

API_URL = "https://api.xendit.co/sessions"
TIMEOUT_SECONDS = 8


class PaymentError(Exception):
    """A Xendit request failed; message is safe to show to a user."""

    def __init__(self, message="Online payment is not available right now. Please try again later."):
        super().__init__(message)
        self.message = message


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _secret_key():
    key = current_app.config.get("XENDIT_SECRET_KEY", "").strip()
    if not key:
        raise PaymentError("Online payments are not configured yet. Please try again later.")
    if not key.startswith("xnd_development_"):
        raise PaymentError("Payments are restricted to a Xendit test key for this project.")
    return key


def _request(method, url, **kwargs):
    try:
        response = requests.request(method, url, auth=(_secret_key(), ""),
                                    timeout=TIMEOUT_SECONDS, **kwargs)
    except requests.RequestException as error:
        raise PaymentError("Xendit is unavailable right now. Please try again later.") from error
    if not response.ok:
        # Do not forward provider response bodies or credentials to the browser.
        raise PaymentError("Xendit could not process the payment right now. Please try again later.")
    try:
        return response.json()
    except (ValueError, AttributeError) as error:
        raise PaymentError("Xendit returned an invalid response. Please try again later.") from error


def create_checkout(session_id, tutee_id, success_url, cancel_url):
    """Create a hosted checkout and persist its id and immutable amount."""
    amount = amount_due(session_id, tutee_id)
    payload = {
        # Keep the reference within Xendit's 64-character limit even for a
        # maximum-width SQLite integer session id.
        "reference_id": f"pt-{session_id}-{uuid4().hex}",
        "session_type": "PAY",
        "mode": "PAYMENT_LINK",
        "capture_method": "AUTOMATIC",
        # Xendit expects PHP major units; the app stores centavos.
        "amount": amount / 100,
        "currency": "PHP",
        "country": "PH",
        "allowed_payment_channels": ["CARDS", "GCASH", "QRPH"],
        "description": f"Peer tutoring session {session_id}",
        "success_return_url": success_url,
        "cancel_return_url": cancel_url,
    }
    body = _request("POST", API_URL, json=payload)
    checkout_id = body.get("payment_session_id") if isinstance(body, dict) else None
    checkout_url = body.get("payment_link_url") if isinstance(body, dict) else None
    if not checkout_id or not checkout_url:
        raise PaymentError("Xendit did not return a checkout link. Please try again later.")
    db.add_payment(session_id, amount, checkout_id, _now())
    return {"checkout_id": checkout_id, "checkout_url": checkout_url, "amount_centavos": amount}


def start_checkout(session_id, user_id, success_url, cancel_url):
    """Member 3 page contract: create a checkout and return its redirect URL."""
    return create_checkout(session_id, user_id, success_url, cancel_url)["checkout_url"]


def confirm_checkout(checkout_id, tutee_id):
    """Verify a checkout with Xendit and return ``paid``, ``pending`` or ``failed``.

    Redirect parameters are never accepted as evidence of payment. A paid
    result must be present in Xendit's retrieved session and match the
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
    if not isinstance(body, dict) or body.get("payment_session_id") != checkout_id:
        raise PaymentError("Xendit returned an invalid checkout. Please try again later.")
    if body.get("status") == "COMPLETED":
        try:
            paid_amount = Decimal(str(body.get("amount")))
        except (InvalidOperation, TypeError):
            raise PaymentError("Xendit returned an invalid payment amount.") from None
        expected_amount = Decimal(payment["amount_centavos"]) / Decimal(100)
        if paid_amount != expected_amount or body.get("currency") != "PHP":
            raise PaymentError("The Xendit payment amount did not match this session.")
        if db.mark_payment_paid(payment["id"], _now()):
            return "paid"
        # Another checkout for the same session may have completed first.
        return "paid" if db.is_session_paid(session["id"]) else "pending"

    if body.get("status") in {"EXPIRED", "CANCELED"}:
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
