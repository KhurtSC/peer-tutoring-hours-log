"""Validation for users and sessions, plus small cleaning helpers.

Requests and availability are validated by Member 1's pipeline/validate.py so
those rules live in one place. The helpers here (clean_date, clean_time, ...)
are shared: pipeline/validate.py may import them too.

Every check raises ValidationError with a message a person can act on.
"""

import re
from datetime import datetime

from models.constants import (
    DATE_FORMAT, MIN_PASSWORD_LENGTH, ROLES, SESSION_STATUSES, SUBJECTS, TIME_FORMAT,
)
from models.errors import ValidationError

# A simple email shape check: something@something.something, with no spaces.
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- shared helpers

def require_text(data, field, max_length=100):
    """Return the field as trimmed text, or raise if it is missing or blank."""
    value = data.get(field)
    # Course topic: data types (isinstance), selection
    if value is None or not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} is required.")
    value = value.strip()
    if len(value) > max_length:
        raise ValidationError(f"{field} must be at most {max_length} characters.")
    return value


def clean_id(value, field):
    """Turn a value like 7 or '7' into a positive int."""
    # bool is a subclass of int in Python, so reject True/False explicitly.
    if isinstance(value, bool):
        raise ValidationError(f"{field} must be a whole number.")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{field} must be a whole number.")
    if number < 1:
        raise ValidationError(f"{field} must be 1 or more.")
    return number


def clean_date(value, field="date"):
    """Check a YYYY-MM-DD date (a real calendar day) and return it in that form."""
    text = value.strip() if isinstance(value, str) else ""
    try:
        parsed = datetime.strptime(text, DATE_FORMAT)
    except ValueError:
        raise ValidationError(f"{field} must be a real date in YYYY-MM-DD format.")
    return parsed.strftime(DATE_FORMAT)


def clean_time(value, field):
    """Check a 24-hour time. '9:05' is cleaned to '09:05'."""
    text = value.strip() if isinstance(value, str) else ""
    try:
        parsed = datetime.strptime(text, TIME_FORMAT)
    except ValueError:
        raise ValidationError(f"{field} must be a 24-hour time in HH:MM format.")
    return parsed.strftime(TIME_FORMAT)


def clean_time_range(data):
    """Return (start_time, end_time) after checking that end is after start."""
    start_time = clean_time(data.get("start_time"), "start_time")
    end_time = clean_time(data.get("end_time"), "end_time")
    # 'HH:MM' strings compare correctly as text because both are zero-padded.
    if end_time <= start_time:
        raise ValidationError("end_time must be after start_time.")
    # Course topic: tuples (returning two values at once)
    return start_time, end_time


def clean_subject(value):
    """Match a subject to the fixed list, ignoring letter case ('math' -> 'Math')."""
    text = value.strip().lower() if isinstance(value, str) else ""
    if not text:
        raise ValidationError("subject is required.")
    match = None
    for subject in SUBJECTS:
        if subject.lower() == text:
            match = subject
            break  # Found it; no need to check the rest.
    if match is None:
        raise ValidationError(f"subject must be one of: {', '.join(SUBJECTS)}.")
    return match


# ---------------------------------------------------------------- users

def validate_user(data, password_required=True):
    """Clean a user from a POST (password required) or PUT (password optional).
    Returns a dict with full_name, email, role and, if given, password."""
    full_name = require_text(data, "full_name")
    if len(full_name) < 2:
        raise ValidationError("full_name must be at least 2 characters.")

    email = require_text(data, "email", max_length=254).lower()
    if not EMAIL_PATTERN.match(email):
        raise ValidationError("email must look like name@example.com.")

    role = data.get("role")
    if role not in ROLES:
        raise ValidationError(f"role must be one of: {', '.join(ROLES)}.")

    cleaned = {"full_name": full_name, "email": email, "role": role}

    password = data.get("password")
    if password is None or password == "":
        if password_required:
            raise ValidationError("password is required.")
    elif not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(f"password must be at least {MIN_PASSWORD_LENGTH} characters.")
    else:
        cleaned["password"] = password
    return cleaned


# ---------------------------------------------------------------- sessions

def validate_session(data):
    """Clean a session booking. tutor_id is NOT read from the body: the API
    always uses the logged-in tutor, so nobody can book for someone else."""
    start_time, end_time = clean_time_range(data)
    status = data.get("status", "scheduled")
    if status not in SESSION_STATUSES:
        raise ValidationError(f"status must be one of: {', '.join(SESSION_STATUSES)}.")

    request_id = data.get("request_id")
    return {
        "request_id": None if request_id in (None, "") else clean_id(request_id, "request_id"),
        "tutee_id": clean_id(data.get("tutee_id"), "tutee_id"),
        "date": clean_date(data.get("date")),
        "start_time": start_time,
        "end_time": end_time,
        "status": status,
    }
