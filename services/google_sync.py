"""Automatic Google Calendar sync for booked sessions.

Each user can connect their own Google Calendar once (OAuth 2.0, the
"calendar.events" permission only). After that:

- booking a session adds an event to the tutor's and the tutee's Google
  Calendar (for whoever of the two has connected),
- editing it updates those events,
- cancelling or deleting it removes them.

The app's own database stays the source of truth: the clash check, holiday
check, matching and hours report all read the sessions table. Google only
gets a copy.

Safety rules:
- Nothing here may break a booking. Every Google problem is caught, logged
  and returned as a short message; the session is saved either way.
- Every call has a timeout (TIMEOUT_SECONDS) and checks the status code.
- Sync is off until GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are set.
- A user who revoked access in their Google account is disconnected
  automatically the next time a refresh fails with "invalid_grant".

Google endpoints are called with `requests` directly, so no extra package is
needed. Tests patch services.google_sync.requests.
"""

import logging
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

import requests
from flask import current_app

from services import calendar, db

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
SCOPE = "https://www.googleapis.com/auth/calendar.events"
TIME_ZONE = "Asia/Manila"
TIMEOUT_SECONDS = 5
EXPIRY_MARGIN_SECONDS = 60  # Refresh a little early so a token never runs out mid-call.

logger = logging.getLogger(__name__)


class GoogleError(Exception):
    """A Google call failed. .message is safe to show on a page."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


# ---------------------------------------------------------------- settings

def is_configured():
    config = current_app.config
    return bool(config.get("GOOGLE_CLIENT_ID") and config.get("GOOGLE_CLIENT_SECRET"))


def is_connected(user_id):
    return db.get_google_token(user_id) is not None


# ---------------------------------------------------------------- connecting

def authorization_url(state, redirect_uri):
    """Google's consent page. access_type=offline + prompt=consent give a refresh token."""
    query = urlencode({
        "client_id": current_app.config["GOOGLE_CLIENT_ID"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    })
    return f"{AUTH_URL}?{query}"


def _post_token(data):
    """POST to Google's token endpoint and return the JSON reply, or raise GoogleError."""
    try:
        response = requests.post(TOKEN_URL, data={
            "client_id": current_app.config["GOOGLE_CLIENT_ID"],
            "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"],
            **data,
        }, timeout=TIMEOUT_SECONDS)
    except requests.RequestException:
        raise GoogleError("Could not reach Google. Please try again later.")
    if response.status_code == 400 and _error_code(response) == "invalid_grant":
        raise GoogleError("invalid_grant")
    if not response.ok:
        raise GoogleError(f"Google refused the request ({response.status_code}).")
    return response.json()


def _error_code(response):
    try:
        return response.json().get("error")
    except ValueError:
        return None


def connect(user_id, code, redirect_uri):
    """Swap the code from Google's redirect for tokens and save them."""
    tokens = _post_token({"code": code, "grant_type": "authorization_code", "redirect_uri": redirect_uri})
    if not tokens.get("refresh_token"):
        raise GoogleError("Google did not give the app lasting access. Please try connecting again.")
    db.save_google_token(user_id, tokens["refresh_token"], tokens.get("access_token"),
                         time.time() + tokens.get("expires_in", 0) - EXPIRY_MARGIN_SECONDS,
                         datetime.now(timezone.utc).isoformat(timespec="seconds"))


def disconnect(user_id):
    """Ask Google to cancel the access (best effort) and forget the tokens.
    Events already in the calendar stay there."""
    token = db.get_google_token(user_id)
    if token is None:
        return
    try:
        requests.post(REVOKE_URL, data={"token": token["refresh_token"]}, timeout=TIMEOUT_SECONDS)
    except requests.RequestException:
        logger.warning("Could not revoke Google access for user %s; forgetting it anyway.", user_id)
    db.delete_google_token(user_id)


def _access_token(user_id):
    """A working access token for the user, refreshed if needed.
    None if the user is not connected (or just lost access)."""
    token = db.get_google_token(user_id)
    if token is None:
        return None
    if token["access_token"] and token["expires_at"] > time.time():
        return token["access_token"]
    try:
        fresh = _post_token({"refresh_token": token["refresh_token"], "grant_type": "refresh_token"})
    except GoogleError as error:
        if error.message == "invalid_grant":
            # The user removed the app's access in their Google account.
            logger.info("Google access for user %s was revoked; disconnecting.", user_id)
            db.delete_google_token(user_id)
            return None
        raise
    db.update_google_access_token(user_id, fresh["access_token"],
                                  time.time() + fresh.get("expires_in", 0) - EXPIRY_MARGIN_SECONDS)
    return fresh["access_token"]


# ---------------------------------------------------------------- events

def _event_body(session_row):
    names = {row["id"]: row["full_name"] for row in db.get_users()}
    request_row = db.get_request(session_row["request_id"]) if session_row["request_id"] else None
    title, description = calendar.event_details(
        session_row, names.get(session_row["tutor_id"], "?"), names.get(session_row["tutee_id"], "?"),
        request_row["subject"] if request_row else None)
    return {
        "summary": title,
        "description": description,
        "start": {"dateTime": f"{session_row['date']}T{session_row['start_time']}:00", "timeZone": TIME_ZONE},
        "end": {"dateTime": f"{session_row['date']}T{session_row['end_time']}:00", "timeZone": TIME_ZONE},
    }


def _call(method, url, access_token, body=None):
    try:
        response = requests.request(method, url, json=body, timeout=TIMEOUT_SECONDS,
                                    headers={"Authorization": f"Bearer {access_token}"})
    except requests.RequestException:
        raise GoogleError("Could not reach Google Calendar.")
    return response


def _put_event(session_row, user_id, access_token):
    """Create the user's event for this session, or update it if it already exists."""
    body = _event_body(session_row)
    event_id = db.get_calendar_event(session_row["id"], user_id)
    if event_id:
        response = _call("PATCH", f"{EVENTS_URL}/{event_id}", access_token, body)
        if response.status_code not in (404, 410):  # 404/410: deleted in Google, so add it again.
            if not response.ok:
                raise GoogleError(f"Google Calendar refused the update ({response.status_code}).")
            return
    response = _call("POST", EVENTS_URL, access_token, body)
    if not response.ok:
        raise GoogleError(f"Google Calendar refused the new event ({response.status_code}).")
    db.save_calendar_event(session_row["id"], user_id, response.json()["id"])


def _delete_event(session_id, user_id, access_token):
    event_id = db.get_calendar_event(session_id, user_id)
    if not event_id:
        return
    response = _call("DELETE", f"{EVENTS_URL}/{event_id}", access_token)
    if not response.ok and response.status_code not in (404, 410):  # Already gone is fine.
        raise GoogleError(f"Google Calendar refused to delete the event ({response.status_code}).")
    db.delete_calendar_event(session_id, user_id)


def _for_each_participant(session_row, action):
    """Run action(user_id, access_token) for the tutor and tutee who connected.
    Returns a list of problems (empty when everything worked)."""
    problems = []
    if not is_configured():
        return problems
    for user_id in {session_row["tutor_id"], session_row["tutee_id"]}:
        try:
            access_token = _access_token(user_id)
            if access_token:
                action(user_id, access_token)
        except GoogleError as error:
            logger.warning("Google Calendar sync failed for session %s, user %s: %s",
                           session_row["id"], user_id, error.message)
            problems.append(error.message)
        except Exception:  # Never let a surprise from Google break a booking.
            logger.exception("Unexpected Google Calendar error for session %s", session_row["id"])
            problems.append("Google Calendar could not be updated.")
    return problems


def sync_session(session_id):
    """Bring the participants' Google Calendars in line with one session."""
    session_row = db.get_session(session_id)
    if session_row is None:
        return []
    if session_row["status"] == "cancelled":
        return _for_each_participant(
            session_row, lambda user_id, token: _delete_event(session_id, user_id, token))
    return _for_each_participant(
        session_row, lambda user_id, token: _put_event(session_row, user_id, token))


def remove_session_events(session_row):
    """Call BEFORE deleting a session, while its event ids are still stored."""
    return _for_each_participant(
        session_row, lambda user_id, token: _delete_event(session_row["id"], user_id, token))


def sync_all_for_user(user_id):
    """Add all of a user's scheduled sessions (used right after connecting).
    Returns (number synced, problems)."""
    access_token = _access_token(user_id) if is_configured() else None
    if not access_token:
        return 0, []
    synced, problems = 0, []
    for row in db.get_sessions(status="scheduled"):
        if user_id not in (row["tutor_id"], row["tutee_id"]):
            continue
        try:
            _put_event(row, user_id, access_token)
            synced += 1
        except GoogleError as error:
            problems.append(error.message)
    return synced, problems


# ---------------------------------------------------------------- busy times

def busy_times(user_id, start_date, end_date):
    """The user's own Google Calendar events from start_date up to (not
    including) end_date, both 'YYYY-MM-DD', for the request-form calendar.

    Returns None if sync is off or the user is not connected. Raises
    GoogleError if Google cannot be read. Events this app created (booked
    sessions) are left out, because the page already shows those.
    Each item: {"title", "date", "start", "end"} with HH:MM times in
    Philippine time, or {"title", "date", "all_day": True}.
    """
    access_token = _access_token(user_id) if is_configured() else None
    if not access_token:
        return None
    params = urlencode({
        "timeMin": f"{start_date}T00:00:00+08:00",
        "timeMax": f"{end_date}T00:00:00+08:00",
        "timeZone": TIME_ZONE,
        "singleEvents": "true",
        "orderBy": "startTime",
        "maxResults": 250,
    })
    response = _call("GET", f"{EVENTS_URL}?{params}", access_token)
    if response.status_code != 200:
        raise GoogleError(f"Google Calendar said {response.status_code}.")
    ours = db.get_calendar_event_ids(user_id)
    items = []
    for event in response.json().get("items", []):
        if event.get("id") in ours or event.get("status") == "cancelled":
            continue
        if event.get("transparency") == "transparent":
            continue  # Marked "free" in Google, so it does not block time.
        title = event.get("summary") or "Busy"
        start, end = event.get("start", {}), event.get("end", {})
        if "date" in start:
            items.append({"title": title, "date": start["date"], "all_day": True})
        elif "dateTime" in start and "dateTime" in end:
            # With timeZone set, Google returns e.g. 2026-12-15T13:00:00+08:00.
            start_text, end_text = start["dateTime"], end["dateTime"]
            same_day = start_text[:10] == end_text[:10]
            items.append({"title": title, "date": start_text[:10], "start": start_text[11:16],
                          "end": end_text[11:16] if same_day else "24:00"})
    return items
