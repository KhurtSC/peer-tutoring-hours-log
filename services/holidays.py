"""Philippine public-holiday check, using the free Nager.Date API (version 4).

Contract (unchanged from the stub): is_holiday(date) -> bool, date is
'YYYY-MM-DD'. Callers import `from services import holidays` and call
`holidays.is_holiday(date)`, so tests can patch services.holidays.is_holiday.

Why version 4: the team was told v3 ends on January 31, 2027, and the sample
data has dates after that. v4 is the only version in the current docs
(nagerholidays.com/api, checked December 2026) and answers for 2027:
    GET https://nagerholidays.com/api/v4/Holidays/{CountryCode}/{Year}
No API key is needed. The reply is a JSON list such as
    [{"date": "2027-01-01", "name": "New Year's Day", "holidayTypes": ["Public"], ...}]
Only "Public" holidays count (not Observance, School, ...).

How it stays fast and safe:
- Cache: one fetch per year, kept in memory ({year: set of dates}). The
  pipeline asks once per CSV row, so without it 22 rows would be 22 calls.
  Render wipes memory on restart, which only costs one fetch per year again.
- Timeout of TIMEOUT_SECONDS and raise_for_status() on every call.
- Never crashes the caller: on a timeout, connection error, error response,
  429 rate limit or bad JSON it logs a friendly message, remembers it for
  last_error() (pages show it), and answers False so booking still works.
  A failed year is retried after RETRY_SECONDS, not on every call.
"""

import logging
import os
import time

import requests

API_URL = os.environ.get("HOLIDAY_API_URL", "https://nagerholidays.com/api/v4/Holidays/{country}/{year}")
COUNTRY = "PH"
TIMEOUT_SECONDS = 5
RETRY_SECONDS = 300  # After a failure, wait 5 minutes before asking the service again.
UNAVAILABLE_MESSAGE = "Holiday check unavailable; please make sure the date is not a holiday."

logger = logging.getLogger(__name__)

# Course topic: dictionaries and sets. {2027: {"2027-01-01", ...}}
_cache = {}
_failed_at = {}     # {year: time.monotonic() of the last failure}
_last_error = None  # Friendly message of the last failure, or None after a success.


def _fetch_year(year):
    """Ask Nager.Date for one year. Returns a set of 'YYYY-MM-DD' strings or raises."""
    url = API_URL.format(country=COUNTRY, year=year)
    response = requests.get(url, timeout=TIMEOUT_SECONDS)
    if response.status_code == 429:
        raise requests.HTTPError("429 Too Many Requests: the holiday service is rate limiting us.",
                                 response=response)
    response.raise_for_status()
    return {item["date"] for item in response.json()
            if "Public" in (item.get("holidayTypes") or ["Public"])}


def holidays_for_year(year):
    """The cached set of holiday dates for a year, fetching it on first use.
    Returns None if the service could not be reached."""
    global _last_error
    if year in _cache:
        return _cache[year]
    failed = _failed_at.get(year)
    if failed is not None and time.monotonic() - failed < RETRY_SECONDS:
        return None  # Failed a moment ago: do not slow every request down by retrying.

    # Course topic: exceptions (several except blocks, most specific first)
    try:
        dates = _fetch_year(year)
    except requests.Timeout:
        reason = f"no reply within {TIMEOUT_SECONDS} seconds"
    except requests.ConnectionError:
        reason = "could not connect"
    except requests.HTTPError as error:
        reason = str(error)
    except (ValueError, KeyError, TypeError):
        reason = "the reply was not the expected JSON"
    else:
        _cache[year] = dates
        _failed_at.pop(year, None)
        _last_error = None
        return dates

    _failed_at[year] = time.monotonic()
    _last_error = UNAVAILABLE_MESSAGE
    logger.warning("Holiday check unavailable for %s (%s); treating dates as normal days.", year, reason)
    return None


def is_holiday(date):
    """True if date ('YYYY-MM-DD') is a Philippine public holiday.
    False for a normal day, and also when the service is down (see last_error())."""
    try:
        year = int(date[:4])
    except (TypeError, ValueError):
        return False  # Not a date; validation reports that elsewhere.
    dates = holidays_for_year(year)
    return dates is not None and date in dates


def last_error():
    """The friendly message of the last failed check, or None if the last one worked."""
    return _last_error


def clear_cache():
    """Forget everything (used by tests)."""
    global _last_error
    _cache.clear()
    _failed_at.clear()
    _last_error = None
