"""Shared calendar details for sessions.

Used by the automatic Google Calendar sync (services/google_sync.py) for the
event title and description, and by the week-calendar pickers for today's
date in Philippine time (UTC+8, no daylight saving).
"""

from datetime import timedelta, timezone

PHILIPPINE_TIME = timezone(timedelta(hours=8), "PHT")


def event_details(session, tutor_name, tutee_name, subject=None):
    """Title and description of a session's calendar event."""
    title = f"Peer tutoring: {subject}" if subject else "Peer tutoring session"
    description = (f"Tutor: {tutor_name}\nTutee: {tutee_name}\n"
                   "Booked in the Peer Tutoring Matching and Hours Log.")
    return title, description
