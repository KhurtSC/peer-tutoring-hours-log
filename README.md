# Peer Tutoring Matching and Hours Log

## 1. Title, description and live URL

Matches students who need help with peer tutors by subject and schedule, logs
tutoring sessions, and reports each tutor's service hours. CS-06 case study,
ELEC4-B, SY 2026-2027, 1st semester.

**Live URL:** https://peer-tutoring-hours-log.onrender.com/

> The free host sleeps when nobody uses it, so the first visit can take about a minute.
> Log in with one of the test accounts in section 12.

## 2. Problem, objectives and users

**Problem:** students who need help and students willing to tutor cannot find
each other, and tutors' service hours are recorded on paper.

**Objectives:**
- Match tutee requests to tutors by subject and schedule, with no double-booking.
- Log tutoring sessions and their hours.
- Report each tutor's service hours and who has earned a certificate.

**Users:**

| Role | Can do |
| --- | --- |
| Coordinator | Manage users, view reports, the certificate list and the Pipeline page |
| Tutor | Set subjects and free times, book and log sessions |
| Tutee | Request tutoring, view their sessions |

## 3. Features

- Login with three roles, user creation and strong password rules
- Tutor profiles with subjects and free times
- Tutee requests by form or CSV, checked and cleaned with a reason for every rejected row
- Matching by subject and schedule, with no overlapping sessions for tutor or tutee
- Tutor performance recommendations: eligible matches are ordered by a 0-100 score from completed hours (50%), completion rate (30%) and distinct tutees helped (20%); tutors without completed or cancelled sessions start at 50 and are labelled New
- Session log with hours, service-hours summary, chart, export and certificate list
- Add, view, edit and delete profiles, requests and sessions
- Philippine holiday check (Nager.Date) and pages that work on a phone
- Week calendars, laid out like Google Calendar, for picking times instead of typing them: requests, booking and editing sessions, and free times
- Optional Google Calendar sync: booked sessions are added to, updated in and removed from the tutor's and tutee's Google Calendars
- Light and dark themes (follows the device, with a switch in the top bar)

**Pages by role** (`pages.py`, `templates/`):

| Page | Path | Who | What it does |
| --- | --- | --- | --- |
| Login | `/login` | Everyone | Username and password, with the lockout message after 5 wrong tries |
| Dashboard | `/` | Everyone | Numbers and shortcuts for the role |
| Users | `/users` | Coordinator | Create, edit and delete accounts |
| Free times | `/availability` | Tutor | Add, edit and delete free times on a weekly calendar |
| Requests | `/requests` | Everyone | Tutees ask for tutoring on a week calendar; tutors see open requests; coordinators see all; ranked matching tutors at `/requests/<id>` |
| Sessions | `/sessions` | Everyone | Session log with status filter; tutors book (`/sessions/new`), edit, complete, cancel and delete |
| Hours | `/reports` | Coordinator, Tutor | Hours per tutor, chart (`/reports/chart.png`), CSV export (`/reports/hours.csv`) and certificate list; coordinators also see the Top performers KPI table |
| Calendar | `/calendar` | Everyone | Connect or disconnect Google Calendar (reached from the "Connect Google Calendar" links) |
| Pipeline | `/pipeline` | Coordinator | See below |
| Architecture | `/architecture` | Everyone | The system architecture page |

Booking from a page uses the same rules as the API (`services/booking.py`), so
a clash, a holiday or a wrong tutee is refused the same way in both.

**Pipeline page** (`/pipeline`, coordinator): the diagram, a form to run the
pipeline or upload a CSV, the last run per stage, and every rejected row with its reason.

| Desktop | Phone |
| --- | --- |
| ![Pipeline page on a desktop](docs/screenshots/pipeline-desktop.png) | ![Pipeline page on a phone](docs/screenshots/pipeline-phone.png) |

**Main pages** (all screenshots: [`ai-slop/main-screen/after/`](ai-slop/main-screen/after/)):

| Page | Desktop | Phone |
| --- | --- | --- |
| Login | ![Login on a desktop](ai-slop/main-screen/after/after-login-desktop-light.png) | ![Login on a phone](ai-slop/main-screen/after/after-login-phone-light.png) |
| Coordinator dashboard | ![Coordinator dashboard on a desktop](ai-slop/main-screen/after/after-dashboard-coordinator-desktop-light.png) | ![Coordinator dashboard on a phone](ai-slop/main-screen/after/after-dashboard-coordinator-phone-light.png) |
| Tutee requests (week calendar) | ![Requests on a desktop](ai-slop/main-screen/after/after-requests-tutee-desktop-light.png) | ![Requests on a phone](ai-slop/main-screen/after/after-requests-tutee-phone-light.png) |
| Tutor: book a session | ![Book a session on a desktop](ai-slop/main-screen/after/after-book-session-desktop-light.png) | ![Book a session on a phone](ai-slop/main-screen/after/after-book-session-phone-light.png) |
| Tutor: free times | ![Free times on a desktop](ai-slop/main-screen/after/after-free-times-desktop-light.png) | ![Free times on a phone](ai-slop/main-screen/after/after-free-times-phone-light.png) |
| Sessions | ![Sessions on a desktop](ai-slop/main-screen/after/after-sessions-coordinator-desktop-light.png) | ![Sessions on a phone](ai-slop/main-screen/after/after-sessions-coordinator-phone-light.png) |
| Hours report | ![Hours report on a desktop](ai-slop/main-screen/after/after-hours-report-desktop-light.png) | ![Hours report on a phone](ai-slop/main-screen/after/after-hours-report-phone-light.png) |

## 4. Tech stack and installed modules

| Part | Used |
| --- | --- |
| Language | Python 3.13 (`.python-version`; 3.11 or newer works) |
| Framework | Flask 3.1 |
| Database | SQLite (built-in `sqlite3`) |
| Frontend | Jinja2 templates, plain HTML, CSS and JavaScript (week calendar, theme switch, delete confirmation), Mermaid (from its CDN) for the pipeline diagram |
| Charts | Matplotlib |
| External API calls | requests |
| Settings | python-dotenv |
| Passwords | Werkzeug (`werkzeug.security`, scrypt hashes) |
| Testing | built-in `unittest`, Flask test client, `unittest.mock` |
| Hosting | Render (gunicorn) |

**Installed modules** (`pip list`; the same versions are in `requirements.txt`, made with `pip freeze`):

```
blinker 1.9.0             gunicorn 27.0.1          packaging 26.4
certifi 2026.11.20        idna 3.22                pillow 13.0.0
charset-normalizer 3.5.3  itsdangerous 2.2.0       pyparsing 3.3.3
click 8.5.1               Jinja2 3.1.6             python-dateutil 4.0.0
contourpy 1.4.0           kiwisolver 1.5.1         python-dotenv 1.2.4
cycler 0.12.1             MarkupSafe 3.0.4         requests 2.34.2
Flask 3.1.3               matplotlib 3.11.2        tzdata 2026.6
fonttools 4.69.1          numpy 2.5.5              urllib3 2.8.0
                                                   Werkzeug 3.1.9
```

Installed directly: Flask, gunicorn, matplotlib, python-dotenv and requests. The
rest are installed by these as their dependencies.

## 5. System architecture

The full architecture page is at `/architecture` on the live site and in
[`docs/architecture.html`](docs/architecture.html).

```mermaid
flowchart TB
    U["Coordinator, Tutor, Tutee<br>(browser or phone)"] -- HTTPS --> R["Render<br>gunicorn"]
    R --> P["Flask pages<br>pages.py + templates"]
    R --> A["REST API<br>api.py, JSON"]
    P --> S["Services<br>booking, matching, validation,<br>holidays, reports, google_sync, payments"]
    A --> S
    PL["Pipeline<br>python -m pipeline.run"] --> S
    S -- SQL with ? placeholders --> D[("SQLite<br>9 tables")]
    S -- HTTPS, cached --> N["Nager.Date<br>PH holidays"]
    S -- HTTPS, OAuth 2.0, optional --> G["Google Calendar API<br>session events"]
    S -- HTTPS, test key --> PM["Xendit Payment Session<br>session payments"]
```

## 6. Pipeline diagram and stages

Run with `python -m pipeline.run`, or from the Pipeline page (`/pipeline`).
Details: [`docs/pipeline.md`](docs/pipeline.md).

```mermaid
flowchart LR
    A["Acquire<br>CSV file or upload"] --> B["Validate<br>fields and tutee email"]
    H[("Nager.Date<br>PH holidays")] -. holiday check .-> B
    B -- valid --> C["Clean<br>drop duplicates"]
    B -- invalid --> X["Rejected rows<br>with a reason"]
    C -- duplicate --> X
    C --> D["Process<br>match tutors"]
    D --> E[("Store<br>SQLite requests")]
    E --> F["Serve<br>REST API, pages,<br>rejected.csv"]
```

Each stage is a class in `pipeline/stages.py` that overrides `run(records)`.
`pipeline/run.py` runs them in order and passes each stage's output to the next.

| Stage | Input | What it does | Output |
| --- | --- | --- | --- |
| Acquire | `data/raw/requests.csv` or an uploaded CSV | Reads the rows and checks the columns `tutee_email, subject, date, start_time, end_time` | One record per row, with its file line number |
| Validate | Rows | Turns the tutee's email into their id, checks subject, date and times (`pipeline/validate.py`), and refuses Philippine holidays (`services/holidays.py`) | Cleaned requests; bad rows rejected with a reason |
| Clean | Cleaned requests | Drops a request that repeats an earlier row or one already saved (`pipeline/clean.py`) | Unique requests |
| Process | Unique requests | Finds matching tutors (`services/matching.py`): `pending` if a tutor fits, `unmatched` if none | Requests with a status |
| Store | Requests with a status | Saves them to the `requests` table | Saved requests |
| Serve | Saved requests | Writes `data/processed/rejected.csv`; the requests and their matches are served by `/api/requests`, `/api/requests/<id>/matches` and the pages | Saved requests |

Every stage writes one row to `pipeline_runs` (records in, records out,
rejected rows, run time, `done` or `failed`). Rejected rows and their reasons
go to `data/processed/rejected.csv` and appear on the Pipeline page. With the
sample CSV, 22 rows are saved and 5 are rejected (missing subject, a date that
does not exist, end before start, unknown tutee, `9am` instead of `09:00`).
Running it again saves nothing new, because Clean rejects repeated requests.

## 7. Course topics map

| Topic | File | Function or place |
| --- | --- | --- |
| Variables | `app.py`; `pipeline/run.py` | `create_app` (`secret_key`, `app`); `run_pipeline` (`run_id`, `records`, `rejected`) |
| Data types | `services/validation.py`; `models/session.py` | `clean_id` (str → int, bool check); `_to_minutes`, `duration_hours` (int, float) |
| Comments | every file | docstrings and `#` comments explaining why |
| Input | `api.py`; `pages.py`; `pipeline/stages.py` | `_json_body` reads and checks the JSON a user sends; `pipeline_page` reads an uploaded CSV; `Acquire.run` reads `requests.csv` |
| Arithmetic operators | `models/session.py`; `scripts/seed.py`; `pipeline/run.py` | `_to_minutes` (`*`, `+`), `duration_minutes` (`-`), `duration_hours` (`/`); `_planned_sessions` (`%`, `//`); `run_pipeline` (`* 1000` for milliseconds, `-` for rejected rows per stage) |
| Strings | `models/session.py`; `services/validation.py`; `pipeline/validate.py` | `_to_minutes` (`split`); `require_text` (`strip`, `lower`, f-strings); `validate_csv_request` (`strip`, `lower`, f-string reasons); `clean_day` |
| Numbers | `models/session.py` | `duration_hours`, `to_dict` (`round`) |
| Selection (`if`/`elif`/`else`) | `scripts/seed.py`; `services/validation.py`; `pipeline/stages.py`; `services/matching.py` | `_planned_sessions`; `validate_user`; `Process.run` (`pending` or `unmatched`); `merge_slots` |
| `for` loop with `continue` | `api.py`; `services/db.py`; `pipeline/clean.py`; `pipeline/stages.py` | `_check_booking`; `_select`; `remove_duplicates`; `Validate.run` |
| `while` loop | `scripts/seed.py` | `_seed_users` |
| `break` | `services/validation.py` | `clean_subject` |
| Lists | `services/db.py`; `services/validation.py`; `pipeline/stages.py` | `_fetch_all`, `_select`; `validate_password` (`missing` list); each stage returns a list of records |
| Tuples | `models/constants.py`; `services/validation.py`; `pipeline/clean.py`; `pipeline/validate.py` | `ROLES`, `DAYS`, field tuples in `db.py`; `clean_time_range` returns a tuple; `request_key` returns a tuple; `DAY_NAMES` |
| Dictionaries | `models/user.py`; `api.py`; `scripts/seed.py`; `pipeline/stages.py` | `User.from_row`; `create_session` (dict comprehension); `_seed_users` (tuple keys); records are dicts; `Validate.run` maps each tutee email to an id |
| Sets | `models/user.py`; `api.py`; `scripts/seed.py`; `pipeline/clean.py`; `services/matching.py`; `pipeline/stages.py` | `ALLOWED_ACTIONS` (frozenset); `TUTEE_REQUEST_STATUSES`; `CANCELLED_SESSIONS`; duplicate detection in `remove_duplicates`; tutor sets and `-` in `NoClashRule`; missing columns in `Acquire._read` |
| Functions and modules | `auth.py`; whole project; `pipeline/` | `login_required`, `role_required` (decorators); one module per job; one class per stage in `stages.py`; rules in `validate.py` and `clean.py`; `run.py` runs them |
| Custom exceptions | `models/errors.py`; `app.py`; `pipeline/validate.py`; `pipeline/stages.py` | `AppError` and subclasses; `register_error_handlers`; `ValidationError` raised in `validate_csv_request`, caught in `Validate.run`, saved as the rejection reason |
| `try/except/else/finally` | `services/db.py`; `pipeline/run.py`; `pages.py` | `_connect`; `run_pipeline` (`try/except/finally`: every stage is logged); `pipeline_page` (`try/except/else`) |
| File input and output | `services/db.py`; `pipeline/stages.py`; `pages.py` | `init_db` reads `schema.sql`; `Acquire.run` reads `requests.csv`; `Serve.run` writes `rejected.csv`; `_pipeline_diagram` reads `docs/pipeline.md` |
| Recursion | `services/matching.py` | `merge_slots` joins touching free slots; base case: fewer than two slots |
| Classes and constructors | `models/user.py`; `models/session.py`; `models/errors.py`; `pipeline/stages.py`; `services/matching.py` | `User.__init__`, `Session.__init__`, `AppError.__init__` (calls `super()`); `Stage`, `MatchRule`; `Acquire.__init__` calls `super().__init__` |
| Access modifiers | `models/user.py`; `models/session.py`; `pipeline/stages.py`; `services/matching.py` | `_role` (protected), `__password_hash` (private); `_start_minutes`; protected `_rejected`, `_request`, `_slots` |
| Inheritance | `models/user.py`; `models/errors.py`; `pipeline/stages.py`; `services/matching.py` | `Coordinator`, `Tutor`, `Tutee` extend `User`; `ScheduleConflictError` extends `ConflictError`; six stages extend `Stage`; `FreeTimeRule` and `NoClashRule` extend `MatchRule` |
| Polymorphism | `models/user.py`; `api.py`; `pipeline/run.py`; `services/matching.py` | `dashboard_name`, `can_view_request`, `can_view_session` overridden per role and used in `list_requests`, `list_sessions`; `run_pipeline` calls `stage.run()` on every stage; `find_matches` calls `rule.allowed_tutors()` on every rule |
| Git and GitHub | repository | feature branch `feature/backend-data-deploy`, pull request; feature branch `feature/pipeline-matching`, pull request; feature branch `feature/pages-reports` |

**Member 3 (pages, sessions, hours report, holiday service, Google Calendar):**

| Topic | File | Function or place |
| --- | --- | --- |
| Variables and data types | `services/reports.py`; `services/google_sync.py` | `hours_by_tutor` (`count` int, `hours` float, `certificate` bool); `_access_token` (`expires_at` float seconds) |
| Input | `pages.py` | `_form` reads every page form; `login` reads the username and password; `calendar_busy` reads `?start=` and `?days=` |
| Arithmetic operators | `services/reports.py`; `services/google_sync.py` | `hours_by_tutor` (`+=` per session); `_access_token` (`time.time() + expires_in - EXPIRY_MARGIN_SECONDS`) |
| Strings | `pages.py`; `services/reports.py` | `_safe_next` (`startswith`, only links inside the site); `report_csv` (f-string `:.2f`); clash messages in `_slot_picker_data` |
| Selection (`if`/`elif`/`else`) | `pages.py`; `services/reports.py` | `index` (different numbers per role); `chart_png` (light or dark chart theme) |
| `for` loop with `continue` | `services/reports.py`; `services/booking.py` | `hours_by_tutor` skips sessions that are not completed; `check_booking` skips cancelled sessions |
| Lists | `services/reports.py`; `pages.py` | `certificate_list` (list comprehension); `sessions_page` (list comprehension with a role check) |
| Dictionaries | `services/reports.py`; `services/booking.py`; `services/holidays.py` | `hours_by_tutor` (`{tutor_id: [sessions, hours]}`); `book_session` (dict comprehension of request defaults); `_cache` (`{year: set of dates}`) |
| Sets | `services/holidays.py`; `services/google_sync.py` | `_fetch_year` returns a set of dates; `busy_times` leaves out the event ids in `db.get_calendar_event_ids` |
| Sorting with a key | `services/reports.py` | `hours_by_tutor` (`lambda`: most hours first, then by name) |
| Functions and modules | `pages.py`; `services/` | `page_role_required(*roles)` (a decorator that takes arguments); one module per job: `booking`, `holidays`, `reports`, `google_sync`, `calendar` |
| Custom exceptions | `services/google_sync.py`; `pages.py` | `GoogleError` (constructor stores a message safe to show); pages catch `AppError` and show `.message` (`requests_page`, `session_new`) |
| `try/except/else` | `pages.py`; `services/holidays.py` | `login` (`except TooManyRequests`, `else` logs in); `holidays_for_year` (several `except` blocks, most specific first, then `else` caches) |
| File input and output | `services/reports.py`; `pages.py` | `report_csv` writes CSV with the `csv` module; `chart_png` writes a PNG with Matplotlib; `reports_csv` sends the CSV as a download |
| Classes and polymorphism | `pages.py`; `models/user.py` | `requests_page` and `sessions_page` call `user.can_view_request` / `can_view_session`, overridden per role |
| External APIs | `services/holidays.py`; `services/google_sync.py` | Nager.Date with timeout, cache and soft failure; Google Calendar with OAuth 2.0 |

## 8. REST API

All endpoints are under `/api`, take and return JSON, and use a login cookie set by `POST /api/login`.

**Status codes:** 200 OK (read or update), 201 Created, 204 No Content (deleted), 400 invalid input or holiday, 401 not logged in or wrong password, 403 role or owner not allowed, 404 not found, 405 wrong method, 409 conflict (username or email taken, request already matched, double-booking), 413 request body larger than 2 MB, 429 too many failed logins, 500 server bug.

**Error format (every error):** `{"error": "message"}`

**Validation:** every POST and PUT is validated. Requests and availability use `validate_request` / `validate_availability` from `pipeline/validate.py`. Users and sessions use `services/validation.py`. A PUT may send only the fields that change; the rest keep their current values, and the merged record is validated as a whole.

| Method | Path | Description | Request body | Sample response | Role |
| --- | --- | --- | --- | --- | --- |
| POST | `/api/login` | Log in with a username (not an email) | `{"username": "tutor1", "password": "PeerTutoring#2026"}` | 200 `{"user": {"id": 21, "username": "tutor1", "full_name": "...", "email": "...", "role": "tutor"}, "dashboard": "Tutor Dashboard"}`; 401 wrong username or password; 429 locked out | Everyone |
| POST | `/api/logout` | Log out | none | 200 `{"message": "Logged out."}` | Everyone |
| GET | `/api/users?role=tutor` | List users (role filter optional) | none | 200 `[{"id": 21, "username": "tutor1", "full_name": "...", "email": "...", "role": "tutor"}]` | Coordinator |
| POST | `/api/users` | Create a user (password must follow the rules below) | `{"username": "nina.garcia", "full_name": "Nina Garcia", "email": "nina@example.com", "password": "Strong#Pass2026", "role": "tutee"}` | 201 the new user (no password); 409 username or email taken | Coordinator |
| GET | `/api/users/<id>` | One user | none | 200 user | Coordinator |
| PUT | `/api/users/<id>` | Edit username, name, email or password (role cannot change) | `{"full_name": "Nina G. Garcia"}` | 200 user | Coordinator |
| DELETE | `/api/users/<id>` | Delete a user and their records (not yourself) | none | 204 | Coordinator |
| GET | `/api/availability?tutor_id=21` | List free times | none | 200 `[{"id": 1, "tutor_id": 21, "subject": "Physics", "day": "tue", "start_time": "13:00", "end_time": "17:00"}]` | Any logged-in user |
| POST | `/api/availability` | Add a free time for yourself | `{"subject": "Math", "day": "wed", "start_time": "08:00", "end_time": "12:00"}` | 201 the new slot | Tutor |
| GET | `/api/availability/<id>` | One free time | none | 200 slot | Any logged-in user |
| PUT | `/api/availability/<id>` | Edit your free time | `{"end_time": "18:00"}` | 200 slot | Tutor (own) |
| DELETE | `/api/availability/<id>` | Delete your free time | none | 204 | Tutor (own) |
| GET | `/api/requests?status=pending` | List requests: tutees see their own, tutors see pending ones, coordinators see all | none | 200 `[{"id": 25, "tutee_id": 44, "subject": "Programming", "date": "2027-01-28", "start_time": "09:00", "end_time": "10:30", "status": "pending"}]` | Logged in |
| POST | `/api/requests` | Ask for tutoring (always starts as pending) | `{"subject": "Math", "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"}` | 201 the new request | Tutee |
| GET | `/api/requests/<id>` | One request | none | 200 request | Owner tutee, tutor (if pending), coordinator |
| PUT | `/api/requests/<id>` | Edit or cancel your request (status may only be `pending` or `cancelled`) | `{"status": "cancelled"}` | 200 request | Tutee (own) |
| DELETE | `/api/requests/<id>` | Delete your request | none | 204 | Tutee (own) |
| GET | `/api/requests/<id>/matches` | Tutors who fit the subject and schedule; an empty list on a Philippine holiday (no booking is possible then) | none | 200 `[{"tutor_id": 21, "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"}]` | Tutee (own), coordinator |
| GET | `/api/sessions?status=completed` | List sessions (each role sees only what it may) | none | 200 `[{"id": 1, "request_id": 1, "tutor_id": 21, "tutee_id": 41, "date": "2026-11-10", "start_time": "13:00", "end_time": "14:00", "status": "completed", "duration_hours": 1.0}]` | Logged in |
| POST | `/api/sessions` | Book a session, from a request or directly | `{"request_id": 25}` or `{"tutee_id": 41, "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"}` | 201 the new session; 409 on a clash; 400 on a holiday | Tutor |
| GET | `/api/sessions/<id>` | One session | none | 200 session | Own tutor, own tutee, coordinator |
| PUT | `/api/sessions/<id>` | Move, complete or cancel your session | `{"status": "completed"}` | 200 session | Tutor (own) |
| DELETE | `/api/sessions/<id>` | Delete your session | none | 204 | Tutor (own) |
| GET | `/api/pipeline/last-run` | Every stage of the latest pipeline run | none | 200 `{"run_id": "seed-sample", "stages": [{"stage": "acquire", "status": "done", "records_in": 27, "records_out": 27, "errors": 0, "duration_ms": 1.0, "ran_at": "..."}]}` | Coordinator |

**Account security:**
- **Log in with a username**, not an email. Usernames are 3–30 characters (lowercase letters, digits, `.`, `_`, `-`) and start with a letter. They are stored in lowercase, so `Tutor1` and `tutor1` are the same account.
- **Password rules** (checked on every create and password change): 12–128 characters, with at least one lowercase letter, one uppercase letter, one digit and one symbol. A well-known password is refused, and so is a password that contains the username.
- Passwords are stored only as salted hashes (`werkzeug.security`, scrypt). The hash never leaves the `User` class or appears in any response.
- **Lockout:** after 5 wrong passwords for a username, that username is locked for 15 minutes (429). A correct login resets the count.
- Wrong username and wrong password get the same message and take the same time, so the login cannot reveal which usernames exist.
- The login cookie is signed, HTTP-only and SameSite=Lax. On the live site it is sent over HTTPS only (`SESSION_COOKIE_SECURE=1`). A login expires after 8 hours, and logging in starts a fresh session.

**Booking rules (`POST`/`PUT /api/sessions`):**
- The tutor is always the logged-in tutor. The tutee must be a real tutee.
- No overlap with another non-cancelled session of the same tutor **or** the same tutee (409). Back-to-back is fine: 13:00–14:00 then 14:00–15:00.
- No Philippine holidays (400), checked with `services.holidays.is_holiday`.
- Booking from a request sets the request to `matched`. Booking an already matched request returns 409.
- Cancelling or deleting a session puts its request back to `pending`. A cancelled session cannot be reopened; book a new one instead.

Tried in a REST client: import the requests above into Postman (or use the VS Code REST Client) against `http://127.0.0.1:5000`. Log in first so the cookie is stored.

With `curl` on the live site:

```bash
# Log in and save the login cookie
curl -c cookies.txt -H "Content-Type: application/json" \
     -d '{"username": "coordinator1", "password": "PeerTutoring#2026"}' \
     https://peer-tutoring-hours-log.onrender.com/api/login

# Use the cookie on a protected endpoint
curl -b cookies.txt https://peer-tutoring-hours-log.onrender.com/api/users
```

The Pipeline page (`/pipeline`, coordinator) is a browser page, not part of
the JSON API: `GET` shows the last run, `POST` runs the pipeline (optionally
with an uploaded CSV).

## 9. External APIs

| Name | Link | Used for | Key needed |
| --- | --- | --- | --- |
| Nager.Date | https://date.nager.at | Philippine public holidays, so no session is booked on one | No |
| Google Calendar API | https://developers.google.com/calendar/api | Optional: copy booked sessions into the tutor's and tutee's Google Calendars, and show the user's own Google events on the week calendar | Yes: an OAuth client (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`); off when blank |
| Xendit Payment Session | https://docs.xendit.co/apidocs/create-session | Optional: let tutees pay for completed sessions using a hosted checkout; payment state is checked server-side | Yes: a test secret key (`XENDIT_SECRET_KEY`); off when blank |

**Nager.Date** (`services/holidays.py`):
- **Version:** v4 (`/api/v4/Holidays/PH/{year}`), because v3 is being retired. The address can be changed with `HOLIDAY_API_URL`.
- **Timeout:** 5 seconds per call. Only holidays of type `Public` count.
- **Caching:** each year is fetched once and kept in memory, so a page or booking does not wait for the service every time. After a failure, the service is not asked again for 5 minutes.
- **When the service is down:** booking still works, the date is treated as a normal day, and the booking and request pages show "Holiday check unavailable; please make sure the date is not a holiday." The problem is logged.
- In tests, the service is never called (`unittest.mock`).

**Google Calendar** (`services/google_sync.py`; setup in [`docs/google-calendar.md`](docs/google-calendar.md)):
- Each user connects their own Google account on the Calendar page (OAuth 2.0, the `calendar.events` permission only, with a `state` check against forged links).
- Booking, editing, cancelling or deleting a session adds, updates or removes the event. The app's database stays the source of truth: a Google problem is logged and never blocks a booking.
- Every call has a 5-second timeout. If a user removes the app's access in Google, the app disconnects them automatically.
- Refresh tokens are stored in the database without encryption; on Render's free tier they are wiped with the rest of the data on restart.

**Xendit** (`services/payments.py`):
- A tutor sets a price in PHP centavos (at least ₱100.00); only completed sessions can be paid.
- The server creates a Xendit hosted Payment Session and stores its id and amount. The tutor app never handles payment credentials.
- The return page retrieves the session from Xendit before showing it as paid. A redirect alone is not proof of payment; the retrieved session must be COMPLETED and its amount and currency must match. This app currently confirms on return; Xendit's webhooks are not configured in the app.
- `payment_rules.amount_due(session_id, tutee_id)` checks ownership, completion, price and prior payment. The pages use `payments.start_checkout(session_id, user_id, success_url, cancel_url)` for the redirect and `payments.confirm_payment(payment_id)` to verify the return; confirmation returns `paid`, `pending` or `failed`, or raises `PaymentError` when Xendit cannot be reached.
- Use only a `xnd_development_...` key for this project. Never commit the key or enter real card details.
- A checkout can be created more than once, but the database only marks one checkout as paid per session.

## 10. Installation and run

Needs Python 3.11 or newer (the project uses 3.13) and Git.

```bash
git clone <repository URL>
cd peer-tutoring-hours-log

# 1. Virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS / Linux

# 2. Install the exact versions and check them
pip install -r requirements.txt
pip list

# 3. Settings: copy the example and fill in SECRET_KEY
copy .env.example .env          # Windows  (macOS / Linux: cp .env.example .env)
python -c "import secrets; print(secrets.token_hex(32))"   # paste the result after SECRET_KEY=

# 4. Sample data (optional: the app also does this by itself when the database is empty)
python -m scripts.seed

# 5. Tests
python -m unittest discover -s tests -v

# 6. Run the server, then open http://127.0.0.1:5000
flask run
```

Other commands: `python -m pipeline.run` runs the processing pipeline.
`requirements.txt` was made with `pip freeze`.

## 11. Environment variables

Kept in `.env`, which is never committed. `.env.example` lists them with blank values.

| Name | Required | Purpose | Default when blank |
| --- | --- | --- | --- |
| `SECRET_KEY` | Yes in production | Signs the login cookie | A random key on each start (logins are lost on restart) |
| `DATABASE_PATH` | No | Where the SQLite file is | `data/tutoring.db` |
| `FLASK_DEBUG` | No | `1` turns on debug mode locally. Never on in production | Off |
| `AUTO_SEED` | No | `0` stops sample data from loading into an empty database | On |
| `SEED_PASSWORD` | No | Password for the sample accounts instead of the documented demo password. Must follow the password rules | `PeerTutoring#2026` |
| `SESSION_COOKIE_SECURE` | Yes in production | `1` sends the login cookie over HTTPS only. Leave blank locally (no HTTPS on 127.0.0.1) | Off |
| `GOOGLE_CLIENT_ID` | No | Google Calendar sync: the OAuth client ID (see `docs/google-calendar.md`) | Sync off |
| `GOOGLE_CLIENT_SECRET` | No | Google Calendar sync: the OAuth client secret | Sync off |
| `GOOGLE_REDIRECT_URI` | On Render, if sync is on | The callback URL registered in Google Cloud | This app's `/calendar/callback` address |
| `XENDIT_SECRET_KEY` | No | Xendit secret key for Hosted Checkout; use a `xnd_development_...` key | Payments off |

On Render, `SECRET_KEY` is generated by Render and `SESSION_COOKIE_SECURE=1` is set (see `render.yaml`), so no secret is ever written into the repository.

## 12. Database, sample data and test logins

**Database:** SQLite, one file (`data/tutoring.db`, ignored by Git). Tables are created by `services/schema.sql` when the app starts. Foreign keys are on, and CHECK rules block unknown roles and statuses, as well as end times that are not after start times.

| Table | Fields |
| --- | --- |
| `users` | id, username (unique, used to log in), full_name, email (unique), password_hash, role |
| `availability` | id, tutor_id, subject, day, start_time, end_time |
| `requests` | id, tutee_id, subject, date, start_time, end_time, status |
| `sessions` | id, request_id, tutor_id, tutee_id, date, start_time, end_time, status |
| `pipeline_runs` | id, run_id, stage, status, records_in, records_out, errors, duration_ms, ran_at |
| `google_tokens` | user_id, refresh_token, access_token, expires_at, connected_at (only for users who connected Google) |
| `calendar_events` | session_id, user_id, event_id (which Google event belongs to which session) |
| `tutor_prices` | tutor_id, price_centavos (integer PHP centavos; at least 10,000) |
| `payments` | id, session_id, amount_centavos, checkout_id, status, created_at, paid_at |

Dates are `YYYY-MM-DD`, times are 24-hour `HH:MM`, days are `mon` to `sun`. Subjects: Math, Physics, Chemistry, Programming, English, Statistics.

**Sample data** (`python -m scripts.seed`; safe to run again, and it runs by itself when the database is empty):

| Table | Rows |
| --- | --- |
| users | 60 (20 coordinators, 20 tutors, 20 tutees) |
| availability | 40 (two slots per tutor) |
| requests | 30 (matched, pending, unmatched and cancelled) |
| sessions | 24 (completed in November 2026, scheduled in January 2027, two cancelled), with no double-booking and no holidays |
| pipeline_runs | 6 (one sample run, `seed-sample`) |

All names are made up and all emails use `example.com`. Usernames are `coordinator1`–`coordinator20`, `tutor1`–`tutor20` and `tutee1`–`tutee20`. Passwords are stored only as hashes (`werkzeug.security`).

`data/raw/requests.csv` holds 22 valid request rows and 5 bad ones for the pipeline (columns `tutee_email,subject,date,start_time,end_time`).

**Test logins** (demo-only password, the same for every sample account; it follows the password rules):

| Role | Username | Password |
| --- | --- | --- |
| Coordinator | `coordinator1` | `PeerTutoring#2026` |
| Tutor | `tutor1` | `PeerTutoring#2026` |
| Tutee | `tutee1` | `PeerTutoring#2026` |

Any number from 1 to 20 works (for example `tutor7`). This password is public on purpose so the panel can test the sample accounts. It protects only made-up data. To use a private one, set `SEED_PASSWORD` before the database is first created.

## 13. Testing

```bash
python -m unittest discover -s tests -v
```

Covered: a normal, invalid and boundary case for every pipeline stage; the
validation, cleaning and matching rules; class methods, including inherited
and overridden ones (`Stage`, `MatchRule`, `User`, `Session`); every custom
exception; every API endpoint with the Flask test client; login, roles and
lockout; the seed script; and the Pipeline page.

Member 3's tests: every page for every role, including who may open what
(`tests/test_pages.py`); the holiday service with the API mocked: holiday, normal day,
timeout, connection error, bad reply and the cache (`tests/test_holidays.py`); the hours
report, certificate threshold, chart and CSV (`tests/test_reports.py`); Google Calendar
sync with Google mocked (`tests/test_google_sync.py`); and the week calendars and their
JSON routes (`tests/test_request_picker.py`, `tests/test_calendar.py`).

**Result:** 371 tests, all passing. Full output: [`docs/test-results.txt`](docs/test-results.txt), made with:

```bash
python -m unittest discover -s tests -v > docs/test-results.txt 2>&1
```

## 14. Deployment and free-tier limits

**Host:** Render free web service, set up from `render.yaml`.

1. On Render: **New → Blueprint**, pick this GitHub repository, and apply. Or create a **Web Service** by hand with these settings:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app`
   - Environment: `SECRET_KEY` (a long random value), `DATABASE_PATH=data/tutoring.db`, `WEB_CONCURRENCY=1`, `SESSION_COOKIE_SECURE=1`
2. Python version comes from `.python-version` (3.13).
3. Each push to `main` deploys again.
4. On start the app creates the tables and, if the database is empty, loads the sample data, so the test logins always work.

**Free-tier limits** (check Render's current docs before presenting):
- The service **sleeps after about 15 minutes** without visitors. The next visit takes roughly a minute to wake it, so open the live URL a few minutes before presenting.
- The disk is **not permanent**. The SQLite file is wiped on every restart or deploy, and the app then reloads the sample data. Anything added during a demo disappears after a restart. That is fine for this project, but a real system would need a persistent disk or a hosted database.
- A limited number of free instance hours per month, and one small instance, which is why only one gunicorn worker runs.

**Live URL:** https://peer-tutoring-hours-log.onrender.com/ (also add it to the repository About box and the Remarks column of the sign-up sheet).

## 15. AI slop vs. engineered comparison

**Matching (Member 1).** The first AI version, made from one short prompt and
never reviewed, is kept in [`ai-slop/`](ai-slop/README.md). The same 17
matching tests were run on both versions (`python ai-slop/run_tests.py`):

| Version | Passed | Failed |
| --- | --- | --- |
| AI slop | 10 | 7 |
| Engineered (`services/matching.py`) | 17 | 0 |

| Row | AI slop | Engineered |
| --- | --- | --- |
| Code structure | One function with four levels of nested loops and ifs | `MatchRule` base class with `FreeTimeRule` and `NoClashRule` |
| Readability | Comments repeat the code | Small classes named after what they check |
| Validation | None; guesses the day format, so no real slot ever matches | Requests are validated before matching (`pipeline/validate.py`) |
| Error handling | `9am` crashes with `ValueError` (500) | Bad rows are rejected with a reason before matching |
| Security | No checks of its own | Every caller validates first; the API checks who may see matches |
| Accessibility | Not applicable (no screen) | Not applicable |
| Responsiveness | Not applicable (no screen) | Not applicable |
| Performance | Parses every time inside the inner loop | Compares `HH:MM` text; clashes found once; set operations |
| Tests | None; fails 7 of 17 | Passes all 17, plus rule and recursion tests |
| Documentation | Does not say which day format it expects | Docstrings, `docs/pipeline.md`, this README |

**Main screens (Member 3).** The first UI (before) and the reviewed UI
(after) of the same pages: 11 pages, each on a desktop and a phone, in
[`ai-slop/main-screen/before/`](ai-slop/main-screen/before/) and
[`ai-slop/main-screen/after/`](ai-slop/main-screen/after/). They are taken with
`ai-slop/main-screen/take_screenshots.js`.

| Page | Before | After |
| --- | --- | --- |
| Tutee requests (desktop) | ![Requests before](ai-slop/main-screen/before/before-requests-tutee-desktop.png) | ![Requests after](ai-slop/main-screen/after/after-requests-tutee-desktop-light.png) |
| Coordinator dashboard (phone) | ![Dashboard before](ai-slop/main-screen/before/before-dashboard-coordinator-phone.png) | ![Dashboard after](ai-slop/main-screen/after/after-dashboard-coordinator-phone-light.png) |

| Row | Before | After |
| --- | --- | --- |
| Code structure | Shared layout and booking rules (`services/booking.py`) already in place; plain forms | Same structure, plus macros for the logo and tiles and one script (`static/slot_picker.js`) for every calendar |
| Readability | Dark green theme only | Navy and gold theme with light and dark modes (follows the device, with a switch), clearer headings, status badges, a dashboard with icon tiles |
| Validation | Dates and times typed into boxes; checked by the server | A week calendar picks the time and warns early (clashes, holidays, outside free time); the server still checks everything |
| Error handling | Error messages shown on the form | Same, plus early warnings on the calendar before the form is sent |
| Security | Deletes happened on one click | A confirmation dialog before every delete; role checks on every page (unchanged) |
| Accessibility | Default-sized buttons and inputs | 44px touch targets, visible focus outline, labels on every field; without JavaScript the typed boxes stay |
| Responsiveness | No phone-specific layout rules | Phone layout: stacked forms, full-width buttons, a 3-day calendar, scrollable tables |
| Performance | Holidays cached per year (unchanged) | Same; Google Calendar calls have a 5-second timeout and never block a booking |
| Tests | Page, holiday and report tests | Plus week calendar, Google sync and JSON route tests (371 in total) |
| Documentation | README sections not yet written | This README, `docs/google-calendar.md`, docstrings |

## 16. AI usage disclosure

| Member | Tool | Used for |
| --- | --- | --- |
| Member 1 | Claude (Anthropic) | Drafting the pipeline, validation, matching, Pipeline page and their tests, which were reviewed, run and tested; generating the unreviewed matching version in `ai-slop/` |

| Member 3 | Claude (Anthropic) | Drafting the pages, templates, styles, week calendars, booking service, holiday service, hours report, Google Calendar sync, their tests and this README's Member 3 sections, which were reviewed, run and tested; taking the before and after screenshots |

> TODO (Member 2): add your row.

## 17. Contributors

| Member | Name | GitHub | Role |
| --- | --- | --- | --- |
| Member 1 | Khurt Calicdan | [@KhurtSC](https://github.com/KhurtSC) | Pipeline and Matching |
| Member 2 | King Charles Arwin C. Volante | [@codew-kicha](https://github.com/codew-kicha) | Backend, Data and Deployment |
| Member 3 | Mark Allen Medrano | [@Aizz27](https://github.com/Aizz27) | Pages, Sessions and Reports |
