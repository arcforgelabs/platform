"""Test the actual cleanup function with synthetic CLI responses only."""
from pathlib import Path
import subprocess
import unittest


SOURCE = Path(__file__).with_name("staff-setup.sh").read_text()
FUNCTION = SOURCE[SOURCE.index("revoke_root() {"):].split("\n}", 1)[0] + "\n}"
DENIED = """Error looking up token: Error making API request.

URL: GET https://fixture.invalid:8200/v1/auth/token/lookup-self
Code: 403. Errors:

* permission denied"""


class Evidence(unittest.TestCase):
    def check(self, expected, revoke="0", lookup="2", message=DENIED, token="fixture"):
        # No external bao executable. The real function is invoked in the
        # same conditional context as the setup and its exit handler.
        script = r'''
set -euo pipefail
sleep() { :; }
bao() {
  case "$*" in
    "token revoke -self") return "$REVOKE" ;;
    "token lookup") printf '%s\n' "$MESSAGE" >&2; return "$LOOKUP" ;;
    *) echo "unexpected invocation" >&2; return 1 ;;
  esac
}
''' + FUNCTION + '\nrevoke_root || exit 1\n'
        result = subprocess.run(
            ["bash", "-c", script], timeout=3, capture_output=True,
            env={"PATH": "/usr/bin:/bin", "BAO_TOKEN": token, "REVOKE": revoke,
                 "BAO_ADDR": "https://fixture.invalid:8200", "LOOKUP": lookup, "MESSAGE": message},
        )
        self.assertEqual(result.returncode, expected)
        self.assertEqual(result.stdout + result.stderr, b"")

    def test_positive_revocation_and_specific_denial_required(self):
        self.check(0)
        self.check(1, revoke="2")
        self.check(1, lookup="0")
        self.check(1, lookup="1")
        self.check(1, token="")
        for message in ("", "permission denied", "timeout", "connection refused",
                        DENIED.replace("fixture.invalid", "wrong.invalid"),
                        DENIED.replace("403", "503"), DENIED.replace("lookup-self", "lookup"),
                        DENIED + "\nother error"):
            with self.subTest(message=message):
                self.check(1, message=message)


if __name__ == "__main__":
    unittest.main()
