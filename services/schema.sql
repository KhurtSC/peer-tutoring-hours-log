-- Database schema for the Peer Tutoring Matching and Hours Log.
-- Field names follow the shared contract agreed with Members 1 and 3.
-- "IF NOT EXISTS" makes this safe to run on every start-up.
-- Times are stored as 'HH:MM' text, so comparing them as text works
-- ('09:00' < '13:30'), which lets SQLite check end_time > start_time.

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,  -- used to log in (stored in lowercase)
    full_name     TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('coordinator', 'tutor', 'tutee'))
);

CREATE TABLE IF NOT EXISTS availability (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tutor_id   INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    subject    TEXT NOT NULL,
    day        TEXT NOT NULL CHECK (day IN ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')),
    start_time TEXT NOT NULL,
    end_time   TEXT NOT NULL,
    CHECK (end_time > start_time)
);

CREATE TABLE IF NOT EXISTS requests (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tutee_id   INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    subject    TEXT NOT NULL,
    date       TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time   TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'pending'
               CHECK (status IN ('pending', 'matched', 'unmatched', 'cancelled')),
    CHECK (end_time > start_time)
);

-- request_id is optional: a tutor may log a session that did not come from a
-- request. If the request is deleted, the session keeps its hours.
CREATE TABLE IF NOT EXISTS sessions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER REFERENCES requests (id) ON DELETE SET NULL,
    tutor_id   INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    tutee_id   INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    date       TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time   TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'scheduled'
               CHECK (status IN ('scheduled', 'completed', 'cancelled')),
    CHECK (end_time > start_time)
);

-- One row per pipeline stage per run. All stages of one run share a run_id.
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT NOT NULL,
    stage       TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('done', 'failed')),
    records_in  INTEGER NOT NULL DEFAULT 0,
    records_out INTEGER NOT NULL DEFAULT 0,
    errors      INTEGER NOT NULL DEFAULT 0,
    duration_ms REAL NOT NULL DEFAULT 0,
    ran_at      TEXT NOT NULL
);

-- Google Calendar sync (services/google_sync.py). One row per user who
-- connected their Google Calendar. The refresh token lets the app add events
-- for them later; it only has the calendar.events permission. Deleting the
-- user deletes the row.
CREATE TABLE IF NOT EXISTS google_tokens (
    user_id       INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    refresh_token TEXT NOT NULL,
    access_token  TEXT,
    expires_at    REAL NOT NULL DEFAULT 0,  -- Unix time when access_token stops working
    connected_at  TEXT NOT NULL
);

-- Which Google event belongs to which session in whose calendar, so editing
-- or cancelling a session can update or remove the same event.
CREATE TABLE IF NOT EXISTS calendar_events (
    session_id INTEGER NOT NULL REFERENCES sessions (id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    event_id   TEXT NOT NULL,
    PRIMARY KEY (session_id, user_id)
);

-- Demo payments (PayMongo test mode). Money is stored as whole centavos.
CREATE TABLE IF NOT EXISTS tutor_prices (
    tutor_id        INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    price_centavos INTEGER NOT NULL CHECK (price_centavos >= 10000)
);

CREATE TABLE IF NOT EXISTS payments (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      INTEGER NOT NULL REFERENCES sessions (id) ON DELETE CASCADE,
    amount_centavos INTEGER NOT NULL CHECK (amount_centavos > 0),
    status          TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'paid', 'failed')),
    checkout_id     TEXT UNIQUE,  -- PayMongo Checkout Session id
    created_at      TEXT NOT NULL,
    paid_at         TEXT
);

-- A session can have many attempts but only one successful payment.
CREATE UNIQUE INDEX IF NOT EXISTS one_paid_payment
    ON payments (session_id) WHERE status = 'paid';