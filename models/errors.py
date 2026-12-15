"""Custom exceptions shared by the whole team.

Every error the API can return on purpose is one of these classes. Each class
carries the HTTP status code it maps to, so app.py needs only ONE error
handler to turn any of them into the JSON format {"error": "message"}.
"""


# Course topic: custom exceptions, classes, inheritance
class AppError(Exception):
    """Base class for all expected errors in this app."""

    status_code = 500  # Class attribute; each subclass overrides it.

    def __init__(self, message="Something went wrong."):
        super().__init__(message)  # Course topic: constructors (calling the parent constructor)
        self.message = message


class ValidationError(AppError):
    """Input is missing, has the wrong format, or breaks a rule (400)."""

    status_code = 400


class PermissionDeniedError(AppError):
    """The user is logged in but not allowed to do this (403)."""

    status_code = 403


class NotFoundError(AppError):
    """The requested record does not exist (404)."""

    status_code = 404


class ConflictError(AppError):
    """The request clashes with data that already exists, e.g. a used email (409)."""

    status_code = 409


class ScheduleConflictError(ConflictError):
    """A booking overlaps another session of the same tutor or tutee (409).

    It inherits status_code 409 from ConflictError, so it does not repeat it.
    """
