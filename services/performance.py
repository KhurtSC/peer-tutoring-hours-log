"""Calculate and rank tutors using completed-session performance data."""

from models.session import Session


def performance_by_tutor(tutors, sessions):
    """Return tutor performance rows, highest score first.

    Score weights are 50% completed hours, 30% completion rate, and 20% the
    number of distinct tutees helped. Hours and distinct tutees are normalized
    against the highest value in the full tutor set passed to this function.
    Scheduled sessions do not count toward the rate or other metrics.
    """
    stats = {
        tutor["id"]: {"completed_hours": 0.0, "completed_sessions": 0,
                      "cancelled_sessions": 0, "tutees": set()}
        for tutor in tutors
    }
    for row in sessions:
        tutor_stats = stats.get(row["tutor_id"])
        if tutor_stats is None:
            continue
        if row["status"] == "completed":
            tutor_stats["completed_hours"] += Session.from_row(row).duration_hours()
            tutor_stats["completed_sessions"] += 1
            tutor_stats["tutees"].add(row["tutee_id"])
        elif row["status"] == "cancelled":
            tutor_stats["cancelled_sessions"] += 1

    max_hours = max((item["completed_hours"] for item in stats.values()), default=0)
    max_tutees = max((len(item["tutees"]) for item in stats.values()), default=0)
    result = []
    for tutor in tutors:
        tutor_id = tutor["id"]
        item = stats[tutor_id]
        decided_sessions = item["completed_sessions"] + item["cancelled_sessions"]
        is_new = decided_sessions == 0
        completion_rate = (item["completed_sessions"] / decided_sessions) if decided_sessions else 0.0
        if is_new:
            score = 50.0
        else:
            hour_ratio = item["completed_hours"] / max_hours if max_hours else 0.0
            tutee_ratio = len(item["tutees"]) / max_tutees if max_tutees else 0.0
            score = round(50 * hour_ratio + 30 * completion_rate + 20 * tutee_ratio, 2)
        result.append({
            "tutor_id": tutor_id,
            "completed_hours": round(item["completed_hours"], 2),
            "completed_sessions": item["completed_sessions"],
            "cancelled_sessions": item["cancelled_sessions"],
            "completion_rate": completion_rate,
            "different_tutees": len(item["tutees"]),
            "score": score,
            "label": "New" if is_new else "",
        })
    return sorted(result, key=lambda item: (-item["score"], item["tutor_id"]))


def rank_matches(matches, performance_rows):
    """Add display rank and score to qualified matches, preserving their data."""
    by_tutor = {row["tutor_id"]: row for row in performance_rows}
    fallback = {"score": 50.0, "label": "New"}
    ranked = sorted(
        matches,
        key=lambda match: (-by_tutor.get(match["tutor_id"], fallback)["score"], match["tutor_id"]),
    )
    return [
        {**match,
         "rank": rank,
         "score": by_tutor.get(match["tutor_id"], fallback)["score"],
         "label": by_tutor.get(match["tutor_id"], fallback)["label"]}
        for rank, match in enumerate(ranked, start=1)
    ]
