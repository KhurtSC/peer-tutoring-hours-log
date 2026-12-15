"""Login helpers and access-control decorators.

Login state lives in Flask's signed session cookie: after a successful login
we store only the user's id. On each request we load that user from the
database and turn the row into a Coordinator, Tutor or Tutee object.

Protections:
- Passwords are only ever compared through their hash.
- After MAX_FAILED_LOGINS wrong passwords, a username is locked for
  LOCKOUT_MINUTES (stops someone guessing passwords over and over).
- An unknown username takes as long to reject as a wrong password, so the
  response time does not reveal which usernames exist.
- A login lasts at most SESSION_HOURS, then the user must log in again.
"""

import time
from datetime import timedelta
from functools import wraps

from flask import abort, current_app, g, session
from werkzeug.security import check_password_hash, generate_password_hash

from models.constants import LOCKOUT_MINUTES, MAX_FAILED_LOGINS
from models.errors import PermissionDeniedError
from models.user import User
from services import db

SESSION_HOURS = 8
SESSION_LIFETIME = timedelta(hours=SESSION_HOURS)

# A hash of a random throwaway password, used only to spend the same time on
# an unknown username as on a real one.
_DUMMY_HASH = generate_password_hash("unknown-user-placeholder")


# ---------------------------------------------------------------- failed-login lockout

def _failed_logins():
    """{username: [times of recent failed logins]}, kept in memory per app.
    A restart clears it, which only shortens a lockout."""
    return current_app.extensions.setdefault("failed_logins", {})


def is_locked_out(username):
    now = time.monotonic()
    window = LOCKOUT_MINUTES * 60
    recent = [moment for moment in _failed_logins().get(username, []) if now - moment < window]
    if recent:
        _failed_logins()[username] = recent
    else:
        _failed_logins().pop(username, None)  # Forget old failures so the dict stays small.
    return len(recent) >= MAX_FAILED_LOGINS


def _record_failed_login(username):
    _failed_logins().setdefault(username, []).append(time.monotonic())


def _clear_failed_logins(username):
    _failed_logins().pop(username, None)


# ---------------------------------------------------------------- logging in and out

def authenticate(username, password):
    """Return the User if username and password are right, otherwise None.
    A locked username gets 429 Too Many Requests without checking the password."""
    username = username.strip().lower()
    if is_locked_out(username):
        abort(429, description=f"Too many failed logins. Try again in {LOCKOUT_MINUTES} minutes.")

    row = db.get_user_by_username(username)
    user = User.from_row(row) if row else None
    if user is None:
        check_password_hash(_DUMMY_HASH, password)  # Same work as a real check; result ignored.
        password_ok = False
    else:
        password_ok = user.check_password(password)

    if not password_ok:
        _record_failed_login(username)
        return None
    _clear_failed_logins(username)
    return user


def log_in(user):
    session.clear()            # Start a fresh session so no old data carries over.
    session.permanent = True   # Expires after SESSION_LIFETIME (set in app.py).
    session["user_id"] = user.id


def log_out():
    session.clear()


def current_user():
    """The logged-in User object, or None. Cached in g for this request."""
    if "user" not in g:
        user_id = session.get("user_id")
        row = db.get_user(user_id) if user_id else None
        g.user = User.from_row(row) if row else None  # None if the account was deleted
    return g.user


# ---------------------------------------------------------------- decorators

# Course topic: functions (decorators are functions that wrap other functions)
def login_required(view):
    """401 if nobody is logged in."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            abort(401, description="Please log in first.")
        return view(*args, **kwargs)
    return wrapper


def role_required(*roles):
    """401 if nobody is logged in, 403 if the user's role is not in roles.
    Usage: @role_required("coordinator") or @role_required("tutor", "coordinator")"""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if current_user().role not in roles:
                raise PermissionDeniedError("Your role is not allowed to do this.")
            return view(*args, **kwargs)
        return login_required(wrapper)  # The login check runs first.
    return decorator
