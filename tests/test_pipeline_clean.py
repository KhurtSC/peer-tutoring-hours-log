"""Duplicate removal (pipeline/clean.py)."""

import unittest

from pipeline.clean import remove_duplicates


def record(line, **changes):
    request = {"tutee_id": 1, "subject": "Math", "date": "2027-02-02",
               "start_time": "14:00", "end_time": "15:00", "status": "pending"}
    request.update(changes)
    return {"line": line, "request": request}


def lines(records):
    return [r["line"] for r in records]


class RemoveDuplicatesTests(unittest.TestCase):
    def test_different_requests_are_all_kept(self):
        records = [record(2), record(3, tutee_id=2), record(4, start_time="13:00")]
        kept, duplicates = remove_duplicates(records)
        self.assertEqual((lines(kept), duplicates), ([2, 3, 4], []))

    def test_repeat_keeps_the_first(self):
        kept, duplicates = remove_duplicates([record(2), record(3)])
        self.assertEqual((lines(kept), lines(duplicates)), ([2], [3]))

    def test_request_already_saved_is_a_duplicate(self):
        saved = [{**record(0)["request"], "id": 9, "status": "matched"}]
        kept, duplicates = remove_duplicates([record(2)], saved)
        self.assertEqual((kept, lines(duplicates)), ([], [2]))

    def test_empty_input(self):
        self.assertEqual(remove_duplicates([]), ([], []))


if __name__ == "__main__":
    unittest.main()
