"""Runs the processing pipeline: python -m pipeline.run

The stages (pipeline/stages.py) run in order. Each one gets the records the
previous stage returned, and each one is logged to the pipeline_runs table:
records in, records out, rejected rows, run time and status. If a stage
fails, it is logged as 'failed' and the stages after it do not run.
"""

import os
import time
from datetime import datetime

from dotenv import load_dotenv

from pipeline.stages import Acquire, Clean, Process, Serve, Store, Validate
from services import db

CSV_PATH = os.path.join(db.BASE_DIR, "data", "raw", "requests.csv")
REJECTED_PATH = os.path.join(db.BASE_DIR, "data", "processed", "rejected.csv")


def run_pipeline(csv_path=CSV_PATH, csv_text=None, rejected_path=REJECTED_PATH):
    """Run every stage and return the run_id.

    csv_text: the text of a CSV uploaded through the Pipeline page; when given,
    it is used instead of the file at csv_path. Rejected rows and their
    reasons go to rejected_path.
    """
    run_id = "run-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    rejected = []
    stages = (Acquire(rejected, csv_path, csv_text), Validate(rejected), Clean(rejected),
              Process(rejected), Store(rejected), Serve(rejected, run_id, rejected_path))

    records = []
    for stage in stages:
        records_in = len(records)
        rejected_before = len(rejected)
        output = []
        status = "done"
        started = time.perf_counter()
        # Course topic: try/except/finally
        try:
            output = stage.run(records)
        except Exception as error:  # Any failure is logged on the Pipeline page.
            status = "failed"
            print(f"Stage {stage.name} failed: {error}")
        finally:
            db.add_pipeline_run({
                "run_id": run_id,
                "stage": stage.name,
                "status": status,
                # Acquire has no input records, so it counts the rows it read.
                "records_in": len(output) if stage is stages[0] else records_in,
                "records_out": len(output),
                "errors": len(rejected) - rejected_before,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "ran_at": datetime.now().isoformat(timespec="seconds"),
            })
        if status == "failed":
            break
        records = output
    return run_id


if __name__ == "__main__":
    load_dotenv()
    db.init_db()
    finished_run = run_pipeline()
    print(f"Pipeline run {finished_run} saved.")
    for stage_row in db.get_last_run():
        print(f"  {stage_row['stage']:<9} {stage_row['status']:<6} "
              f"in={stage_row['records_in']} out={stage_row['records_out']} errors={stage_row['errors']}")
    print(f"Rejected rows and reasons: {REJECTED_PATH}")
