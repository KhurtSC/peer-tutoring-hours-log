"""Fixed values from the shared contract (agreed with Members 1 and 3).

Tuples are used because these lists must never change while the app runs.
"""

# Course topic: tuples, strings
ROLES = ("coordinator", "tutor", "tutee")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
SUBJECTS = ("Math", "Physics", "Chemistry", "Programming", "English", "Statistics")

REQUEST_STATUSES = ("pending", "matched", "unmatched", "cancelled")
SESSION_STATUSES = ("scheduled", "completed", "cancelled")
STAGE_STATUSES = ("done", "failed")

# Formats used with datetime.strptime: dates are YYYY-MM-DD, times are 24-hour HH:MM.
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M"

MIN_PASSWORD_LENGTH = 8
