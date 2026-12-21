"""All database access for the app (SQLite through the built-in sqlite3 module).

Every function takes and returns plain dictionaries whose keys match the
column names in schema.sql, so the rest of the team does not need SQL.

Safety rule: values always go in as "?" parameters, never pasted into the SQL
text, which blocks SQL injection. Table and column names ARE put into the SQL
text in the helper functions, but they only ever come from the constants in
this file, never from user input.
"""

import os
import sqlite3
from contextlib import contextmanager

from flask import current_app, has_app_context

from models.constants import REQUEST_STATUSES
from models.errors import ValidationError

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATABASE_PATH = os.path.join(BASE_DIR, "data", "tutoring.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "services", "schema.sql")

# Columns a caller may write for each table ("id" is created by SQLite).
# Course topic: tuples
USER_FIELDS = ("username", "full_name", "email", "password_hash", "role")
AVAILABILITY_FIELDS = ("tutor_id", "subject", "day", "start_time", "end_time")
REQUEST_FIELDS = ("tutee_id", "subject", "date", "start_time", "end_time", "status")
SESSION_FIELDS = ("request_id", "tutor_id", "tutee_id", "date", "start_time", "end_time", "status")
RUN_FIELDS = ("run_id", "stage", "status", "records_in", "records_out", "errors", "duration_ms", "ran_at")


# ---------------------------------------------------------------- connection

def _database_path():
    """Inside the Flask app use its config (tests set their own file);
    in scripts such as `python -m scripts.seed` fall back to the environment."""
    if has_app_context():
        return current_app.config["DATABASE_PATH"]
    return os.environ.get("DATABASE_PATH") or DEFAULT_DATABASE_PATH


def get_connection():
    """Open a new connection. Rows behave like dicts, and foreign keys are
    switched on (SQLite leaves them off unless asked, per connection)."""
    path = _database_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def _connect():
    """Open a connection, commit if everything worked, undo if anything failed,
    and always close it."""
    connection = get_connection()
    # Course topic: try/except/else/finally
    try:
        yield connection
    except Exception:
        connection.rollback()  # Undo a half-finished change...
        raise                  # ...and let the caller see the original error.
    else:
        connection.commit()    # Runs only when no exception happened.
    finally:
        connection.close()     # Runs every time, error or not.


def init_db():
    """Create the tables if they do not exist yet. Safe to call on every start."""
    # Course topic: file input and output (reading the schema file)
    with open(SCHEMA_PATH, encoding="utf-8") as schema_file:
        schema_sql = schema_file.read()
    with _connect() as connection:
        connection.executescript(schema_sql)


# ---------------------------------------------------------------- small helpers

def _fetch_all(sql, params=()):
    with _connect() as connection:
        # Course topic: lists, dictionaries (list comprehension of dicts)
        return [dict(row) for row in connection.execute(sql, params).fetchall()]


def _fetch_one(sql, params=()):
    with _connect() as connection:
        row = connection.execute(sql, params).fetchone()
    return dict(row) if row else None


def _select(table, filters):
    """SELECT * from a table, keeping only the filters whose value is not None.
    Example: _select("sessions", {"tutor_id": 3, "status": None})
    becomes  SELECT * FROM sessions WHERE tutor_id = ? ORDER BY id"""
    conditions = []
    params = []
    # Course topic: for loop, selection (if)
    for column, value in filters.items():
        if value is None:
            continue  # No filter for this column.
        conditions.append(f"{column} = ?")
        params.append(value)
    sql = f"SELECT * FROM {table}"
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    return _fetch_all(sql + " ORDER BY id", params)


def _insert(table, fields, data):
    """Insert one row using only the allowed fields and return its new id."""
    columns = [field for field in fields if field in data]
    placeholders = ", ".join("?" for _ in columns)
    sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
    with _connect() as connection:
        cursor = connection.execute(sql, [data[column] for column in columns])
        return cursor.lastrowid


def _update(table, fields, record_id, data):
    """Update the allowed fields given in data. Returns True if the row existed."""
    columns = [field for field in fields if field in data]
    if not columns:
        return _fetch_one(f"SELECT id FROM {table} WHERE id = ?", (record_id,)) is not None
    assignments = ", ".join(f"{column} = ?" for column in columns)
    params = [data[column] for column in columns] + [record_id]
    with _connect() as connection:
        cursor = connection.execute(f"UPDATE {table} SET {assignments} WHERE id = ?", params)
        return cursor.rowcount > 0


def _delete(table, record_id):
    """Delete one row. Returns True if it existed."""
    with _connect() as connection:
        cursor = connection.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))
        return cursor.rowcount > 0


def count_rows(table):
    """Number of rows in one of the five tables (used by the seed and tests)."""
    if table not in ("users", "availability", "requests", "sessions", "pipeline_runs"):
        raise ValueError(f"Unknown table: {table}")
    return _fetch_one(f"SELECT COUNT(*) AS total FROM {table}")["total"]


# ---------------------------------------------------------------- users

def get_users(role=None):
    return _select("users", {"role": role})


def get_user(user_id):
    return _fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))


def get_user_by_username(username):
    return _fetch_one("SELECT * FROM users WHERE username = ?", (username.strip().lower(),))


def get_user_by_email(email):
    return _fetch_one("SELECT * FROM users WHERE email = ?", (email.strip().lower(),))


def add_user(data):
    return _insert("users", USER_FIELDS, data)


def update_user(user_id, data):
    return _update("users", USER_FIELDS, user_id, data)


def delete_user(user_id):
    return _delete("users", user_id)


# ---------------------------------------------------------------- availability

def get_availability(tutor_id=None):
    return _select("availability", {"tutor_id": tutor_id})


def get_availability_slot(slot_id):
    return _fetch_one("SELECT * FROM availability WHERE id = ?", (slot_id,))


def add_availability(data):
    return _insert("availability", AVAILABILITY_FIELDS, data)


def update_availability(slot_id, data):
    return _update("availability", AVAILABILITY_FIELDS, slot_id, data)


def delete_availability(slot_id):
    return _delete("availability", slot_id)


# ---------------------------------------------------------------- requests

def get_requests(status=None, tutee_id=None):
    return _select("requests", {"status": status, "tutee_id": tutee_id})


def get_request(request_id):
    return _fetch_one("SELECT * FROM requests WHERE id = ?", (request_id,))


def add_request(data):
    """Insert a tutoring request. A new request is 'pending' unless told otherwise."""
    row = {"status": "pending", **data}
    return _insert("requests", REQUEST_FIELDS, row)


def update_request(request_id, data):
    return _update("requests", REQUEST_FIELDS, request_id, data)


def update_request_status(request_id, status):
    if status not in REQUEST_STATUSES:
        raise ValidationError(f"Request status must be one of: {', '.join(REQUEST_STATUSES)}.")
    return _update("requests", REQUEST_FIELDS, request_id, {"status": status})


def delete_request(request_id):
    return _delete("requests", request_id)


# ---------------------------------------------------------------- sessions

def get_sessions(tutor_id=None, status=None, tutee_id=None):
    return _select("sessions", {"tutor_id": tutor_id, "status": status, "tutee_id": tutee_id})


def get_session(session_id):
    return _fetch_one("SELECT * FROM sessions WHERE id = ?", (session_id,))


def add_session(data):
    row = {"status": "scheduled", **data}
    return _insert("sessions", SESSION_FIELDS, row)


def update_session(session_id, data):
    return _update("sessions", SESSION_FIELDS, session_id, data)


def delete_session(session_id):
    return _delete("sessions", session_id)


# ---------------------------------------------------------------- pipeline runs

def add_pipeline_run(data):
    """Save the log row of ONE stage. Call it once per stage, same run_id."""
    return _insert("pipeline_runs", RUN_FIELDS, data)


def get_last_run():
    """Return every stage row of the most recent run, in the order they ran.
    An empty list means the pipeline has never run."""
    latest = _fetch_one("SELECT run_id FROM pipeline_runs ORDER BY id DESC LIMIT 1")
    if latest is None:
        return []
    return _fetch_all("SELECT * FROM pipeline_runs WHERE run_id = ? ORDER BY id", (latest["run_id"],))


# ---------------------------------------------------------------- Google Calendar sync

def get_google_token(user_id):
    return _fetch_one("SELECT * FROM google_tokens WHERE user_id = ?", (user_id,))


def save_google_token(user_id, refresh_token, access_token, expires_at, connected_at):
    """Add or replace a user's Google tokens."""
    with _connect() as connection:
        connection.execute(
            "INSERT INTO google_tokens (user_id, refresh_token, access_token, expires_at, connected_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (user_id) DO UPDATE SET "
            "refresh_token = excluded.refresh_token, access_token = excluded.access_token, "
            "expires_at = excluded.expires_at, connected_at = excluded.connected_at",
            (user_id, refresh_token, access_token, expires_at, connected_at))


def update_google_access_token(user_id, access_token, expires_at):
    with _connect() as connection:
        connection.execute("UPDATE google_tokens SET access_token = ?, expires_at = ? WHERE user_id = ?",
                           (access_token, expires_at, user_id))


def delete_google_token(user_id):
    """Forget a user's Google connection and the events it created."""
    with _connect() as connection:
        connection.execute("DELETE FROM calendar_events WHERE user_id = ?", (user_id,))
        connection.execute("DELETE FROM google_tokens WHERE user_id = ?", (user_id,))


def get_calendar_event(session_id, user_id):
    row = _fetch_one("SELECT event_id FROM calendar_events WHERE session_id = ? AND user_id = ?",
                     (session_id, user_id))
    return row["event_id"] if row else None


def save_calendar_event(session_id, user_id, event_id):
    with _connect() as connection:
        connection.execute("INSERT OR REPLACE INTO calendar_events (session_id, user_id, event_id) "
                           "VALUES (?, ?, ?)", (session_id, user_id, event_id))


def delete_calendar_event(session_id, user_id):
    with _connect() as connection:
        connection.execute("DELETE FROM calendar_events WHERE session_id = ? AND user_id = ?",
                           (session_id, user_id))


def get_calendar_event_ids(user_id):
    """The Google event ids this app created in a user's calendar."""
    with _connect() as connection:
        rows = connection.execute("SELECT event_id FROM calendar_events WHERE user_id = ?",
                                  (user_id,)).fetchall()
    return {row["event_id"] for row in rows}


# ---------------------------------------------------------------- payments

def set_tutor_price(tutor_id, price_centavos):
    with _connect() as connection:
        connection.execute("INSERT OR REPLACE INTO tutor_prices (tutor_id, price_centavos) "
                           "VALUES (?, ?)", (tutor_id, price_centavos))


def get_tutor_price(tutor_id):
    """Price per session in centavos, or None if the tutor has not set one."""
    row = _fetch_one("SELECT price_centavos FROM tutor_prices WHERE tutor_id = ?", (tutor_id,))
    return row["price_centavos"] if row else None


def add_payment(session_id, amount_centavos, checkout_id, created_at):
    """Save a 'pending' payment and return its id."""
    fields = ("session_id", "amount_centavos", "checkout_id", "created_at")
    return _insert("payments", fields,
                   dict(zip(fields, (session_id, amount_centavos, checkout_id, created_at))))


def get_payments(session_id=None, status=None):
    return _select("payments", {"session_id": session_id, "status": status})


def get_payment_by_checkout(checkout_id):
    return _fetch_one("SELECT * FROM payments WHERE checkout_id = ?", (checkout_id,))


def get_payment(payment_id):
    return _fetch_one("SELECT * FROM payments WHERE id = ?", (payment_id,))


def is_session_paid(session_id):
    return bool(get_payments(session_id=session_id, status="paid"))


def mark_payment_paid(payment_id, paid_at):
    """True if this call marked it paid. False if the payment does not exist,
    or the session already has a successful payment."""
    try:
        with _connect() as connection:
            cursor = connection.execute(
                "UPDATE payments SET status = 'paid', paid_at = ? "
                "WHERE id = ? AND status != 'paid'", (paid_at, payment_id))
            return cursor.rowcount > 0
    except sqlite3.IntegrityError:
        return False


def mark_payment_failed(payment_id):
    with _connect() as connection:
        connection.execute("UPDATE payments SET status = 'failed' "
                           "WHERE id = ? AND status = 'pending'", (payment_id,))
