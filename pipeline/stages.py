"""The six pipeline stages: Acquire, Validate, Clean, Process, Store, Serve.

Each stage is a Stage subclass that overrides run(records) and returns the
records for the next stage. A record is a dict:
    line     - the row's line in the CSV file (the header is line 1)
    row      - the row as it was read
    request  - the cleaned request (added by Validate)
A row that fails is added to the shared `rejected` list with its reason.
"""

import csv
import io

from models.errors import ValidationError
from pipeline.clean import remove_duplicates
from pipeline.validate import validate_csv_request
from services import db, holidays
from services.matching import find_matches

CSV_COLUMNS = ("tutee_email", "subject", "date", "start_time", "end_time")
REJECTED_COLUMNS = ("run_id", "stage", "line", "row", "reason")


# Course topic: inheritance and polymorphism (each stage overrides run())
class Stage:
    name = ""

    def __init__(self, rejected):
        self._rejected = rejected  # shared by all stages of one run

    def run(self, records):
        raise NotImplementedError

    def reject(self, record, reason):
        values = ["" if value is None else str(value) for value in record["row"].values()]
        self._rejected.append({"stage": self.name, "line": record["line"],
                               "row": ",".join(values), "reason": reason})


class Acquire(Stage):
    """Read the rows of the CSV file, or of a CSV uploaded through the Pipeline page form."""

    name = "acquire"

    def __init__(self, rejected, csv_path=None, csv_text=None):
        super().__init__(rejected)
        self._csv_path = csv_path
        self._csv_text = csv_text

    def run(self, records):
        if self._csv_text is not None:
            return self._read(io.StringIO(self._csv_text))
        # Course topic: file input
        with open(self._csv_path, newline="", encoding="utf-8-sig") as csv_file:
            return self._read(csv_file)

    def _read(self, csv_file):
        reader = csv.DictReader(csv_file)
        missing = set(CSV_COLUMNS) - set(reader.fieldnames or ())
        if missing:
            raise ValidationError(f"The CSV is missing the columns: {', '.join(sorted(missing))}.")
        # Line 1 is the header, so the first data row is line 2.
        return [{"line": line, "row": row} for line, row in enumerate(reader, start=2)]


class Validate(Stage):
    """Check every field, turn the tutee's email into their id, and refuse holidays."""

    name = "validate"

    def run(self, records):
        tutee_ids = {user["email"]: user["id"] for user in db.get_users("tutee")}
        valid = []
        for record in records:
            try:
                request = validate_csv_request(record["row"], tutee_ids)
                if holidays.is_holiday(request["date"]):
                    raise ValidationError(f"{request['date']} is a Philippine holiday. "
                                          "Please pick another date.")
            except ValidationError as error:
                self.reject(record, error.message)
                continue
            valid.append({**record, "request": request})
        return valid


class Clean(Stage):
    """Drop requests that repeat an earlier row or a request already saved."""

    name = "clean"

    def run(self, records):
        saved = [r for r in db.get_requests() if r["status"] != "cancelled"]
        kept, duplicates = remove_duplicates(records, saved)
        for record in duplicates:
            self.reject(record, "Duplicate: the same request is already saved or on an earlier line.")
        return kept


class Process(Stage):
    """Match each request to tutors. A request with matches stays 'pending'
    until a tutor books it; one with no possible tutor is 'unmatched'."""

    name = "process"

    def run(self, records):
        availability = db.get_availability()
        sessions = [s for s in db.get_sessions() if s["status"] != "cancelled"]
        for record in records:
            matches = find_matches(record["request"], availability, sessions)
            record["request"]["status"] = "pending" if matches else "unmatched"
        return records


class Store(Stage):
    """Save each request to the database."""

    name = "store"

    def run(self, records):
        for record in records:
            record["request_id"] = db.add_request(record["request"])
        return records


class Serve(Stage):
    """Write the rejection report. The saved requests and their matches are
    served by the REST API and the pages; the run log by the Pipeline page."""

    name = "serve"

    def __init__(self, rejected, run_id, rejected_path):
        super().__init__(rejected)
        self._run_id = run_id
        self._rejected_path = rejected_path

    def run(self, records):
        # Course topic: file output
        with open(self._rejected_path, "w", newline="", encoding="utf-8") as report:
            writer = csv.DictWriter(report, fieldnames=REJECTED_COLUMNS)
            writer.writeheader()
            for rejection in self._rejected:
                writer.writerow({"run_id": self._run_id, **rejection})
        return records
