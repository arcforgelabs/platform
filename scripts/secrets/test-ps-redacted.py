#!/usr/bin/env python3
"""Real /proc boundary: synthetic credentials must not reach diagnostic output."""
from pathlib import Path
import subprocess
import sys
import unittest


class ProcessRedaction(unittest.TestCase):
    def test_flags_headers_queries_and_script_arguments(self):
        marker = 'platform-redaction-fixture-872'
        process = subprocess.Popen([
            sys.executable, '-c', 'import time; time.sleep(20)', marker,
            '--token', 'SYNTHETIC_FLAG', '--api-key=SYNTHETIC_ASSIGNMENT',
            '-H', 'X-API-Key: SYNTHETIC_HEADER', '-H', 'Authorization: Basic SYNTHETIC_AUTH',
            'https://example.invalid/?token=SYNTHETIC_QUERY',
            'https://user:SYNTHETIC_PASSWORD@example.invalid/',
            'curl -H "X-API-Key: SYNTHETIC_SCRIPT"',
        ])
        try:
            output = subprocess.check_output([
                'bash', str(Path(__file__).with_name('ps-redacted.sh')), marker,
            ], text=True)
            lines = [line for line in output.splitlines() if line.startswith(str(process.pid) + ' ')]
            self.assertEqual(len(lines), 1)
            self.assertNotIn('SYNTHETIC_', lines[0])
            self.assertIn('<redacted>', lines[0])
        finally:
            process.terminate()
            process.wait()


if __name__ == '__main__':
    unittest.main()
