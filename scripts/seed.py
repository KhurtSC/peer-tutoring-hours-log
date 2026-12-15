"""Fill the database with made-up sample data: python -m scripts.seed

Safe to run again: users are matched by email and never duplicated, and the
other tables are only filled while they are still empty.

All names are invented and all emails use example.com (a domain reserved for
examples). Usernames are coordinator1..20, tutor1..20 and tutee1..20.

Password: every sample account gets the same demo password, which follows the
password rules and is listed in the README so the panel can test the logins.
To use a private password instead (for example on the live site), set
SEED_PASSWORD in .env or on the host before the first start.
"""

import os
from datetime import date, timedelta

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from models.constants import DAYS, ROLES, SUBJECTS
from pipeline.validate import validate_availability, validate_request
from services import db, holidays
from services.matching import overlaps
from services.validation import validate_password

DEMO_PASSWORD = "PeerTutoring#2026"  # Demo-only; documented in the README.
USERS_PER_ROLE = 20

FIRST_NAMES = ("Andrea", "Benjo", "Carla", "Dennis", "Elaine", "Franco", "Gwen", "Hector",
               "Isabel", "Jomar", "Kristine", "Lorenzo", "Mika", "Noel", "Olivia", "Paolo",
               "Queenie", "Rafael", "Sofia", "Tristan")
LAST_NAMES = ("Abad", "Bautista", "Cruz", "Dizon", "Estrada", "Flores", "Garcia", "Herrera",
              "Ilagan", "Jimenez", "Katigbak", "Lim", "Mendoza", "Navarro", "Ocampo", "Pascual",
              "Quiambao", "Reyes", "Santos", "Tolentino")

# Mondays of the four sample weeks: two in the past (sessions completed) and
# two in the future (sessions scheduled). None of these weeks has a holiday.
WEEK_MONDAYS = (date(2026, 11, 9), date(2026, 11, 16), date(2027, 1, 11), date(2027, 1, 18))
SESSION_END_TIMES = ("14:00", "14:30", "15:00", "16:00")  # All start at 13:00.
SESSION_COUNT = 24
CANCELLED_SESSIONS = {5, 15}  # Course topic: sets


def _username(role, number):
    return f"{role}{number}"


def _email(role, number):
    return f"{_username(role, number)}@example.com"


def seed_password():
    """SEED_PASSWORD if set, otherwise the demo password. Either way it must
    pass the same password rules as every other account."""
    return validate_password(os.environ.get("SEED_PASSWORD") or DEMO_PASSWORD)


def _full_name(role_index, number):
    # Course topic: arithmetic operators (% keeps the index inside the tuple)
    first = FIRST_NAMES[(number - 1 + role_index * 5) % len(FIRST_NAMES)]
    last = LAST_NAMES[(number * 7 + role_index * 3) % len(LAST_NAMES)]
    return f"{first} {last}"


def _seed_users():
    """Create users coordinator1..20, tutor1..20 and tutee1..20 if missing.
    Returns ({(role, number): user_id}, number of users added)."""
    # Hashing is slow on purpose (it protects passwords), so hash once and
    # reuse it: every sample account has the same password anyway.
    password_hash = generate_password_hash(seed_password())
    ids = {}  # Course topic: dictionaries with tuple keys
    added = 0
    for role_index, role in enumerate(ROLES):
        number = 1
        # Course topic: while loop
        while number <= USERS_PER_ROLE:
            username = _username(role, number)
            existing = db.get_user_by_username(username)
            if existing:
                ids[(role, number)] = existing["id"]
            else:
                ids[(role, number)] = db.add_user({
                    "username": username,
                    "full_name": _full_name(role_index, number),
                    "email": _email(role, number),
                    "password_hash": password_hash,
                    "role": role,
                })
                added += 1
            number += 1
    return ids, added


def _seed_availability(ids):
    """Two slots per tutor: an afternoon slot and a morning slot on another day."""
    added = 0
    for number in range(1, USERS_PER_ROLE + 1):
        slots = [
            (SUBJECTS[number % 6], DAYS[number % 5], "13:00", "17:00"),
            (SUBJECTS[(number + 2) % 6], DAYS[(number + 2) % 5], "08:00", "12:00"),
        ]
        for subject, day, start_time, end_time in slots:  # Course topic: tuple unpacking
            row = validate_availability({"tutor_id": ids[("tutor", number)], "subject": subject,
                                         "day": day, "start_time": start_time, "end_time": end_time})
            db.add_availability(row)
            added += 1
    return added


def _planned_sessions(ids):
    """Work out the 24 sample sessions. Tutor n always teaches in their own
    afternoon slot, so every session fits the tutor's availability."""
    planned = []
    for k in range(SESSION_COUNT):
        tutor_number = k % USERS_PER_ROLE + 1
        tutee_number = (k * 7) % USERS_PER_ROLE + 1  # 7 and 20 share no factor, so 20 different tutees
        week = k // 6                                 # Six sessions per week.
        day_offset = tutor_number % 5                 # Same weekday as the tutor's afternoon slot.
        session_date = WEEK_MONDAYS[week] + timedelta(days=day_offset)
        if k in CANCELLED_SESSIONS:
            status = "cancelled"
        elif week < 2:
            status = "completed"
        else:
            status = "scheduled"
        planned.append({
            "tutor_id": ids[("tutor", tutor_number)],
            "tutee_id": ids[("tutee", tutee_number)],
            "subject": SUBJECTS[tutor_number % 6],
            "date": session_date.isoformat(),
            "start_time": "13:00",
            "end_time": SESSION_END_TIMES[k % 4],
            "status": status,
        })
    return planned


def _seed_requests_and_sessions(ids):
    """Each sample session comes from a request; a few extra requests are left
    pending, unmatched or cancelled so every status appears.
    Returns (requests added, sessions added)."""
    accepted = []
    requests_added = 0
    sessions_added = 0
    for plan in _planned_sessions(ids):
        # Double-check the sample data: no holidays, no double-booking.
        clash = any(
            (other["tutor_id"] == plan["tutor_id"] or other["tutee_id"] == plan["tutee_id"])
            and overlaps(plan, other)
            for other in accepted
        )
        if clash or holidays.is_holiday(plan["date"]):
            print(f"Skipped sample session on {plan['date']}: clash or holiday.")
            continue
        # A cancelled session sends its request back to 'pending' (same rule as the API).
        request_status = "pending" if plan["status"] == "cancelled" else "matched"
        request_row = validate_request({**plan, "status": request_status})
        request_id = db.add_request(request_row)
        requests_added += 1
        db.add_session({"request_id": request_id, "tutor_id": plan["tutor_id"],
                        "tutee_id": plan["tutee_id"], "date": plan["date"],
                        "start_time": plan["start_time"], "end_time": plan["end_time"],
                        "status": plan["status"]})
        sessions_added += 1
        if plan["status"] != "cancelled":
            accepted.append(plan)

    # Pending requests that fit tutors 1-3's morning slots (so they have matches).
    extra = []
    for tutor_number in (1, 2, 3):
        weekday = (tutor_number + 2) % 5
        extra.append((tutor_number * 3 + 1, SUBJECTS[(tutor_number + 2) % 6],
                      date(2027, 1, 25) + timedelta(days=weekday), "09:00", "10:30", "pending"))
    # Saturday requests: nobody is available, so they stay unmatched.
    extra.append((5, "Statistics", date(2027, 1, 30), "10:00", "11:00", "unmatched"))
    extra.append((9, "Physics", date(2027, 1, 30), "13:00", "14:00", "unmatched"))
    extra.append((12, "Math", date(2027, 1, 27), "10:00", "11:00", "cancelled"))

    for tutee_number, subject, request_date, start_time, end_time, status in extra:
        db.add_request(validate_request({
            "tutee_id": ids[("tutee", tutee_number)], "subject": subject,
            "date": request_date.isoformat(), "start_time": start_time,
            "end_time": end_time, "status": status,
        }))
        requests_added += 1
    return requests_added, sessions_added


def _seed_pipeline_run():
    """A sample run log so the Pipeline page is not empty before the first real run.
    The counts mirror data/raw/requests.csv: 27 rows, 5 of them bad."""
    counts = (("acquire", 27, 27, 0), ("validate", 27, 22, 5), ("clean", 22, 22, 0),
              ("process", 22, 22, 0), ("store", 22, 22, 0), ("serve", 22, 22, 0))
    for stage, records_in, records_out, errors in counts:
        db.add_pipeline_run({"run_id": "seed-sample", "stage": stage, "status": "done",
                             "records_in": records_in, "records_out": records_out,
                             "errors": errors, "duration_ms": 1.0,
                             "ran_at": "2026-12-01T09:00:00"})


def seed(verbose=True):
    """Seed every table that needs it. Returns how many rows were added per table."""
    db.init_db()
    ids, users_added = _seed_users()
    added = {"users": users_added, "availability": 0, "requests": 0, "sessions": 0, "pipeline_runs": 0}

    if db.count_rows("availability") == 0:
        added["availability"] = _seed_availability(ids)
    if db.count_rows("requests") == 0 and db.count_rows("sessions") == 0:
        added["requests"], added["sessions"] = _seed_requests_and_sessions(ids)
    if db.count_rows("pipeline_runs") == 0:
        _seed_pipeline_run()
        added["pipeline_runs"] = 6

    if verbose:
        print("Rows added:", added)
        if os.environ.get("SEED_PASSWORD"):
            print("Test logins use the password in SEED_PASSWORD:")
        else:
            print("Test logins (demo password for all: " + DEMO_PASSWORD + "):")
        for role in ROLES:
            print(f"  {role:<12} username {_username(role, 1)}")
    return added


if __name__ == "__main__":
    load_dotenv()
    seed()
