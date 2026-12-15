"""Login helpers and access-control decorators.

Login state lives in Flask's signed session cookie: after a successful login
we store only the user's id. On each request we load that user from the
database and turn the row into a Coordinator, Tutor or Tutee object.
"""

from functools import wraps

from flask import abort, g, session

from models.errors import PermissionDeniedError
from models.user import User
from services import db


def log_in(user):
    session.clear()  # Start a fresh session so no old data carries over.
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
