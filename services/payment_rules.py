"""Who can pay for a session, and how much."""

from models.errors import ConflictError, NotFoundError, ValidationError
from services import db


def amount_due(session_id, user_id):
    """Return the amount in centavos, or raise if this user cannot pay."""
    row = db.get_session(session_id)
    # Someone else's session looks the same as a missing one.
    if row is None or row["tutee_id"] != user_id:
        raise NotFoundError(f"Session {session_id} was not found.")
    if row["status"] != "completed":
        raise ValidationError("Only a completed session can be paid.")
    if db.is_session_paid(session_id):
        raise ConflictError("This session is already paid.")
    price = db.get_tutor_price(row["tutor_id"])
    if price is None:
        raise ValidationError("The tutor has not set a price yet.")
    return price  # Flat price per session, whatever its length.