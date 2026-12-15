# Processing pipeline

Tutoring requests go through six stages, from a CSV file to saved, matched
requests. Run it with `python -m pipeline.run`, or from the Pipeline page
(`/pipeline`, coordinator only), which can also take an uploaded CSV.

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

## Stages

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

## Run log

Every stage writes one row to the `pipeline_runs` table: `run_id`, `stage`,
`status` (`done` or `failed`), `records_in`, `records_out`, `errors`
(rejected rows), `duration_ms` and `ran_at`. If a stage fails, the stages
after it do not run. The Pipeline page and `GET /api/pipeline/last-run` show
the latest run.

## Rejected rows

`data/processed/rejected.csv` lists the rejected rows of the latest run:
`run_id, stage, line, row, reason`. With the sample CSV, 22 rows are saved
and 5 are rejected:

| Line | Reason |
| --- | --- |
| 24 | subject is required. |
| 25 | date must be a real date in YYYY-MM-DD format. |
| 26 | end_time must be after start_time. |
| 27 | No tutee has the email ghost@example.com. |
| 28 | start_time must be a 24-hour time in HH:MM format. |

Running the pipeline again saves nothing new: Clean rejects every row as a
duplicate of a request already saved.
