"""Matching tutee requests to tutors by subject and schedule.

A tutor matches a request when:
  1. they teach the subject on that weekday, in free time that covers the
     whole requested time (FreeTimeRule), and
  2. neither the tutor nor the tutee already has a session at that time
     (NoClashRule).

Each rule is a MatchRule subclass that narrows a set of tutor ids, so
find_matches() just passes the set through every rule.
"""

from datetime import datetime

from models.constants import DATE_FORMAT, DAYS


def overlaps(a, b):
    """True when two bookings on the same date clash.

    Each booking is a dict with date, start_time and end_time.
    Back-to-back is allowed: 13:00-14:00 and 14:00-15:00 do NOT overlap,
    because the first ends exactly when the second starts.
    """
    if a["date"] != b["date"]:
        return False
    # Two time ranges clash when each one starts before the other one ends.
    return a["start_time"] < b["end_time"] and b["start_time"] < a["end_time"]


def merge_slots(slots):
    """Join touching or overlapping (start, end) time ranges, sorted by start.

    [("13:00", "15:00"), ("15:00", "17:00")] becomes [("13:00", "17:00")], so a
    14:00-16:00 request fits even though no single slot covers it.

    Course topic: recursion. Base case: fewer than two slots, nothing to join.
    Otherwise the first two slots either join into one (and the shorter list is
    merged again) or the first stays as it is and the rest is merged.
    """
    if len(slots) < 2:
        return list(slots)
    first, second = slots[0], slots[1]
    if second[0] <= first[1]:
        joined = (first[0], max(first[1], second[1]))
        return merge_slots([joined] + slots[2:])
    return [first] + merge_slots(slots[1:])


# Course topic: classes, inheritance, polymorphism
class MatchRule:
    """One condition a tutor must meet to take a request."""

    def __init__(self, request):
        self._request = request  # protected: used by the subclasses

    def allowed_tutors(self, tutor_ids):
        """Return the tutors in the set tutor_ids that pass this rule.
        Every subclass overrides this."""
        raise NotImplementedError


class FreeTimeRule(MatchRule):
    """The tutor teaches the subject on that weekday, in free time that
    covers the whole request."""

    def __init__(self, request, availability):
        super().__init__(request)
        weekday = DAYS[datetime.strptime(request["date"], DATE_FORMAT).weekday()]  # 0 = Monday
        self._slots = {}  # tutor_id -> [(start_time, end_time), ...]
        for slot in availability:
            if slot["subject"] == request["subject"] and slot["day"] == weekday:
                self._slots.setdefault(slot["tutor_id"], []).append(
                    (slot["start_time"], slot["end_time"]))

    def _covers(self, tutor_id):
        start, end = self._request["start_time"], self._request["end_time"]
        for block_start, block_end in merge_slots(sorted(self._slots[tutor_id])):
            if block_start <= start and end <= block_end:
                return True
        return False

    def allowed_tutors(self, tutor_ids):
        return {tutor_id for tutor_id in tutor_ids
                if tutor_id in self._slots and self._covers(tutor_id)}


class NoClashRule(MatchRule):
    """Neither the tutor nor the tutee has another session at that time."""

    def __init__(self, request, sessions):
        super().__init__(request)
        self._clashes = [s for s in sessions
                         if s["status"] != "cancelled" and overlaps(s, request)]

    def allowed_tutors(self, tutor_ids):
        tutee_id = self._request["tutee_id"]
        if any(s["tutee_id"] == tutee_id for s in self._clashes):
            return set()  # The tutee is busy, so no tutor can take this request.
        busy_tutors = {s["tutor_id"] for s in self._clashes}
        return tutor_ids - busy_tutors  # Course topic: sets (difference)


def find_matches(request, availability, sessions):
    """Return possible bookings for a request: a list of dicts with
    tutor_id, date, start_time and end_time, ordered by tutor_id.
    An empty list means no match.

    request      - a requests-table row
    availability - availability rows
    sessions     - existing sessions (cancelled ones are ignored)
    """
    tutor_ids = {slot["tutor_id"] for slot in availability}
    rules = (FreeTimeRule(request, availability), NoClashRule(request, sessions))
    for rule in rules:
        tutor_ids = rule.allowed_tutors(tutor_ids)  # Same call, each rule answers its own way.
    return [{"tutor_id": tutor_id, "date": request["date"],
             "start_time": request["start_time"], "end_time": request["end_time"]}
            for tutor_id in sorted(tutor_ids)]
