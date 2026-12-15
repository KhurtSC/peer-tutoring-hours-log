# AI SLOP: kept as generated, never reviewed or deployed. See ai-slop/README.md.
# Prompt: "Write a Python function that matches tutoring requests to available
# tutors by subject and schedule."
from datetime import datetime


def find_matches(request, availability, sessions):
    """
    Find tutors who can take a tutoring request.

    request: dict with subject, date (YYYY-MM-DD), start_time and end_time (HH:MM)
    availability: list of dicts with tutor_id, subject, day, start_time, end_time
    sessions: list of existing sessions with tutor_id, date, start_time, end_time
    """
    matches = []
    req_date = datetime.strptime(request["date"], "%Y-%m-%d")
    req_day = req_date.strftime("%A").lower()
    req_start = datetime.strptime(request["start_time"], "%H:%M")
    req_end = datetime.strptime(request["end_time"], "%H:%M")

    for slot in availability:
        # Check subject
        if slot["subject"].lower() != request["subject"].lower():
            continue
        # Check day
        if slot["day"].lower() != req_day:
            continue
        slot_start = datetime.strptime(slot["start_time"], "%H:%M")
        slot_end = datetime.strptime(slot["end_time"], "%H:%M")
        # Check the slot covers the requested time
        if slot_start <= req_start and slot_end >= req_end:
            # Check the tutor is not already booked
            conflict = False
            for s in sessions:
                if s["tutor_id"] == slot["tutor_id"] and s["date"] == request["date"]:
                    s_start = datetime.strptime(s["start_time"], "%H:%M")
                    s_end = datetime.strptime(s["end_time"], "%H:%M")
                    if req_start < s_end and req_end > s_start:
                        conflict = True
                        break
            if not conflict:
                matches.append({
                    "tutor_id": slot["tutor_id"],
                    "date": request["date"],
                    "start_time": request["start_time"],
                    "end_time": request["end_time"],
                })
    return matches


# Example usage
if __name__ == "__main__":
    request = {"subject": "Math", "date": "2027-02-02", "start_time": "14:00", "end_time": "15:00"}
    availability = [
        {"tutor_id": 1, "subject": "Math", "day": "Tuesday", "start_time": "13:00", "end_time": "17:00"},
        {"tutor_id": 2, "subject": "Physics", "day": "Tuesday", "start_time": "13:00", "end_time": "17:00"},
    ]
    sessions = []
    print(find_matches(request, availability, sessions))
