# TEMPORARY STUB — Member 1 replaces this. Keep the signature.
"""Runs the processing pipeline: python -m pipeline.run

This stub does NOT process anything yet. It counts the rows in
data/raw/requests.csv and writes one log row per stage, so the API's
/api/pipeline/last-run and the Pipeline page have something to show.
Member 1's real version runs Acquire, Validate, Clean, Process, Store and
Serve as separate functions or classes and logs real counts and errors.
"""

import csv
import os
import time
from datetime import datetime

from dotenv import load_dotenv

from services import db

STAGES = ("acquire", "validate", "clean", "process", "store", "serve")
CSV_PATH = os.path.join(db.BASE_DIR, "data", "raw", "requests.csv")


def _count_csv_rows(path):
    if not os.path.exists(path):
        return 0
    with open(path, newline="", encoding="utf-8") as csv_file:
        return sum(1 for _ in csv.DictReader(csv_file))


def run_pipeline():
    """Write one fake run (one row per stage) and return its run_id."""
    run_id = "stub-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    rows = _count_csv_rows(CSV_PATH)
    for stage in STAGES:
        started = time.perf_counter()
        # The real stage work goes here (Member 1).
        db.add_pipeline_run({
            "run_id": run_id,
            "stage": stage,
            "status": "done",
            "records_in": rows,
            "records_out": rows,
            "errors": 0,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "ran_at": datetime.now().isoformat(timespec="seconds"),
        })
    return run_id


if __name__ == "__main__":
    load_dotenv()
    db.init_db()
    finished_run = run_pipeline()
    print(f"Pipeline run {finished_run} saved.")
    for stage_row in db.get_last_run():
        print(f"  {stage_row['stage']:<9} {stage_row['status']:<6} "
              f"in={stage_row['records_in']} out={stage_row['records_out']} errors={stage_row['errors']}")
