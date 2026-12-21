"""Flask application entry point.

Local run:   flask run   (or python app.py)
Production:  gunicorn app:app

create_app() builds the app; the module-level `app` is what gunicorn loads.
Tests call create_app() with their own config (a separate database file).
"""

import os
import secrets

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from api import api
from auth import SESSION_LIFETIME
from models.errors import AppError
from pages import pages
from services import db

MAX_REQUEST_BYTES = 2 * 1024 * 1024  # 2 MB: more than any form, JSON body or 1 MB CSV upload needs.


def create_app(config=None):
    load_dotenv()  # Reads .env into environment variables (does not override real ones).
    app = Flask(__name__)

    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key:
        # No key set: use a random one so the app still runs from a fresh clone.
        # Logins are then lost on every restart, so always set SECRET_KEY when deployed.
        secret_key = secrets.token_hex(32)
        app.logger.warning("SECRET_KEY is not set; using a temporary random key.")

    app.config.update(
        SECRET_KEY=secret_key,
        DATABASE_PATH=os.environ.get("DATABASE_PATH") or db.DEFAULT_DATABASE_PATH,
        AUTO_SEED=os.environ.get("AUTO_SEED", "1") != "0",
        SESSION_COOKIE_HTTPONLY=True,   # JavaScript cannot read the login cookie.
        SESSION_COOKIE_SAMESITE="Lax",  # Other sites cannot send it with their forms.
        # Send the cookie over HTTPS only. On for the live site; off locally,
        # because http://127.0.0.1 has no HTTPS.
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=SESSION_LIFETIME,  # A login lasts at most 8 hours.
        # Largest request body Flask will read (JSON or upload). Bigger requests
        # get 413 before any of our code runs, so nobody can fill the memory.
        MAX_CONTENT_LENGTH=MAX_REQUEST_BYTES,
        # Google Calendar sync (services/google_sync.py). Off while either is blank.
        GOOGLE_CLIENT_ID=os.environ.get("GOOGLE_CLIENT_ID", ""),
        GOOGLE_CLIENT_SECRET=os.environ.get("GOOGLE_CLIENT_SECRET", ""),
        # The exact callback URL registered in Google Cloud. Blank means this
        # app's /calendar/callback address as Flask sees it.
        GOOGLE_REDIRECT_URI=os.environ.get("GOOGLE_REDIRECT_URI", ""),
        # Xendit hosted checkout stays off until a development secret key is set.
        XENDIT_SECRET_KEY=os.environ.get("XENDIT_SECRET_KEY", ""),
    )
    if config:
        app.config.update(config)
    app.json.sort_keys = False  # Keep JSON fields in the order we wrote them.

    app.register_blueprint(api)
    app.register_blueprint(pages)
    register_error_handlers(app)

    with app.app_context():
        db.init_db()
        # Render's free disk is wiped on restart, so an empty database is
        # refilled with the sample data and the test logins keep working.
        if app.config["AUTO_SEED"] and db.count_rows("users") == 0:
            from scripts.seed import seed  # Imported here: only needed on first start.
            seed()
    return app


def register_error_handlers(app):
    """Every API error becomes JSON in one format: {"error": "message"}."""

    @app.errorhandler(AppError)
    def handle_app_error(error):
        # Our own exceptions already carry the right status code.
        return jsonify({"error": error.message}), error.status_code

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        # 401 from abort(), unknown URL (404), wrong method (405), ...
        if not request.path.startswith("/api"):
            return error  # Normal HTML error page for browser pages.
        return jsonify({"error": error.description or error.name}), error.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        # A bug: log the details for us, but never show a stack trace to users.
        app.logger.exception("Unexpected error")
        if not request.path.startswith("/api"):
            return "Internal Server Error", 500
        return jsonify({"error": "Something went wrong on the server."}), 500


app = create_app()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
