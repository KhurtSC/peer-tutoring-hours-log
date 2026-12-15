"""Cleaning for validated requests: drop duplicates.

Validation already trims text and fixes formats ('math' -> 'Math',
'9:00' -> '09:00'), so two rows that were typed differently but mean the
same request end up equal here and are caught.
"""


def request_key(request):
    """Two requests are the same when the tutee, subject, date and times match."""
    return (request["tutee_id"], request["subject"], request["date"],
            request["start_time"], request["end_time"])


def remove_duplicates(records, existing_requests=()):
    """Split records into (kept, duplicates). Each record holds a cleaned
    request under the key "request".

    A record is a duplicate when the same request is already saved
    (existing_requests) or appeared in an earlier record. The keys go in a
    set, so each check is instant and the records are read in one pass.
    """
    seen = {request_key(request) for request in existing_requests}  # Course topic: sets
    kept = []
    duplicates = []
    for record in records:
        key = request_key(record["request"])
        if key in seen:
            duplicates.append(record)
            continue
        seen.add(key)
        kept.append(record)
    return kept, duplicates
