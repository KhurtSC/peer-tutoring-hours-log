# Handoff from Member 2 (Backend, Data and Deployment)

For Members 1 and 3. Branch: `feature/backend-data-deploy`. All 218 tests pass
(`python -m unittest discover -s tests -v`, saved in `docs/test-results.txt`).

---

## 1. What's done (Member 2)

### Files

| File | What it does |
| --- | --- |
| `app.py` | `create_app()` plus the module-level `app` for `gunicorn app:app`. Loads `.env`, registers blueprints and JSON error handlers, creates tables, and auto-seeds an empty database |
| `api.py` | The REST API under `/api` (blueprint `api`) |
| `auth.py` | `authenticate(username, password)` (with lockout), `log_in`, `log_out`, `current_user()`, and the decorators `login_required` (401) and `role_required(*roles)` (403) |
| `pages.py` | Page blueprint for **Member 3**. It holds only a placeholder `/` and `/architecture` (mine) |
| `models/errors.py` | Custom exceptions with status codes |
| `models/constants.py` | Roles, days, subjects, statuses, date/time formats |
| `models/user.py` | `User` → `Coordinator`, `Tutor`, `Tutee`; `User.from_row(row)` |
| `models/session.py` | `Session` with `duration_hours()` |
| `services/db.py`, `services/schema.sql` | All SQL; the five tables |
| `services/validation.py` | `validate_user`, `validate_session`, and shared helpers (`clean_date`, `clean_time`, `clean_time_range`, `clean_subject`, `clean_id`) |
| `scripts/seed.py` | `python -m scripts.seed`, safe to rerun |
| `data/raw/requests.csv` | 22 valid rows and 5 bad rows (see section 3) |
| `docs/architecture.html` | Architecture page, also served at `/architecture` |
| `docs/README-member2.md` | My README sections 8, 10, 11, 12 and 14, plus my course-topic rows |
| `render.yaml`, `.python-version`, `requirements.txt`, `.env.example` | Deployment and setup |
| `tests/base.py` | `ApiTestCase`: a fresh temporary database per test, fixture users, `login_as()`, holiday check mocked. **Reuse it in your tests** |
| **Stubs** | `pipeline/validate.py`, `services/matching.py`, `pipeline/run.py` (Member 1) and `services/holidays.py` (Member 3). Each is marked `# TEMPORARY STUB` at the top |

### How to run

```bash
python -m venv .venv && .venv\Scripts\activate     # (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env                              # then set SECRET_KEY
python -m unittest discover -s tests -v
flask run                                           # http://127.0.0.1:5000
```

### Test logins (log in with the **username**; password `PeerTutoring#2026` for every sample account)

`coordinator1`, `tutor1`, `tutee1` (any number from 1 to 20).

### Account security (applies to your forms too)

- Logins use the **username**, not the email. Usernames: 3–30 characters, lowercase letters, digits, `.`, `_`, `-`, starting with a letter.
- Passwords: 12–128 characters, with a lowercase letter, an uppercase letter, a digit and a symbol. Common passwords and passwords that contain the username are refused. Use `services.validation.validate_password` / `validate_user`; don't write your own rules.
- 5 wrong passwords lock that username for 15 minutes (429). The login page must log in through `auth.authenticate(username, password)` so the lockout applies.
- Sessions expire after 8 hours. The cookie is HTTPS-only on Render (`SESSION_COOKIE_SECURE=1`).
- **An old local database must be deleted** (`data/tutoring.db`), because the `users` table gained a `username` column. It is recreated and reseeded on the next start.

### Live deploy notes

- Not deployed yet. `render.yaml` is ready: on Render choose **New → Blueprint** and select the repo. Build: `pip install -r requirements.txt`. Start: `gunicorn app:app`. Render generates `SECRET_KEY`.
- `render.yaml` also sets `SESSION_COOKIE_SECURE=1`. Optional: set `SEED_PASSWORD` there to keep the live sample accounts private (the README logins then use that password).
- Render's free disk is wiped on restart, and auto-seed refills the database so the logins keep working. Demo changes vanish after a restart.
- One gunicorn worker (`WEB_CONCURRENCY=1`) because SQLite and the first-start seed expect one writer.
- gunicorn does not run on Windows. Use `flask run` locally. It works on Render (Linux).

---

## 2. The contract

### Tables

| Table | Fields |
| --- | --- |
| `users` | id, username (unique, lowercase, used to log in), full_name, email (unique), password_hash, role |
| `availability` | id, tutor_id, subject, day, start_time, end_time |
| `requests` | id, tutee_id, subject, date, start_time, end_time, status |
| `sessions` | id, request_id (nullable), tutor_id, tutee_id, date, start_time, end_time, status |
| `pipeline_runs` | id, run_id, stage, status, records_in, records_out, errors (a count), duration_ms, ran_at |

Dates are `YYYY-MM-DD`, times are `HH:MM` (24-hour), and days are `mon`–`sun`. Roles: `coordinator`, `tutor`, `tutee`. Request status: `pending`, `matched`, `unmatched`, `cancelled`. Session status: `scheduled`, `completed`, `cancelled`. Stage status: `done`, `failed`. Subjects (`models/constants.py`): Math, Physics, Chemistry, Programming, English, Statistics. Foreign keys are on, and CHECK rules enforce the enums and `end_time > start_time`.

### `services/db.py` (plain dicts in and out; keys are the column names)

Each function opens and closes its own connection. Inside the Flask app it uses `app.config["DATABASE_PATH"]`; in scripts it uses the `DATABASE_PATH` environment variable or `data/tutoring.db`.

| Function | Returns |
| --- | --- |
| `init_db()` | None; creates the tables if missing |
| `get_connection()` | an open `sqlite3.Connection` (rows act like dicts, foreign keys on). Close it yourself |
| `count_rows(table)` | int |
| `get_users(role=None)` | list of user dicts (**includes `password_hash`**; never send it to a page, use `User.from_row(row).to_dict()`) |
| `get_user(user_id)`, `get_user_by_username(username)`, `get_user_by_email(email)` | dict or `None` |
| `add_user(data)` → new id; `update_user(id, data)` → bool; `delete_user(id)` → bool (cascades) | |
| `get_availability(tutor_id=None)` | list of dicts |
| `get_availability_slot(id)` | dict or `None` |
| `add_availability(data)` → new id; `update_availability(id, data)`, `delete_availability(id)` → bool | |
| `get_requests(status=None, tutee_id=None)` | list of dicts |
| `get_request(id)` | dict or `None` |
| `add_request(data)` → new id (status defaults to `pending`) | |
| `update_request(id, data)` → bool; `update_request_status(id, status)` → bool (raises `ValidationError` for an unknown status); `delete_request(id)` → bool | |
| `get_sessions(tutor_id=None, status=None, tutee_id=None)` | list of dicts |
| `get_session(id)` | dict or `None` |
| `add_session(data)` → new id (status defaults to `scheduled`); `update_session(id, data)`, `delete_session(id)` → bool | |
| `add_pipeline_run(data)` → new id | one row per stage; all stages of a run share `run_id` |
| `get_last_run()` | list of every stage row of the newest run, in order; `[]` if none |

### Exceptions (`models/errors.py`)

| Exception | HTTP |
| --- | --- |
| `ValidationError` | 400 |
| `PermissionDeniedError` | 403 |
| `NotFoundError` | 404 |
| `ConflictError` (new: duplicate username or email, request already matched) | 409 |
| `ScheduleConflictError` (a subclass of `ConflictError`) | 409 |

All inherit `AppError(message)`, which has `.message` and `.status_code`. Raise them anywhere in an API route and `app.py` returns `{"error": message}` with the right code. 401 comes from `abort(401)` in `login_required`, and 429 from the login lockout. Unknown `/api` URLs (404), wrong methods (405) and crashes (500) are JSON too. Non-API pages get normal HTML error pages.

### Domain classes

- `User.from_row(row)` gives a `Coordinator`, `Tutor` or `Tutee` (fields: `id`, `username`, `full_name`, `email`, `role`). Methods: `check_password(raw)`, `to_dict()` (no hash), `can(action)` (inherited), and `dashboard_name()`, `can_view_request(row)`, `can_view_session(row)` (overridden per role).
- `Session.from_row(row)`: `duration_hours()` (exact float, 13:00–14:30 → 1.5), `duration_minutes()`, `to_dict()` (includes `duration_hours` rounded to 2 places).

---

## 3. Member 1: remaining tasks

1. **Replace the stubs and keep the signatures:**
   - `pipeline/validate.py`: `validate_request(row)` and `validate_availability(row)` return a cleaned dict or raise `ValidationError`. My API routes and the seed call them, so keep the output keys (`tutee_id, subject, date, start_time, end_time, status` and `tutor_id, subject, day, start_time, end_time`). The helpers in `services/validation.py` are available.
   - `services/matching.py`: `find_matches(request, availability, sessions)` returns a list of `{tutor_id, date, start_time, end_time}`, and `[]` means no match. The API passes only non-cancelled sessions. **Keep `overlaps(a, b)` as it is**: same date only, back-to-back allowed. `tests/test_overlaps.py` checks this contract.
   - `pipeline/run.py`: `run_pipeline()` must stay runnable as `python -m pipeline.run`.
2. **Pipeline stages** Acquire → Validate → Clean → Process → Store → Serve, each its own function or class, with form and CSV input (`data/raw/requests.csv`). Log each stage with `db.add_pipeline_run({...})`: `run_id, stage, status, records_in, records_out, errors, duration_ms, ran_at`.
3. **A rejection reason for every bad row.** The CSV columns are `tutee_email,subject,date,start_time,end_time`. Acquire or Clean must turn `tutee_email` into `tutee_id` (with `db.get_user_by_email`). The bad rows (data row number / file line number):

   | Data row | File line | Row | Expected reason |
   | --- | --- | --- | --- |
   | 23 | 24 | `tutee3@example.com,,2027-02-03,10:00,11:00` | subject missing |
   | 24 | 25 | `tutee4@example.com,Math,2027-02-30,10:00,11:00` | not a real date |
   | 25 | 26 | `tutee5@example.com,Physics,2027-02-04,15:00,14:00` | end before start |
   | 26 | 27 | `ghost@example.com,English,2027-02-05,10:00,11:00` | unknown tutee |
   | 27 | 28 | `tutee6@example.com,Chemistry,2027-02-09,9am,10:00` | bad time format |

   Rows 1–22 are valid future requests (February 2027). Each fits a seeded tutor's afternoon slot, so they should match.
4. **Matching** that uses inheritance, polymorphism, sets and one justified recursion.
5. **Pipeline page** reading `db.get_last_run()` or `GET /api/pipeline/last-run`. Mermaid diagram in the README and `docs/pipeline.md`. Include the holiday check in the diagram.
6. **AI slop before and after for matching.** Assemble the full 17-section README (my parts are in `docs/README-member2.md`).
7. **Pipeline and matching tests**: normal, invalid and boundary cases for each stage. `tests/base.py` (`ApiTestCase`, `run_db`) gives you a clean database.
8. **Handoff checklist:**
   - [ ] A valid CSV row reaches the database through the pipeline.
   - [ ] A bad row is rejected with a reason.
   - [ ] A request returns only tutors who match the subject and schedule (`GET /api/requests/<id>/matches`).
   - [ ] A clashing booking returns 409. (Already true in the API; keep it true with your `overlaps`.)
   - [ ] The last pipeline run appears on the Pipeline page.

---

## 4. Member 3: remaining tasks

1. **Replace the `services/holidays.py` stub with Nager.Date** (Philippine holidays), called from the backend: a timeout, caching (for example one fetch per year), a friendly failure message, and handling for error responses and rate limits (429). **Check the API version: v3 ends January 31, 2027.** Keep `is_holiday(date) -> bool` and never let it crash a booking: if the service is down, return `False` and log or show a friendly message. The API calls it as `holidays.is_holiday(date)`, so tests can patch `services.holidays.is_holiday` (`tests/base.py` already mocks it).
2. **Pages in `pages.py`** with templates for login, user forms, profiles and availability, requests, sessions, and a dashboard per role. Make them phone-friendly. Reuse `auth.current_user()`, `log_in()` and `log_out()`. For pages you probably want your own decorator that redirects to the login page instead of `abort(401)`. Call `services/db.py` directly, or the API. Catch `AppError` in form views and show `error.message`.
3. **Session log and service hours:** sum `Session.from_row(row).duration_hours()` over **completed** sessions per tutor, add a Matplotlib chart, a certificate list (required-hours threshold, see open questions), and an hours report export (CSV with the `csv` module).
4. **AI slop before and after for the main screen**, plus the Compare page.
5. **Tests for pages, hours, report and the holiday check** (mocked, including timeout and failure).
6. When the real pages and holiday check land, update the badges on `docs/architecture.html` (Planned/Simulated → Live).

---

## 5. Shared remaining items

- Assemble the README (Member 1) with all 17 sections in order. Each member writes their own parts and course-topic rows.
- Test-results screenshot: rerun `python -m unittest discover -s tests -v > docs/test-results.txt` after merging and take the screenshot.
- Deploy to Render, then put the live URL in the README, the repository About box and the sign-up sheet. Test the main workflow and holiday check on the live URL.
- Slides; rehearse twice with a timer on the live site.
- Each member commits from their own GitHub account on feature branches, with PRs reviewed by another member. Check that your Git name and email match your GitHub account.
- Add the instructor as a collaborator if the repository is private.
- Compare `docs/architecture.html` with the instructor's example (I did not have it) and adjust the layout if needed.

---

## 6. Open questions to agree on

1. **CSV columns:** `tutee_email,subject,date,start_time,end_time`, OK? (Member 1)
2. **Certificate threshold:** how many completed hours earn a certificate? Suggest a constant such as `REQUIRED_HOURS = 20` in `models/constants.py`. (Member 3, with the instructor's guide)
3. **Demo password:** one shared demo-only password (`PeerTutoring#2026`, which follows the password rules) is documented in the README so the panel can test the sample accounts. For the live site we can set a private `SEED_PASSWORD` instead. Which do we want?
4. **Tutors can read pending requests.** The starter table says requests are "Tutee (own); coordinator can read", but a tutor has to see open requests to book one (`POST /api/sessions` with `request_id`). I let tutors read **pending** requests only. Keep it, or should the pipeline do all booking?
5. **Subjects** are a fixed list of 6. Change it now if you need others, since validation and the seed depend on it.
6. **`ConflictError` (409)** was added as the parent of `ScheduleConflictError`, for duplicate usernames or emails and already-matched requests. OK?
7. **`pipeline_runs.errors`** stores a count. Rejection reasons themselves could go to `data/processed/rejected.csv`. Member 1's choice.
8. **Request status after a cancelled session:** I set it back to `pending` so it can be matched again. OK?
9. **CSV tutee column:** logins now use usernames. Should the CSV use `tutee_username` instead of `tutee_email`? Both are unique, so either works. (Member 1)
