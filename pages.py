"""Browser page routes (HTML).

Member 3 owns this file and adds the forms, dashboards and reports here.
Member 2 added the placeholder home page and /architecture; Member 1 added /pipeline.
"""

import csv
import os

from flask import (Blueprint, current_app, redirect, render_template, request,
                   send_from_directory, url_for)

from auth import role_required
from pipeline.run import REJECTED_PATH, run_pipeline
from services import db

pages = Blueprint("pages", __name__)

PIPELINE_DOC = os.path.join(db.BASE_DIR, "docs", "pipeline.md")
MAX_UPLOAD_BYTES = 1_000_000  # 1 MB is far more than a requests CSV needs.


@pages.route("/")
def index():
    # Placeholder until Member 3 builds the real home page.
    return render_template("index.html")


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
@role_required("coordinator")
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
