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

# Account rules.
# Usernames: 3-30 characters, lowercase letters, digits, dot, dash or underscore,
# starting with a letter (e.g. "tutor7", "ana.cruz").
USERNAME_PATTERN = r"^[a-z][a-z0-9._-]{2,29}$"
# Passwords: long, and a mix of character kinds, so they are hard to guess.
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
# Passwords people pick most often. Rejected even if they pass the other rules.
COMMON_PASSWORDS = frozenset({
    "password1234", "password123!", "qwerty123456", "123456789012", "iloveyou1234",
    "welcome12345", "admin1234567", "letmein12345", "p@ssw0rd1234", "password@123",
})

# Login protection: after this many wrong passwords for one username, that
# username is locked for LOCKOUT_MINUTES.
MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15

# Service hours: a tutor with at least this many COMPLETED hours earns a
# certificate (exactly REQUIRED_HOURS counts). PLACEHOLDER until the team
# confirms the number from the instructor's guide: the sample data reaches at
# most 3.0 hours per tutor, so a 20-hour threshold would show an empty list.
REQUIRED_HOURS = 3
