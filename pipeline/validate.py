# TEMPORARY STUB — Member 1 replaces this. Keep the signature.
"""Validation for requests and availability rows.

The API's POST and PUT routes call these two functions, so the rules exist in
one place. This stub already does basic real checks, so the API is protected
until Member 1's full version (with cleaning and rejection reasons) lands.

Contract: each function returns a cleaned dict or raises ValidationError.
"""

from models.constants import DAYS, REQUEST_STATUSES
from models.errors import ValidationError
from services.validation import clean_date, clean_id, clean_subject, clean_time_range


def validate_request(row):
    """row needs tutee_id, subject, date, start_time, end_time; status is optional.
    (CSV rows carry tutee_email; the pipeline turns it into tutee_id first.)"""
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


def validate_availability(row):
    """row needs tutor_id, subject, day (mon..sun), start_time, end_time.
    'Monday' or 'MON' is cleaned to 'mon'."""
    day = str(row.get("day") or "").strip().lower()[:3]
    if day not in DAYS:
        raise ValidationError(f"day must be one of: {', '.join(DAYS)}.")
    start_time, end_time = clean_time_range(row)
    return {
        "tutor_id": clean_id(row.get("tutor_id"), "tutor_id"),
        "subject": clean_subject(row.get("subject")),
        "day": day,
        "start_time": start_time,
        "end_time": end_time,
    }
