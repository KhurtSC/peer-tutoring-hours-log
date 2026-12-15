"""Run the matching tests against the AI slop version: python ai-slop/run_tests.py

The tests are the same ones the real system passes. Only find_matches is
swapped for the slop version, in the test modules and in the API.
"""

import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # the project folder, so `tests` can be imported

import api  # noqa: E402
from tests import test_api_requests, test_matching, test_overlaps  # noqa: E402

spec = importlib.util.spec_from_file_location("matching_slop", os.path.join(HERE, "matching_slop.py"))
slop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(slop)

# The tests and the API imported find_matches by name, so replace that name in each.
for module in (api, test_matching, test_overlaps):
    module.find_matches = slop.find_matches

loader = unittest.defaultTestLoader
suite = unittest.TestSuite([
    loader.loadTestsFromTestCase(test_overlaps.FindMatchesContractTests),
    loader.loadTestsFromTestCase(test_matching.FindMatchesTests),
    loader.loadTestsFromTestCase(test_matching.MatchesApiTests),
    loader.loadTestsFromTestCase(test_api_requests.MatchesApiTests),
])
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
