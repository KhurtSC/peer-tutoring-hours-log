# AI slop vs. engineered: matching (Member 1)

This folder keeps the first, unreviewed AI version of the matching feature.
It is **never deployed** and nothing in the app imports it.

- **Prompt (one, short):** "Write a Python function that matches tutoring
  requests to available tutors by subject and schedule."
- **Tool:** Claude (Anthropic), 2026-12-15. The first answer was saved as
  generated, in `matching_slop.py`. Note: it was generated in a chat that had
  seen this project, which an unreviewed tool would not have.
- **Engineered version:** `services/matching.py`, used by the API and the
  pipeline.

## Tests on both versions

`python ai-slop/run_tests.py` runs the 17 matching tests (the API contract,
the matching rules and the matches endpoint) with the slop `find_matches`
swapped in. Results are saved in `test-results.txt`.

| Version | Passed | Failed |
| --- | --- | --- |
| AI slop (`ai-slop/matching_slop.py`) | 10 | 7 |
| Engineered (`services/matching.py`) | 17 | 0 |

Why the slop fails: it compares weekdays as `"tuesday"`, but the database
stores `"tue"`, so **no real slot ever matches**. Several of its 10 passes are
tests that expect no match, which it passes only because it never matches
anything. It also lists a tutor twice when two slots fit, counts cancelled
sessions as busy, and cannot join touching slots (13:00-15:00 + 15:00-17:00).

## Comparison

| Row | AI slop | Engineered |
| --- | --- | --- |
| Code structure | One function with four levels of nested loops and ifs | `MatchRule` base class with `FreeTimeRule` and `NoClashRule`; `find_matches` passes a set of tutors through each rule |
| Readability | Comments repeat the code ("Check subject") | Each rule is a small class named after what it checks; docstrings explain the why |
| Validation | None: trusts every field, guesses the day format | Requests are validated before matching (`pipeline/validate.py`), so matching only gets clean rows |
| Error handling | A time like `9am` crashes with `ValueError` (a 500 error in the API) | Bad rows are rejected with a reason in the Validate stage and never reach matching |
| Security | No checks of its own; relies on the caller | Same pure function, but every caller validates first; the API checks who may see matches |
| Accessibility | Not applicable (no screen) | Not applicable; matches are shown by the pages through the API |
| Responsiveness | Not applicable (no screen) | Not applicable |
| Performance | Parses every time with `strptime` inside the inner loop | Compares `HH:MM` text directly; finds clashing sessions once per request and uses set operations |
| Tests | None; fails 7 of the 17 matching tests | Passes all 17, plus tests for `merge_slots` and the rule classes |
| Documentation | Docstring does not say which day format it expects | Docstrings, `docs/pipeline.md` and the README |

The main screen's before and after, and the Compare page, are Member 3's part.
