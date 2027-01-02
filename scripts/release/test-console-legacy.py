"""Keep the #2059 transport tests separate from release confirmation."""
from pathlib import Path
import runpy
import unittest


def load_tests(loader, tests, pattern):
    route = runpy.run_path(str(Path(__file__).with_name("test-console-route.py")))
    tests.addTests(loader.loadTestsFromTestCase(route["ConsoleTests"]))
    proof = runpy.run_path(str(Path(__file__).with_name("test-console-proof.py")))
    tests.addTests(loader.loadTestsFromTestCase(proof["ProofTests"]))
    compute = runpy.run_path(str(Path(__file__).with_name("test-console-compute.py")))
    tests.addTests(loader.loadTestsFromTestCase(compute["Compute"]))
    return tests


if __name__ == "__main__":
    unittest.main()
