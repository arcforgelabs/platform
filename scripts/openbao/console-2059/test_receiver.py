"""Local synthetic checks only. No network or operator setup."""
from pathlib import Path
import sys
import unittest

if __name__ == "__main__":
    folder = Path(__file__).resolve().parent
    scripts = folder.parents[1]
    sys.path[:0] = [str(folder), str(scripts / "release"), str(scripts / "runner-canary")]
    suite = unittest.defaultTestLoader.loadTestsFromNames([
        "test_attended_start.Start", "test_private_review.Review", "test_staff_scope.Staff",
    ])
    sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
