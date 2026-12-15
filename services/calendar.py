"""Add a session to a calendar: a Google Calendar link and a .ics file.

Booking still happens in this app (clash check, holiday check, matching and
hours all need the sessions stored here). These helpers only let a tutor or
tutee copy a session into their own calendar:

- google_calendar_url(): opens Google Calendar's "new event" page with the
  title, time and details filled in. No Google account setup or API key is
  needed; the person just presses Save in Google Calendar.
- ics_text(): the same event as an iCalendar (.ics) file, which Outlook,
  Apple Calendar and Google Calendar can all import.

Session times are Philippine time (UTC+8, no daylight saving). Both formats
get the time in UTC (the trailing Z), so the event shows at the right hour in
any time zone.
"""

from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from models.constants import DATE_FORMAT, TIME_FORMAT

PHILIPPINE_TIME = timezone(timedelta(hours=8), "PHT")
GOOGLE_CALENDAR_URL = "https://calendar.google.com/calendar/render"
UTC_FORMAT = "%Y%m%dT%H%M%SZ"  # 20270202T060000Z


def _utc(date, time):
    """'2027-02-02', '14:00' (Philippine time) -> '20270202T060000Z'."""
    local = datetime.strptime(f"{date} {time}", f"{DATE_FORMAT} {TIME_FORMAT}")
    return local.replace(tzinfo=PHILIPPINE_TIME).astimezone(timezone.utc).strftime(UTC_FORMAT)


def event_details(session, tutor_name, tutee_name, subject=None):
    """Title and description shared by both formats."""
    title = f"Peer tutoring: {subject}" if subject else "Peer tutoring session"
    description = (f"Tutor: {tutor_name}\nTutee: {tutee_name}\n"
                   "Booked in the Peer Tutoring Matching and Hours Log.")
    return title, description


def google_calendar_url(session, tutor_name, tutee_name, subject=None):
    title, description = event_details(session, tutor_name, tutee_name, subject)
    dates = f"{_utc(session['date'], session['start_time'])}/{_utc(session['date'], session['end_time'])}"
    query = urlencode({"action": "TEMPLATE", "text": title, "dates": dates,
                       "details": description, "ctz": "Asia/Manila"})
    return f"{GOOGLE_CALENDAR_URL}?{query}"


def _ics_escape(text):
    """iCalendar text rules: escape backslash, semicolon and comma; newlines become \\n."""
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def ics_text(session, tutor_name, tutee_name, subject=None, now=None):
    """One event as iCalendar text (lines end in CRLF, as the standard requires)."""
    title, description = event_details(session, tutor_name, tutee_name, subject)
    stamp = (now or datetime.now(timezone.utc)).strftime(UTC_FORMAT)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Peer Tutoring//Matching and Hours Log//EN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:session-{session['id']}@peer-tutoring",  # Same session -> same event, so importing again updates it.
        f"DTSTAMP:{stamp}",
        f"DTSTART:{_utc(session['date'], session['start_time'])}",
        f"DTEND:{_utc(session['date'], session['end_time'])}",
        f"SUMMARY:{_ics_escape(title)}",
        f"DESCRIPTION:{_ics_escape(description)}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"
