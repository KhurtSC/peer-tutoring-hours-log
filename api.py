"""REST API under /api. Every response is JSON.

Status codes: 200 read/update, 201 created, 204 deleted, 400 invalid input,
401 not logged in, 403 not allowed, 404 not found, 409 conflict,
429 too many failed logins, 500 bug.
Errors are raised as exceptions (models/errors.py); app.py turns them into
{"error": "message"}.

PUT accepts any subset of fields: missing fields keep their current values.
The merged record is then validated as a whole, just like on POST.

Note: Flask's `request` is the incoming HTTP request. Tutoring requests are
called `tutoring_request` here to avoid mixing the two up.
"""

from flask import Blueprint, abort, jsonify, request
from werkzeug.security import generate_password_hash

from auth import authenticate, current_user, log_in, log_out, login_required, role_required
from models.constants import REQUEST_STATUSES, ROLES, SESSION_STATUSES
from models.errors import (
    ConflictError, NotFoundError, PermissionDeniedError, ScheduleConflictError, ValidationError,
)
from models.session import Session
from models.user import User
from pipeline.validate import validate_availability, validate_request
from services import db, holidays
from services.matching import find_matches, overlaps
from services.validation import clean_id, validate_session, validate_user

api = Blueprint("api", __name__, url_prefix="/api")


# ---------------------------------------------------------------- helpers

def _json_body():
    """The request body as a dict, or 400 if it is not a JSON object."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


def _get_or_404(fetch, record_id, label):
    """Load a record with the given db function, or raise NotFoundError."""
    record = fetch(record_id)
    if record is None:
        raise NotFoundError(f"{label} {record_id} was not found.")
    return record


def _require_owner(owner_id):
    if owner_id != current_user().id:
        raise PermissionDeniedError("You can only change your own records.")


def _status_filter(allowed):
    """Read ?status=... from the URL and check it is a known status."""
    status = request.args.get("status")
    if status is not None and status not in allowed:
        raise ValidationError(f"status must be one of: {', '.join(allowed)}.")
    return status


def _session_json(row):
    """Sessions go out through the Session class so duration_hours is included."""
    return Session.from_row(row).to_dict()


# ---------------------------------------------------------------- login / logout

@api.post("/login")
def login():
    data = _json_body()
    username = data.get("username")
    password = data.get("password")
    if not isinstance(username, str) or not isinstance(password, str) \
            or not username.strip() or not password:
        raise ValidationError("username and password are required.")

    user = authenticate(username, password)  # 429 if this username is locked out
    # Same message for unknown username and wrong password, so nobody can use
    # the login form to find out which usernames exist.
    if user is None:
        abort(401, description="Invalid username or password.")

    log_in(user)
    return jsonify({"user": user.to_dict(), "dashboard": user.dashboard_name()})


@api.post("/logout")
def logout():
    log_out()
    return jsonify({"message": "Logged out."})


# ---------------------------------------------------------------- users (coordinator)

def _check_unique(cleaned, user_id=None):
    """409 if another user already has this username or email."""
    existing = db.get_user_by_username(cleaned["username"])
    if existing and existing["id"] != user_id:
        raise ConflictError(f"The username {cleaned['username']} is already taken.")
    existing = db.get_user_by_email(cleaned["email"])
    if existing and existing["id"] != user_id:
        raise ConflictError(f"The email {cleaned['email']} is already registered.")


@api.get("/users")
@role_required("coordinator")
def list_users():
    role = request.args.get("role")
    if role is not None and role not in ROLES:
        raise ValidationError(f"role must be one of: {', '.join(ROLES)}.")
    return jsonify([User.from_row(row).to_dict() for row in db.get_users(role)])


@api.post("/users")
@role_required("coordinator")
def create_user():
    cleaned = validate_user(_json_body(), password_required=True)
    _check_unique(cleaned)
    cleaned["password_hash"] = generate_password_hash(cleaned.pop("password"))
    new_id = db.add_user(cleaned)
    return jsonify(User.from_row(db.get_user(new_id)).to_dict()), 201


@api.get("/users/<int:user_id>")
@role_required("coordinator")
def get_user(user_id):
    return jsonify(User.from_row(_get_or_404(db.get_user, user_id, "User")).to_dict())


@api.put("/users/<int:user_id>")
@role_required("coordinator")
def update_user(user_id):
    existing = _get_or_404(db.get_user, user_id, "User")
    merged = {**existing, **_json_body()}
    cleaned = validate_user(merged, password_required=False)
    if cleaned["role"] != existing["role"]:
        # A tutor's availability and sessions would no longer make sense.
        raise ValidationError("A user's role cannot be changed. Create a new user instead.")
    _check_unique(cleaned, user_id)
    if "password" in cleaned:
        cleaned["password_hash"] = generate_password_hash(cleaned.pop("password"))
    db.update_user(user_id, cleaned)
    return jsonify(User.from_row(db.get_user(user_id)).to_dict())


@api.delete("/users/<int:user_id>")
@role_required("coordinator")
def delete_user(user_id):
    _get_or_404(db.get_user, user_id, "User")
    if user_id == current_user().id:
        raise ValidationError("You cannot delete your own account.")
    db.delete_user(user_id)  # Their availability, requests and sessions are deleted too (CASCADE).
    return "", 204


# ---------------------------------------------------------------- availability

@api.get("/availability")
@login_required
def list_availability():
    tutor_id = request.args.get("tutor_id")
    if tutor_id is not None:
        tutor_id = clean_id(tutor_id, "tutor_id")
    return jsonify(db.get_availability(tutor_id))


@api.post("/availability")
@role_required("tutor")
def create_availability():
    # tutor_id always comes from the login, never from the body.
    cleaned = validate_availability({**_json_body(), "tutor_id": current_user().id})
    new_id = db.add_availability(cleaned)
    return jsonify(db.get_availability_slot(new_id)), 201


@api.get("/availability/<int:slot_id>")
@login_required
def get_availability_slot(slot_id):
    return jsonify(_get_or_404(db.get_availability_slot, slot_id, "Availability"))


@api.put("/availability/<int:slot_id>")
@role_required("tutor")
def update_availability(slot_id):
    existing = _get_or_404(db.get_availability_slot, slot_id, "Availability")
    _require_owner(existing["tutor_id"])
    cleaned = validate_availability({**existing, **_json_body(), "tutor_id": existing["tutor_id"]})
    db.update_availability(slot_id, cleaned)
    return jsonify(db.get_availability_slot(slot_id))


@api.delete("/availability/<int:slot_id>")
@role_required("tutor")
def delete_availability(slot_id):
    existing = _get_or_404(db.get_availability_slot, slot_id, "Availability")
    _require_owner(existing["tutor_id"])
    db.delete_availability(slot_id)
    return "", 204


# ---------------------------------------------------------------- requests

# Tutees may open or cancel a request; 'matched' and 'unmatched' are set by the system.
TUTEE_REQUEST_STATUSES = {"pending", "cancelled"}  # Course topic: sets


@api.get("/requests")
@login_required
def list_requests():
    status = _status_filter(REQUEST_STATUSES)
    user = current_user()
    # Each role decides what it may see (polymorphism: can_view_request).
    return jsonify([row for row in db.get_requests(status) if user.can_view_request(row)])


@api.post("/requests")
@role_required("tutee")
def create_request():
    cleaned = validate_request({**_json_body(), "tutee_id": current_user().id, "status": "pending"})
    new_id = db.add_request(cleaned)
    return jsonify(db.get_request(new_id)), 201


@api.get("/requests/<int:request_id>")
@login_required
def get_request(request_id):
    tutoring_request = _get_or_404(db.get_request, request_id, "Request")
    if not current_user().can_view_request(tutoring_request):
        raise PermissionDeniedError("You are not allowed to view this request.")
    return jsonify(tutoring_request)


@api.put("/requests/<int:request_id>")
@role_required("tutee")
def update_request(request_id):
    existing = _get_or_404(db.get_request, request_id, "Request")
    _require_owner(existing["tutee_id"])
    body = _json_body()
    if "status" in body and body["status"] not in TUTEE_REQUEST_STATUSES:
        raise ValidationError("You can only set a request's status to pending or cancelled.")
    cleaned = validate_request({**existing, **body, "tutee_id": existing["tutee_id"]})
    db.update_request(request_id, cleaned)
    return jsonify(db.get_request(request_id))


@api.delete("/requests/<int:request_id>")
@role_required("tutee")
def delete_request(request_id):
    existing = _get_or_404(db.get_request, request_id, "Request")
    _require_owner(existing["tutee_id"])
    db.delete_request(request_id)  # Linked sessions keep their hours (request_id set to NULL).
    return "", 204


@api.get("/requests/<int:request_id>/matches")
@role_required("tutee", "coordinator")
def request_matches(request_id):
    tutoring_request = _get_or_404(db.get_request, request_id, "Request")
    if not current_user().can_view_request(tutoring_request):
        raise PermissionDeniedError("You can only see matches for your own requests.")
    if holidays.is_holiday(tutoring_request["date"]):
        # No session can be booked on a holiday, so listing tutors would only
        # lead to a booking that fails with 400.
        return jsonify([])
    active_sessions = [s for s in db.get_sessions() if s["status"] != "cancelled"]
    return jsonify(find_matches(tutoring_request, db.get_availability(), active_sessions))


# ---------------------------------------------------------------- sessions

def _check_booking(booking, ignore_session_id=None):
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


def _reopen_request(session_row):
    """When a session is cancelled or deleted, its request goes back to
    'pending' so it can be matched again."""
    if session_row["request_id"] and db.get_request(session_row["request_id"]):
        db.update_request_status(session_row["request_id"], "pending")


@api.get("/sessions")
@login_required
def list_sessions():
    status = _status_filter(SESSION_STATUSES)
    user = current_user()
    rows = [row for row in db.get_sessions(status=status) if user.can_view_session(row)]
    return jsonify([_session_json(row) for row in rows])


@api.post("/sessions")
@role_required("tutor")
def create_session():
    row = _json_body()
    tutoring_request = None
    if row.get("request_id") not in (None, ""):
        request_id = clean_id(row["request_id"], "request_id")
        tutoring_request = _get_or_404(db.get_request, request_id, "Request")
        if tutoring_request["status"] == "matched":
            raise ConflictError(f"Request {request_id} is already matched.")
        if tutoring_request["status"] == "cancelled":
            raise ValidationError(f"Request {request_id} was cancelled.")
        # Who and when default to the request's values if the body leaves them out.
        # Course topic: dictionaries (dict comprehension)
        defaults = {field: tutoring_request[field]
                    for field in ("tutee_id", "date", "start_time", "end_time")}
        row = {**defaults, **row, "request_id": request_id}

    cleaned = validate_session(row)
    if tutoring_request and cleaned["tutee_id"] != tutoring_request["tutee_id"]:
        raise ValidationError("tutee_id must match the tutee who made the request.")
    cleaned["tutor_id"] = current_user().id
    _check_booking(cleaned)

    new_id = db.add_session(cleaned)
    if tutoring_request and cleaned["status"] != "cancelled":
        db.update_request_status(tutoring_request["id"], "matched")
    return jsonify(_session_json(db.get_session(new_id))), 201


@api.get("/sessions/<int:session_id>")
@login_required
def get_session(session_id):
    session_row = _get_or_404(db.get_session, session_id, "Session")
    if not current_user().can_view_session(session_row):
        raise PermissionDeniedError("You are not allowed to view this session.")
    return jsonify(_session_json(session_row))


@api.put("/sessions/<int:session_id>")
@role_required("tutor")
def update_session(session_id):
    existing = _get_or_404(db.get_session, session_id, "Session")
    _require_owner(existing["tutor_id"])
    # Who and which request stay fixed; to change them, delete and book again.
    merged = {**existing, **_json_body(),
              "request_id": existing["request_id"], "tutee_id": existing["tutee_id"]}
    cleaned = validate_session(merged)
    if existing["status"] == "cancelled" and cleaned["status"] != "cancelled":
        # Its request may already be booked with another tutor.
        raise ValidationError("A cancelled session cannot be reopened. Book a new one instead.")
    cleaned["tutor_id"] = existing["tutor_id"]
    _check_booking(cleaned, ignore_session_id=session_id)

    db.update_session(session_id, cleaned)
    if cleaned["status"] == "cancelled" and existing["status"] != "cancelled":
        _reopen_request(existing)
    return jsonify(_session_json(db.get_session(session_id)))


@api.delete("/sessions/<int:session_id>")
@role_required("tutor")
def delete_session(session_id):
    existing = _get_or_404(db.get_session, session_id, "Session")
    _require_owner(existing["tutor_id"])
    db.delete_session(session_id)
    if existing["status"] != "cancelled":
        _reopen_request(existing)
    return "", 204


# ---------------------------------------------------------------- pipeline

@api.get("/pipeline/last-run")
@role_required("coordinator")
def last_pipeline_run():
    stages = db.get_last_run()
    return jsonify({"run_id": stages[0]["run_id"] if stages else None, "stages": stages})
