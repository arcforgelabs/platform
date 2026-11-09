#!/usr/bin/env python3
"""Run real fixture entrypoints with failed package setup, never host layout/network."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class BootstrapFailure(unittest.TestCase):
    def test_package_failure_stops_before_attacks(self):
        # Exported Bash functions substitute only unsafe setup effects. An exit at
        # groupadd safely detects the old fall-through before any host layout.
        for fixture in ("symlink-attack.sh", "plan-gate-attack.sh"):
            for phase in ("update", "install", "verification"):
                with self.subTest(fixture=fixture, phase=phase), tempfile.TemporaryDirectory() as tmp:
                    env_file = Path(tmp) / "bash-env"
                    env_file.write_text('''
[() {
  case "$2" in /.dockerenv|/workflows/plan.yml|/etc/ssl/certs/ca-certificates.crt) return 0 ;; esac
  builtin [ "$@"
}
command() {
  if [[ "$1" == -v && ( "$2" == python3 || "$2" == sudo ) ]]; then return 1; fi
  builtin command "$@"
}
sed() { :; }
apt-get() {
  case " $* " in *" $FAIL_PHASE "*) echo "simulated package failure" >&2; return 42 ;; esac
  return 0
}
timeout() { shift; "$@"; }
groupadd() { echo "LAYOUT REACHED" >&2; exit 86; }
export -f [ command sed apt-get timeout groupadd
''')
                    result = subprocess.run(
                        ["bash", str(HERE / fixture)], text=True, capture_output=True,
                        env={**os.environ, "BASH_ENV": str(env_file), "FAIL_PHASE": phase}, timeout=5,
                    )
                    output = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 2, output)
                    self.assertIn("SETUP ERROR:", output)
                    self.assertNotIn("LAYOUT REACHED", output)
                    self.assertNotIn("PASS:", output)
                    self.assertNotIn("FAIL:", output)


if __name__ == "__main__":
    unittest.main()
