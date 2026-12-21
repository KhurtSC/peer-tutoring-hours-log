"""Browser page routes (HTML): login, dashboards, forms and reports.

Member 3 owns this file. Member 2 added /architecture; Member 1 added /pipeline.

Two rules for every view here:
- Pages are refused with a redirect to the login page (logged out) or a
  "not allowed" page (wrong role), never JSON: see page_role_required.
- AppError (bad input, clash, duplicate...) is caught and its message shown on
  the page. Otherwise app.py would turn it into JSON.

The rules themselves are not written here: users and bookings go through
services/booking.py (shared with the API), requests and free times through
pipeline/validate.py.
"""

import csv
import os
import secrets
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import (Blueprint, Response, abort, current_app, flash, redirect, render_template,
                   jsonify, request, send_from_directory, url_for)
from flask import session as flask_session  # The login cookie; not a tutoring Session.
from werkzeug.exceptions import TooManyRequests

from auth import authenticate, current_user, log_in, log_out
from models.constants import DAYS, LOCKOUT_MINUTES, REQUIRED_HOURS, ROLES, SESSION_STATUSES, SUBJECTS
from models.errors import AppError, PermissionDeniedError, ValidationError
from models.session import Session
from models.user import User
from pipeline.run import REJECTED_PATH, run_pipeline
from pipeline.validate import validate_availability, validate_request
from services import booking, calendar, db, google_sync, holidays, payments, performance, reports
from services.payment_rules import amount_due
from services.matching import find_matches

pages = Blueprint("pages", __name__)

PIPELINE_DOC = os.path.join(db.BASE_DIR, "docs", "pipeline.md")
MAX_UPLOAD_BYTES = 1_000_000  # 1 MB is far more than a requests CSV needs.


# ---------------------------------------------------------------- access control

# Course topic: functions (a decorator that takes arguments)
def page_role_required(*roles):
    """For pages: logged out -> login page; wrong role -> "not allowed" page (403).
    With no roles given, any logged-in user may open the page."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None:
                flash("Please log in first.", "error")
                return redirect(url_for("pages.login", next=request.full_path.rstrip("?")))
            if roles and user.role not in roles:
                return _not_allowed()
            return view(*args, **kwargs)
        return wrapper
    return decorator


def _not_allowed(message="Your role is not allowed to open this page."):
    return render_template("message.html", title="Not allowed", message=message), 403


def _get_or_404(fetch, record_id):
    record = fetch(record_id)
    if record is None:
        abort(404)
    return record


def _form():
    """The submitted form as a plain dict with trimmed text."""
    return {key: value.strip() for key, value in request.form.items()}


def _filled(data):
    """Leave out blank fields, so defaults (e.g. a request's date) can fill them."""
    return {key: value for key, value in data.items() if value != ""}


def _names():
    """{user id: full name}, for showing people instead of id numbers."""
    return {row["id"]: row["full_name"] for row in db.get_users()}


@pages.app_context_processor
def template_globals():
    return {"me": current_user(), "SUBJECTS": SUBJECTS, "DAYS": DAYS, "ROLES": ROLES,
            "SESSION_STATUSES": SESSION_STATUSES}


@pages.app_template_filter("hours")
def hours_filter(value):
    """1.5 -> '1.5', 2.0 -> '2', for showing hours."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


@pages.app_template_filter("peso")
def peso_filter(centavos):
    """15000 -> '₱150.00'. Money is stored as whole centavos."""
    return f"₱{centavos / 100:,.2f}"


# ---------------------------------------------------------------- login / logout

def _safe_next(target):
    """Only follow ?next= links inside this site (never //other-site.com)."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return None


@pages.route("/login", methods=["GET", "POST"])
def login():
    if current_user() is not None:
        return redirect(url_for("pages.index"))
    error = None
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            error = "Enter your username and password."
        else:
            try:
                user = authenticate(username, password)  # The lockout lives in here.
            except TooManyRequests:
                error = f"Too many failed logins. Try again in {LOCKOUT_MINUTES} minutes."
            else:
                if user is None:
                    error = "Invalid username or password."  # Same message for both cases.
                else:
                    log_in(user)
                    flash(f"Welcome, {user.full_name}.", "success")
                    return redirect(_safe_next(request.args.get("next")) or url_for("pages.index"))
    status = 200 if error is None else 401
    return render_template("login.html", error=error, username=username), status


@pages.post("/logout")
def logout():
    log_out()
    flash("You have logged out.", "success")
    return redirect(url_for("pages.login"))


# ---------------------------------------------------------------- dashboards

@pages.route("/")
def index():
    user = current_user()
    if user is None:
        return redirect(url_for("pages.login"))
    stats = {}
    if user.role == "coordinator":
        users = db.get_users()
        stats = {
            "tutors": sum(1 for row in users if row["role"] == "tutor"),
            "tutees": sum(1 for row in users if row["role"] == "tutee"),
            "pending": len(db.get_requests("pending")),
            "scheduled": len(db.get_sessions(status="scheduled")),
        }
    elif user.role == "tutor":
        stats = {
            "slots": len(db.get_availability(user.id)),
            "open_requests": len(db.get_requests("pending")),
            "scheduled": len(db.get_sessions(tutor_id=user.id, status="scheduled")),
            "hours": sum(Session.from_row(row).duration_hours()
                         for row in db.get_sessions(tutor_id=user.id, status="completed")),
        }
    else:
        my_requests = db.get_requests(tutee_id=user.id)
        stats = {
            "pending": sum(1 for row in my_requests if row["status"] == "pending"),
            "matched": sum(1 for row in my_requests if row["status"] == "matched"),
            "scheduled": len(db.get_sessions(tutee_id=user.id, status="scheduled")),
        }
    return render_template("dashboard.html", stats=stats)


# ---------------------------------------------------------------- users (coordinator)

@pages.route("/users", methods=["GET", "POST"])
@page_role_required("coordinator")
def users_page():
    error = None
    form = {}
    if request.method == "POST":
        form = _form()
        try:
            booking.create_user(form)
        except AppError as problem:
            error = problem.message
        else:
            flash(f"User {form['username'].lower()} was created.", "success")
            return redirect(url_for("pages.users_page"))
    role = request.args.get("role")
    if role not in ROLES:
        role = None
    users = [User.from_row(row).to_dict() for row in db.get_users(role)]  # No password hashes.
    form.pop("password", None)  # Never send a password back to the browser.
    return render_template("users.html", users=users, role=role, form=form, error=error), \
        (400 if error else 200)


@pages.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@page_role_required("coordinator")
def user_edit(user_id):
    existing = _get_or_404(db.get_user, user_id)
    error = None
    form = User.from_row(existing).to_dict()
    if request.method == "POST":
        form = {**form, **_form()}
        try:
            booking.update_user(existing, form)
        except AppError as problem:
            error = problem.message
        else:
            flash(f"User {form['username'].lower()} was saved.", "success")
            return redirect(url_for("pages.users_page"))
    form.pop("password", None)
    return render_template("user_edit.html", form=form, user_id=user_id, error=error), \
        (400 if error else 200)


@pages.post("/users/<int:user_id>/delete")
@page_role_required("coordinator")
def user_delete(user_id):
    existing = _get_or_404(db.get_user, user_id)
    if user_id == current_user().id:
        flash("You cannot delete your own account.", "error")
    else:
        db.delete_user(user_id)
        flash(f"User {existing['username']} was deleted.", "success")
    return redirect(url_for("pages.users_page"))


# ---------------------------------------------------------------- free times (tutor)

def _own_slot(slot_id):
    slot = _get_or_404(db.get_availability_slot, slot_id)
    if slot["tutor_id"] != current_user().id:
        raise PermissionDeniedError("You can only change your own free times.")
    return slot


_DAY_NAMES = dict(zip(DAYS, ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")))


def _slot_picker_data(user, editing_id=None):
    """The free-time form calendar: one repeating week with the tutor's free times."""
    events = [{"day": slot["day"], "start": slot["start_time"], "end": slot["end_time"],
               "kind": "slot", "status": None, "title": slot["subject"], "note": "free time",
               "clash": f"You already listed {slot['subject']} on {_DAY_NAMES[slot['day']]}s, "
                        f"{slot['start_time']}–{slot['end_time']}."}
              for slot in db.get_availability(tutor_id=user.id) if slot["id"] != editing_id]
    return {
        "mode": "weekly",
        "today": datetime.now(calendar.PHILIPPINE_TIME).strftime("%Y-%m-%d"),
        "events": events,
        "free": [],
        "legend": [["slot", "Your free times"], ["sel", "New free time"]],
    }


MIN_PRICE_CENTAVOS = 10000  # ₱100, the lowest price a tutor may set.


def _price_to_centavos(text):
    """'150' or '150.50' (pesos) -> 15000 or 15050 centavos. Raises ValidationError."""
    try:
        pesos = Decimal(text.replace(",", "").replace("₱", "").strip())
    except InvalidOperation:
        raise ValidationError("Enter the price as a number of pesos, for example 150.")
    if not pesos.is_finite() or pesos != pesos.quantize(Decimal("0.01")):
        raise ValidationError("Enter the price as a number of pesos, for example 150.")
    centavos = int(pesos * 100)
    if centavos < MIN_PRICE_CENTAVOS:
        raise ValidationError("The price must be at least ₱100.")
    if centavos > 100_000_00:
        raise ValidationError("The price must be at most ₱100,000.")
    return centavos


@pages.post("/availability/price")
@page_role_required("tutor")
def price_save():
    text = request.form.get("price", "")
    try:
        db.set_tutor_price(current_user().id, _price_to_centavos(text))
    except AppError as problem:
        flash(problem.message, "error")
    else:
        flash("Price per session saved.", "success")
    return redirect(url_for("pages.availability_page"))


@pages.route("/availability", methods=["GET", "POST"])
@page_role_required("tutor")
def availability_page():
    error = None
    form = {}
    if request.method == "POST":
        form = _form()
        try:
            db.add_availability(validate_availability({**form, "tutor_id": current_user().id}))
        except AppError as problem:
            error = problem.message
        else:
            flash("Free time added.", "success")
            return redirect(url_for("pages.availability_page"))
    slots = db.get_availability(current_user().id)
    slots.sort(key=lambda slot: (DAYS.index(slot["day"]), slot["start_time"]))
    return render_template("availability.html", slots=slots, form=form, error=error,
                           price=db.get_tutor_price(current_user().id),
                           picker=_slot_picker_data(current_user())), \
        (400 if error else 200)


@pages.route("/availability/<int:slot_id>/edit", methods=["GET", "POST"])
@page_role_required("tutor")
def availability_edit(slot_id):
    try:
        slot = _own_slot(slot_id)
    except PermissionDeniedError as problem:
        return _not_allowed(problem.message)
    error = None
    form = dict(slot)
    if request.method == "POST":
        form = {**form, **_form()}
        try:
            db.update_availability(slot_id, validate_availability({**form, "tutor_id": slot["tutor_id"]}))
        except AppError as problem:
            error = problem.message
        else:
            flash("Free time saved.", "success")
            return redirect(url_for("pages.availability_page"))
    return render_template("availability_edit.html", form=form, slot_id=slot_id, error=error,
                           picker=_slot_picker_data(current_user(), editing_id=slot_id)), \
        (400 if error else 200)


@pages.post("/availability/<int:slot_id>/delete")
@page_role_required("tutor")
def availability_delete(slot_id):
    try:
        _own_slot(slot_id)
    except PermissionDeniedError as problem:
        return _not_allowed(problem.message)
    db.delete_availability(slot_id)
    flash("Free time deleted.", "success")
    return redirect(url_for("pages.availability_page"))


# ---------------------------------------------------------------- requests

def _own_request(request_id):
    row = _get_or_404(db.get_request, request_id)
    if row["tutee_id"] != current_user().id:
        raise PermissionDeniedError("You can only change your own requests.")
    return row


def _picker_common(user):
    """Settings every calendar picker needs (static/slot_picker.js)."""
    return {
        "today": datetime.now(calendar.PHILIPPINE_TIME).strftime("%Y-%m-%d"),
        "google_configured": google_sync.is_configured(),
        "google_connected": google_sync.is_configured() and google_sync.is_connected(user.id),
        "calendar_url": url_for("pages.calendar_page"),
        "busy_url": url_for("pages.calendar_busy"),
        "holidays_url": url_for("pages.calendar_holidays", year=0).replace("/0.json", "/"),
    }


def _event(row, kind, title, note, clash=None, **extra):
    return {"date": row["date"], "start": row["start_time"], "end": row["end_time"],
            "kind": kind, "status": row.get("status"), "title": title, "note": note,
            "clash": clash, **extra}


def _picker_data(user, editing_id=None):
    """The request-form calendar: the tutee's own open requests, and when
    tutors are free for each subject."""
    events = [_event(r, "mine", r["subject"], r["status"],
                     clash=f"You already asked for {r['subject']} at {r['start_time']}–{r['end_time']}.")
              for r in db.get_requests()
              if r["tutee_id"] == user.id and r["id"] != editing_id
              and r["status"] in ("pending", "matched", "unmatched")]
    free = sorted({(slot["subject"], slot["day"], slot["start_time"], slot["end_time"])
                   for slot in db.get_availability()})
    return {
        **_picker_common(user),
        "mode": "request",
        "events": events,
        "free": [{"subject": s, "day": d, "start": a, "end": b} for s, d, a, b in free],
        "legend": [["free", "Tutor free"], ["mine", "Your requests"], ["google", "Google Calendar"],
                   ["holiday", "Holiday"], ["sel", "Your new request"]],
    }


def _session_picker_data(user, names, editing_id=None):
    """The booking-form calendar for a tutor: their free times, their own
    sessions, the open requests, and when each tutee is already booked."""
    subjects = _request_subjects()
    events, tutee_busy = [], {}
    for row in db.get_sessions():
        if row["id"] == editing_id or row["status"] == "cancelled":
            continue
        if row["tutor_id"] == user.id:
            who = names.get(row["tutee_id"], "?")
            subject = subjects.get(row["request_id"]) or "Session"
            events.append(_event(row, "session", f"{subject} · {who}", row["status"],
                                 clash=f"You already have a session then: {subject} with {who}, "
                                       f"{row['start_time']}–{row['end_time']}."))
        else:  # Only the times, so the tutor can avoid a clash for the tutee.
            tutee_busy.setdefault(row["tutee_id"], []).append(
                {"date": row["date"], "start": row["start_time"], "end": row["end_time"]})
    open_requests = {}
    if editing_id is None:
        for r in db.get_requests("pending"):
            open_requests[r["id"]] = {"date": r["date"], "start": r["start_time"], "end": r["end_time"],
                                      "subject": r["subject"], "tutee_id": r["tutee_id"]}
            events.append(_event(r, "open", f"{r['subject']} · {names.get(r['tutee_id'], '?')}",
                                 "open request", request_id=r["id"]))
    free = [{"subject": slot["subject"], "day": slot["day"], "start": slot["start_time"],
             "end": slot["end_time"]} for slot in db.get_availability(tutor_id=user.id)]
    return {
        **_picker_common(user),
        "mode": "session",
        "events": events,
        "free": free,
        "requests": open_requests,
        "tutee_busy": tutee_busy,
        "legend": [["free", "Your free time"], ["session", "Your sessions"], ["open", "Open requests"],
                   ["google", "Google Calendar"], ["holiday", "Holiday"], ["sel", "New session"]],
    }


@pages.route("/requests", methods=["GET", "POST"])
@page_role_required()
def requests_page():
    user = current_user()
    error = None
    form = {}
    if request.method == "POST":
        if user.role != "tutee":
            return _not_allowed("Only tutees can create requests.")
        form = _form()
        try:
            new_id = db.add_request(validate_request({**form, "tutee_id": user.id, "status": "pending"}))
        except AppError as problem:
            error = problem.message
        else:
            flash("Request created. Here are the tutors who can take it.", "success")
            return redirect(url_for("pages.request_detail", request_id=new_id))
    # Each role decides what it may see (polymorphism: can_view_request).
    rows = [row for row in db.get_requests() if user.can_view_request(row)]
    rows.sort(key=lambda row: (row["date"], row["start_time"]))
    picker = _picker_data(user) if user.role == "tutee" else None
    return render_template("requests.html", requests=rows, names=_names(), form=form,
                           picker=picker, error=error), (400 if error else 200)


@pages.route("/requests/<int:request_id>")
@page_role_required("tutee", "coordinator")
def request_detail(request_id):
    row = _get_or_404(db.get_request, request_id)
    if not current_user().can_view_request(row):
        return _not_allowed("You can only see your own requests.")
    holiday = holidays.is_holiday(row["date"])
    matches = []
    if not holiday and row["status"] in ("pending", "unmatched"):
        active = [s for s in db.get_sessions() if s["status"] != "cancelled"]
        eligible = find_matches(row, db.get_availability(), active)
        scores = performance.performance_by_tutor(db.get_users("tutor"), db.get_sessions())
        matches = performance.rank_matches(eligible, scores)
    return render_template("request_detail.html", req=row, matches=matches, holiday=holiday,
                           holiday_error=holidays.last_error(), names=_names())


@pages.route("/requests/<int:request_id>/edit", methods=["GET", "POST"])
@page_role_required("tutee")
def request_edit(request_id):
    try:
        row = _own_request(request_id)
    except PermissionDeniedError as problem:
        return _not_allowed(problem.message)
    if row["status"] == "matched":
        flash("This request already has a session. Ask the tutor to cancel it first.", "error")
        return redirect(url_for("pages.requests_page"))
    error = None
    form = dict(row)
    if request.method == "POST":
        form = {**form, **_form()}
        try:
            cleaned = validate_request({**form, "tutee_id": row["tutee_id"], "status": "pending"})
            db.update_request(request_id, cleaned)
        except AppError as problem:
            error = problem.message
        else:
            flash("Request saved.", "success")
            return redirect(url_for("pages.request_detail", request_id=request_id))
    return render_template("request_edit.html", form=form, request_id=request_id, error=error,
                           picker=_picker_data(current_user(), editing_id=request_id)), \
        (400 if error else 200)


@pages.post("/requests/<int:request_id>/cancel")
@page_role_required("tutee")
def request_cancel(request_id):
    try:
        row = _own_request(request_id)
    except PermissionDeniedError as problem:
        return _not_allowed(problem.message)
    if row["status"] == "matched":
        flash("This request already has a session. Ask the tutor to cancel it first.", "error")
    else:
        db.update_request_status(request_id, "cancelled")
        flash("Request cancelled.", "success")
    return redirect(url_for("pages.requests_page"))


@pages.post("/requests/<int:request_id>/delete")
@page_role_required("tutee")
def request_delete(request_id):
    try:
        _own_request(request_id)
    except PermissionDeniedError as problem:
        return _not_allowed(problem.message)
    db.delete_request(request_id)  # Linked sessions keep their hours.
    flash("Request deleted.", "success")
    return redirect(url_for("pages.requests_page"))


# ---------------------------------------------------------------- sessions

def _own_session(session_id):
    row = _get_or_404(db.get_session, session_id)
    if row["tutor_id"] != current_user().id:
        raise PermissionDeniedError("You can only change your own sessions.")
    return row


@pages.route("/sessions")
@page_role_required()
def sessions_page():
    user = current_user()
    status = request.args.get("status")
    if status not in SESSION_STATUSES:
        status = None
    names = _names()
    rows = [Session.from_row(row).to_dict() for row in db.get_sessions(status=status)
            if user.can_view_session(row)]
    rows.sort(key=lambda row: (row["date"], row["start_time"]), reverse=True)
    # Paid/Unpaid labels for completed sessions, and the price a tutee would pay.
    paid = {row["id"]: db.is_session_paid(row["id"]) for row in rows if row["status"] == "completed"}
    prices = {row["tutor_id"]: db.get_tutor_price(row["tutor_id"]) for row in rows}
    return render_template("sessions.html", sessions=rows, status=status, names=names,
                           paid=paid, prices=prices,
                           google_connected=google_sync.is_configured() and google_sync.is_connected(user.id))


def _request_subjects():
    """{request id: subject}, so a calendar event can say what the session is about."""
    return {row["id"]: row["subject"] for row in db.get_requests()}


@pages.route("/sessions/new", methods=["GET", "POST"])
@page_role_required("tutor")
def session_new():
    error = None
    form = {"request_id": request.args.get("request_id", "")}
    if request.method == "POST":
        form = _form()
        try:
            booking.book_session(_filled(form), current_user().id)
        except AppError as problem:  # 400 bad input or holiday, 409 clash, 404 no request
            error = problem.message
            status_code = problem.status_code
        else:
            flash("Session booked.", "success")
            return redirect(url_for("pages.sessions_page"))
    open_requests = db.get_requests("pending")
    open_requests.sort(key=lambda row: (row["date"], row["start_time"]))
    return render_template("session_form.html", form=form, error=error, names=_names(),
                           open_requests=open_requests, tutees=db.get_users("tutee"),
                           picker=_session_picker_data(current_user(), _names()),
                           holiday_error=holidays.last_error()), \
        (status_code if error else 200)


@pages.route("/sessions/<int:session_id>/edit", methods=["GET", "POST"])
@page_role_required("tutor")
def session_edit(session_id):
    try:
        row = _own_session(session_id)
    except PermissionDeniedError as problem:
        return _not_allowed(problem.message)
    error = None
    form = dict(row)
    if request.method == "POST":
        form = {**form, **_form()}
        try:
            booking.change_session(row, form)
        except AppError as problem:
            error = problem.message
            status_code = problem.status_code
        else:
            flash("Session saved.", "success")
            return redirect(url_for("pages.sessions_page"))
    return render_template("session_form.html", form=form, error=error, names=_names(),
                           session_id=session_id, holiday_error=holidays.last_error(),
                           picker=_session_picker_data(current_user(), _names(), editing_id=session_id)), \
        (status_code if error else 200)


@pages.post("/sessions/<int:session_id>/<any(complete, cancel):action>")
@page_role_required("tutor")
def session_status(session_id, action):
    try:
        row = _own_session(session_id)
    except PermissionDeniedError as problem:
        return _not_allowed(problem.message)
    new_status = "completed" if action == "complete" else "cancelled"
    try:
        booking.change_session(row, {"status": new_status})
    except AppError as problem:
        flash(problem.message, "error")
    else:
        flash(f"Session marked as {new_status}.", "success")
    return redirect(url_for("pages.sessions_page"))


@pages.post("/sessions/<int:session_id>/delete")
@page_role_required("tutor")
def session_delete(session_id):
    try:
        row = _own_session(session_id)
    except PermissionDeniedError as problem:
        return _not_allowed(problem.message)
    booking.remove_session(row)
    flash("Session deleted.", "success")
    return redirect(url_for("pages.sessions_page"))


# ---------------------------------------------------------------- payments (tutee)
# The rules live in services/payment_rules.py and PayMongo in services/payments.py.

def _pay_urls(session_id):
    # The live site sits behind Render's HTTPS proxy, so Flask may see plain http.
    scheme = "https" if current_app.config["SESSION_COOKIE_SECURE"] else None
    return tuple(url_for(name, session_id=session_id, _external=True, _scheme=scheme)
                 for name in ("pages.pay_success", "pages.pay_cancel"))


@pages.post("/sessions/<int:session_id>/pay")
@page_role_required("tutee")
def pay_session(session_id):
    success_url, cancel_url = _pay_urls(session_id)
    try:
        amount_due(session_id, current_user().id)  # Friendly message before calling PayMongo.
        checkout_url = payments.start_checkout(session_id, current_user().id, success_url, cancel_url)
    except AppError as problem:  # Not your session, not completed, no price, already paid.
        flash(problem.message, "error")
    except payments.PaymentError as problem:  # PayMongo down or not set up.
        flash(problem.message, "error")
    else:
        return redirect(checkout_url)
    return redirect(url_for("pages.sessions_page"))


def _own_paid_session(session_id):
    row = db.get_session(session_id)
    if row is None or row["tutee_id"] != current_user().id:
        abort(404)
    return row


@pages.route("/sessions/<int:session_id>/pay/success")
@page_role_required("tutee")
def pay_success(session_id):
    _own_paid_session(session_id)
    if db.is_session_paid(session_id):  # e.g. the page was refreshed.
        flash("This session is paid. Thank you!", "success")
        return redirect(url_for("pages.sessions_page"))
    # Never trust this link alone: ask PayMongo about each open checkout.
    try:
        for payment in db.get_payments(session_id=session_id, status="pending"):
            payments.confirm_payment(payment["id"])
    except payments.PaymentError as problem:
        flash(f"We could not confirm your payment yet. {problem.message}", "warning")
        return redirect(url_for("pages.sessions_page"))
    if db.is_session_paid(session_id):
        flash("Payment received. Thank you!", "success")
    elif db.get_payments(session_id=session_id, status="pending"):
        flash("Your payment is still being processed. Check back in a few minutes.", "warning")
    else:
        flash("The payment did not go through. You were not charged; you can try again.", "error")
    return redirect(url_for("pages.sessions_page"))


@pages.route("/sessions/<int:session_id>/pay/cancel")
@page_role_required("tutee")
def pay_cancel(session_id):
    _own_paid_session(session_id)
    flash("Payment cancelled. You were not charged.", "warning")
    return redirect(url_for("pages.sessions_page"))


# ---------------------------------------------------------------- Google Calendar sync

def _google_redirect_uri():
    return current_app.config.get("GOOGLE_REDIRECT_URI") or url_for("pages.calendar_callback", _external=True)


@pages.route("/calendar")
@page_role_required()
def calendar_page():
    user = current_user()
    token = db.get_google_token(user.id)
    return render_template("calendar.html", configured=google_sync.is_configured(),
                           connected=token is not None, connected_at=token["connected_at"] if token else None)


@pages.route("/calendar/busy.json")
@page_role_required()
def calendar_busy():
    """The signed-in user's Google Calendar events for one week of the picker."""
    try:
        start = datetime.strptime(request.args.get("start", ""), "%Y-%m-%d")
    except ValueError:
        return jsonify(error="start must be a date in YYYY-MM-DD format."), 400
    days = min(max(request.args.get("days", 7, type=int), 1), 31)
    end = start + timedelta(days=days)
    try:
        items = google_sync.busy_times(current_user().id, start.strftime("%Y-%m-%d"),
                                       end.strftime("%Y-%m-%d"))
    except google_sync.GoogleError as error:
        return jsonify(connected=True, events=[], error=error.message)
    return jsonify(connected=items is not None, events=items or [])


@pages.route("/calendar/holidays/<int:year>.json")
@page_role_required()
def calendar_holidays(year):
    """Public holidays for the picker. available=false when Nager.Date is down."""
    if not 2000 <= year <= 2100:
        return jsonify(error="year out of range."), 400
    dates = holidays.holidays_for_year(year)
    return jsonify(year=year, available=dates is not None, dates=sorted(dates or []))


@pages.post("/calendar/connect")
@page_role_required()
def calendar_connect():
    if not google_sync.is_configured():
        flash("Google Calendar sync is not set up on this server yet.", "error")
        return redirect(url_for("pages.calendar_page"))
    # A random value Google sends back, so a forged link cannot connect someone else's calendar.
    state = secrets.token_urlsafe(24)
    flask_session["google_state"] = state
    return redirect(google_sync.authorization_url(state, _google_redirect_uri()))


@pages.route("/calendar/callback")
@page_role_required()
def calendar_callback():
    expected = flask_session.pop("google_state", None)
    if not expected or not secrets.compare_digest(expected, request.args.get("state", "")):
        flash("That Google sign-in link was not started here, or has expired. Please try again.", "error")
        return redirect(url_for("pages.calendar_page"))
    if request.args.get("error") or not request.args.get("code"):
        flash("Google Calendar was not connected.", "warning")  # e.g. the user pressed Cancel at Google
        return redirect(url_for("pages.calendar_page"))
    user = current_user()
    try:
        google_sync.connect(user.id, request.args["code"], _google_redirect_uri())
    except google_sync.GoogleError as problem:
        flash(problem.message, "error")
        return redirect(url_for("pages.calendar_page"))
    synced, problems = google_sync.sync_all_for_user(user.id)
    flash(f"Google Calendar connected. {synced} scheduled session{'s' if synced != 1 else ''} added.", "success")
    if problems:
        flash(f"Some sessions could not be added: {problems[0]}", "warning")
    return redirect(url_for("pages.calendar_page"))


@pages.post("/calendar/sync")
@page_role_required()
def calendar_sync():
    synced, problems = google_sync.sync_all_for_user(current_user().id)
    if problems:
        flash(f"Some sessions could not be synced: {problems[0]}", "warning")
    else:
        flash(f"{synced} scheduled session{'s' if synced != 1 else ''} synced to Google Calendar.", "success")
    return redirect(url_for("pages.calendar_page"))


@pages.post("/calendar/disconnect")
@page_role_required()
def calendar_disconnect():
    google_sync.disconnect(current_user().id)
    flash("Google Calendar disconnected. Events already in your calendar stay there.", "success")
    return redirect(url_for("pages.calendar_page"))


# ---------------------------------------------------------------- hours report

def _hours_report():
    """Coordinators see every tutor; a tutor sees only their own row."""
    user = current_user()
    tutors = db.get_users("tutor")
    if user.role == "tutor":
        tutors = [row for row in tutors if row["id"] == user.id]
    return reports.hours_by_tutor(tutors, db.get_sessions(status="completed"))


@pages.route("/reports")
@page_role_required("coordinator", "tutor")
def reports_page():
    report = _hours_report()
    top_performers = []
    if current_user().role == "coordinator":
        top_performers = performance.performance_by_tutor(db.get_users("tutor"), db.get_sessions())
    return render_template("reports.html", report=report, required=REQUIRED_HOURS,
                           certificates=reports.certificate_list(report),
                           total=sum(row["hours"] for row in report), top_performers=top_performers)


@pages.route("/reports/chart.png")
@page_role_required("coordinator", "tutor")
def reports_chart():
    theme = "dark" if request.args.get("theme") == "dark" else "light"
    return Response(reports.chart_png(_hours_report(), theme=theme), mimetype="image/png",
                    headers={"Cache-Control": "no-store"})


@pages.route("/reports/hours.csv")
@page_role_required("coordinator", "tutor")
def reports_csv():
    return Response(reports.report_csv(_hours_report()), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=service-hours.csv"})


# ---------------------------------------------------------------- architecture

@pages.route("/architecture")
def architecture():
    # The same self-contained file is served here and kept in docs/, so there
    # is only one copy to maintain.
    return send_from_directory(os.path.join(current_app.root_path, "docs"), "architecture.html")


# ---------------------------------------------------------------- pipeline (Member 1)

def _pipeline_diagram():
    """The Mermaid diagram from docs/pipeline.md, so there is only one copy."""
    with open(PIPELINE_DOC, encoding="utf-8") as doc:
        text = doc.read()
    return text.split("```mermaid", 1)[1].split("```", 1)[0].strip()


def _rejected_path():
    return current_app.config.get("REJECTED_PATH", REJECTED_PATH)


def _rejections(run_id):
    """Rejected rows of the given run from rejected.csv (only the latest run is kept)."""
    path = _rejected_path()
    if run_id is None or not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as report:
        return [row for row in csv.DictReader(report) if row["run_id"] == run_id]


def _read_upload(upload):
    """Return the text of an uploaded CSV, or raise ValueError with a message for the page."""
    data = upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("The file is larger than 1 MB.")
    try:
        return data.decode("utf-8-sig")  # utf-8-sig also accepts files saved by Excel.
    except UnicodeDecodeError:
        raise ValueError("The file must be a CSV saved as UTF-8 text.")


@pages.route("/pipeline", methods=["GET", "POST"])
@page_role_required("coordinator")
def pipeline_page():
    error = None
    if request.method == "POST":
        upload = request.files.get("csv_file")
        try:
            csv_text = _read_upload(upload) if upload and upload.filename else None
        except ValueError as problem:
            error = str(problem)
        else:
            run_pipeline(csv_text=csv_text, rejected_path=_rejected_path())
            return redirect(url_for("pages.pipeline_page"))  # A refresh will not run it again.

    stages = db.get_last_run()
    run_id = stages[0]["run_id"] if stages else None
    failed = next((stage["stage"] for stage in stages if stage["status"] == "failed"), None)
    return render_template("pipeline.html", diagram=_pipeline_diagram(), stages=stages,
                           run_id=run_id, failed=failed, rejections=_rejections(run_id),
                           error=error)
