"""The Session class: one tutoring session and how long it lasted.

Member 3 uses duration_hours() to add up each tutor's service hours.
Only sessions with status 'completed' should count toward those hours.
"""

from models.errors import ValidationError


class Session:
    def __init__(self, session_id, request_id, tutor_id, tutee_id, date,
                 start_time, end_time, status="scheduled"):
        self.id = session_id
        self.request_id = request_id
        self.tutor_id = tutor_id
        self.tutee_id = tutee_id
        self.date = date
        self.start_time = start_time
        self.end_time = end_time
        self.status = status
        # Protected helpers: worked out once here so duration_hours() stays simple.
        self._start_minutes = self._to_minutes(start_time)
        self._end_minutes = self._to_minutes(end_time)
        if self._end_minutes <= self._start_minutes:
            raise ValidationError("end_time must be after start_time.")

    @staticmethod
    def _to_minutes(time_text):
        """'13:30' -> 810 (minutes after midnight)."""
        # Course topic: strings (split), data types (str -> int), arithmetic operators
        hours, minutes = time_text.split(":")
        return int(hours) * 60 + int(minutes)

    def duration_minutes(self):
        return self._end_minutes - self._start_minutes

    def duration_hours(self):
        """13:00 to 14:30 -> 1.5. Not rounded, so totals stay exact;
        round only when displaying."""
        return self.duration_minutes() / 60

    def to_dict(self):
        return {
            "id": self.id,
            "request_id": self.request_id,
            "tutor_id": self.tutor_id,
            "tutee_id": self.tutee_id,
            "date": self.date,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "status": self.status,
            "duration_hours": round(self.duration_hours(), 2),
        }

    @classmethod
    def from_row(cls, row):
        """Build a Session from a sessions-table row (a dict)."""
        return cls(row["id"], row["request_id"], row["tutor_id"], row["tutee_id"],
                   row["date"], row["start_time"], row["end_time"], row["status"])
