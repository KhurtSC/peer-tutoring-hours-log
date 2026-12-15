"""Browser page routes (HTML).

Member 3 owns this file and adds the forms, dashboards and reports here.
Member 2 only added the placeholder home page and /architecture.
"""

import os

from flask import Blueprint, current_app, render_template, send_from_directory

pages = Blueprint("pages", __name__)


@pages.route("/")
def index():
    # Placeholder until Member 3 builds the real home page.
    return render_template("index.html")


@pages.route("/architecture")
def architecture():
    # The same self-contained file is served here and kept in docs/, so there
    # is only one copy to maintain.
    return send_from_directory(os.path.join(current_app.root_path, "docs"), "architecture.html")
