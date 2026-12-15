"""Validation rules for tutoring requests and tutor availability.

The API, the seed script and the pipeline all call these functions, so each
rule lives in one place. Each function returns a cleaned dict or raises
ValidationError with a reason a person can act on.
"""

from models.constants import DAYS, REQUEST_STATUSES
from models.errors import ValidationError
from services.validation import clean_date, clean_id, clean_subject, clean_time_range

DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def validate_request(row):
    """row needs tutee_id, subject, date, start_time and end_time; status is optional."""
    start_time, end_time = clean_time_range(row)
    status = row.get("status") or "pending"
    if status not in REQUEST_STATUSES:
        raise ValidationError(f"status must be one of: {', '.join(REQUEST_STATUSES)}.")
    return {
        "tutee_id": clean_id(row.get("tutee_id"), "tutee_id"),
        "subject": clean_subject(row.get("subject")),
        "date": clean_date(row.get("date")),
        "start_time": start_time,
        "end_time": end_time,
        "status": status,
    }


def validate_csv_request(row, tutee_ids):
    """Validate one row of the requests CSV, which names the tutee by email.

    tutee_ids maps each tutee's email to their user id. The caller builds it
    once, so checking a whole file takes one database query, not one per row.
    """
    email = str(row.get("tutee_email") or "").strip().lower()
    if not email:
        raise ValidationError("tutee_email is required.")
    if email not in tutee_ids:
        raise ValidationError(f"No tutee has the email {email}.")
    # A new request always starts as pending, whatever the file says.
    return validate_request({**row, "tutee_id": tutee_ids[email], "status": "pending"})


def clean_day(value):
    """Accept 'mon', 'Mon' or 'Monday' and return 'mon'."""
    text = value.strip().lower() if isinstance(value, str) else ""
    for day, name in zip(DAYS, DAY_NAMES):
        if text in (day, name):
            return day
    raise ValidationError(f"day must be one of: {', '.join(DAYS)}.")


def validate_availability(row):
    """row needs tutor_id, subject, day, start_time and end_time."""
    start_time, end_time = clean_time_range(row)
    return {
        "tutor_id": clean_id(row.get("tutor_id"), "tutor_id"),
        "subject": clean_subject(row.get("subject")),
        "day": clean_day(row.get("day")),
        "start_time": start_time,
        "end_time": end_time,
    }
