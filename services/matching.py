# TEMPORARY STUB — Member 1 replaces this. Keep the signature.
"""Matching tutee requests to tutors.

overlaps() is final and correct (the booking API depends on it).
find_matches() is a simple stand-in: subject + weekday + time window,
skipping tutors who are already busy at that time.
"""

from datetime import datetime

from models.constants import DATE_FORMAT, DAYS


def overlaps(a, b):
    """True when two bookings on the same date clash.

    Each booking is a dict with date, start_time and end_time.
    Back-to-back is allowed: 13:00-14:00 and 14:00-15:00 do NOT overlap,
    because the first ends exactly when the second starts.
    """
    if a["date"] != b["date"]:
        return False
    # Two time ranges clash when each one starts before the other one ends.
    return a["start_time"] < b["end_time"] and b["start_time"] < a["end_time"]


def find_matches(request, availability, sessions):
    """Return possible bookings for a request: a list of dicts with
    tutor_id, date, start_time and end_time. An empty list means no match.

    request      - a requests-table row
    availability - all availability rows
    sessions     - existing sessions (cancelled ones are ignored)
    """
    weekday = DAYS[datetime.strptime(request["date"], DATE_FORMAT).weekday()]  # 0 = Monday
    matches = []
    matched_tutors = set()  # A tutor is listed once even if several slots fit.
    for slot in availability:
        fits = (
            slot["subject"].lower() == request["subject"].lower()
            and slot["day"] == weekday
            and slot["start_time"] <= request["start_time"]
            and request["end_time"] <= slot["end_time"]
        )
        if not fits or slot["tutor_id"] in matched_tutors:
            continue
        busy = any(
            s["tutor_id"] == slot["tutor_id"] and s["status"] != "cancelled" and overlaps(s, request)
            for s in sessions
        )
        if busy:
            continue
        matched_tutors.add(slot["tutor_id"])
        matches.append({
            "tutor_id": slot["tutor_id"],
            "date": request["date"],
            "start_time": request["start_time"],
            "end_time": request["end_time"],
        })
    return matches
