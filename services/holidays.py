# TEMPORARY STUB — Member 3 replaces with Nager.Date (timeout, caching, failure handling)
"""Philippine holiday check used when booking sessions.

Keep the signature is_holiday(date) -> bool, where date is 'YYYY-MM-DD'.
Callers import it as `from services import holidays` and call
`holidays.is_holiday(date)`, so tests can mock services.holidays.is_holiday.

Note for Member 3: the booking API expects is_holiday() never to crash the
request. If Nager.Date is down, return False (and log a friendly message)
so the app stays usable.
"""

# A small hard-coded sample of Philippine regular holidays.
_STUB_HOLIDAYS = {
    "2026-01-01", "2026-04-02", "2026-04-03", "2026-04-09", "2026-05-01",
    "2026-06-12", "2026-08-31", "2026-11-30", "2026-12-25", "2026-12-30",
    "2027-01-01", "2027-03-25", "2027-03-26", "2027-04-09", "2027-05-01",
    "2027-06-12", "2027-08-30", "2027-11-30", "2027-12-25", "2027-12-30",
}


def is_holiday(date):
    return date in _STUB_HOLIDAYS
