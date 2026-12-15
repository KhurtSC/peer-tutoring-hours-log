"""Rules for users and session bookings, shared by the JSON API and the pages.

These used to live in api.py. They moved here so the browser forms
(pages.py) and the API (api.py) run exactly the same checks: one copy of
each rule, so the two can never drift apart.

Every function raises an AppError subclass (models/errors.py) on a problem.
"""

from werkzeug.security import generate_password_hash

from models.errors import ConflictError, NotFoundError, ScheduleConflictError, ValidationError
from services import db, google_sync, holidays
from services.matching import overlaps
from services.validation import clean_id, validate_session, validate_user


# ---------------------------------------------------------------- users

def check_unique(cleaned, user_id=None):
    """409 if another user already has this username or email."""
    existing = db.get_user_by_username(cleaned["username"])
    if existing and existing["id"] != user_id:
        raise ConflictError(f"The username {cleaned['username']} is already taken.")
    existing = db.get_user_by_email(cleaned["email"])
    if existing and existing["id"] != user_id:
        raise ConflictError(f"The email {cleaned['email']} is already registered.")


def create_user(data):
    """Validate, check for duplicates, hash the password and save. Returns the new id."""
    cleaned = validate_user(data, password_required=True)
    check_unique(cleaned)
    cleaned["password_hash"] = generate_password_hash(cleaned.pop("password"))
    return db.add_user(cleaned)


def update_user(existing, changes):
    """Apply changes to an existing user row. A blank password keeps the old one."""
    cleaned = validate_user({**existing, **changes}, password_required=False)
    if cleaned["role"] != existing["role"]:
        # A tutor's availability and sessions would no longer make sense.
        raise ValidationError("A user's role cannot be changed. Create a new user instead.")
    check_unique(cleaned, existing["id"])
    if "password" in cleaned:
        cleaned["password_hash"] = generate_password_hash(cleaned.pop("password"))
    db.update_user(existing["id"], cleaned)


# ---------------------------------------------------------------- sessions

def check_booking(booking, ignore_session_id=None):
    """Rules every session booking must pass. Raises on the first problem."""
    tutee = db.get_user(booking["tutee_id"])
    if tutee is None or tutee["role"] != "tutee":
        raise ValidationError("tutee_id must belong to a tutee.")
    if booking["status"] == "cancelled":
        return  # A cancelled session takes up no time, so no clash or holiday check.

    if holidays.is_holiday(booking["date"]):
        raise ValidationError(f"{booking['date']} is a Philippine holiday. Please pick another date.")

    # Course topic: for loop with continue
    for other in db.get_sessions():
        if other["id"] == ignore_session_id or other["status"] == "cancelled":
            continue  # Skip the session being edited, and cancelled ones.
        same_tutor = other["tutor_id"] == booking["tutor_id"]
        same_tutee = other["tutee_id"] == booking["tutee_id"]
        if (same_tutor or same_tutee) and overlaps(booking, other):
            who = "tutor" if same_tutor else "tutee"
            raise ScheduleConflictError(
                f"The {who} already has a session on {other['date']} "
                f"from {other['start_time']} to {other['end_time']}."
            )


def reopen_request(session_row):
    """When a session is cancelled or deleted, its request goes back to
    'pending' so it can be matched again."""
    if session_row["request_id"] and db.get_request(session_row["request_id"]):
        db.update_request_status(session_row["request_id"], "pending")


def book_session(row, tutor_id):
    """Book a session for tutor_id, optionally from a request. Returns the new id.

    With a request_id, the tutee, date and times default to the request's
    values, and the request becomes 'matched'.
    """
    tutoring_request = None
    if row.get("request_id") not in (None, ""):
        request_id = clean_id(row["request_id"], "request_id")
        tutoring_request = db.get_request(request_id)
        if tutoring_request is None:
            raise NotFoundError(f"Request {request_id} was not found.")
        if tutoring_request["status"] == "matched":
            raise ConflictError(f"Request {request_id} is already matched.")
        if tutoring_request["status"] == "cancelled":
            raise ValidationError(f"Request {request_id} was cancelled.")
        # Course topic: dictionaries (dict comprehension)
        defaults = {field: tutoring_request[field]
                    for field in ("tutee_id", "date", "start_time", "end_time")}
        row = {**defaults, **row, "request_id": request_id}

    cleaned = validate_session(row)
    if tutoring_request and cleaned["tutee_id"] != tutoring_request["tutee_id"]:
        raise ValidationError("tutee_id must match the tutee who made the request.")
    cleaned["tutor_id"] = tutor_id
    check_booking(cleaned)

    new_id = db.add_session(cleaned)
    if tutoring_request and cleaned["status"] != "cancelled":
        db.update_request_status(tutoring_request["id"], "matched")
    google_sync.sync_session(new_id)  # Copies it to connected Google Calendars; never raises.
    return new_id


def change_session(existing, changes):
    """Edit a session. Who and which request stay fixed; to change them,
    delete the session and book again."""
    merged = {**existing, **changes,
              "request_id": existing["request_id"], "tutee_id": existing["tutee_id"]}
    cleaned = validate_session(merged)
    if existing["status"] == "cancelled" and cleaned["status"] != "cancelled":
        # Its request may already be booked with another tutor.
        raise ValidationError("A cancelled session cannot be reopened. Book a new one instead.")
    cleaned["tutor_id"] = existing["tutor_id"]
    check_booking(cleaned, ignore_session_id=existing["id"])

    db.update_session(existing["id"], cleaned)
    if cleaned["status"] == "cancelled" and existing["status"] != "cancelled":
        reopen_request(existing)
    google_sync.sync_session(existing["id"])  # Updates or removes the Google events; never raises.


def remove_session(existing):
    google_sync.remove_session_events(existing)  # Before the delete, while the event ids are stored.
    db.delete_session(existing["id"])
    if existing["status"] != "cancelled":
        reopen_request(existing)
