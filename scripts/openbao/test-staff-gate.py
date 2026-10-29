#!/usr/bin/env python3
"""Prove the staff setup hold. This is not proof of one-use release."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import os
import subprocess
import tempfile
import threading
import unittest


CONFIGURE = Path(__file__).with_name("configure-staff.sh")


class StaffGate(unittest.TestCase):
    def test_valid_pins_cannot_start_setup_or_pass_pre_init_check(self):
        requests = []

        class Server(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_PUT(self):
                requests.append(self.path)
                self.send_response(500)
                self.end_headers()

            do_GET = do_POST = do_PATCH = do_DELETE = do_PUT

        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt",
                            "ec_paramgen_curve:P-256", "-out", str(work / "key")],
                           check=True, capture_output=True)
            public_key = subprocess.run(["openssl", "pkey", "-in", str(work / "key"),
                                         "-pubout"], check=True, capture_output=True).stdout.decode()
            pins = work / "pins.json"
            pins.write_text(json.dumps({
                "bound_issuer": "https://staff.example/realms/staff",
                "bound_audiences": ["openbao"], "client_id": "openbao-cli",
                "public_keys": {"test": {"public_key": public_key}},
            }))
            server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                env = {"PATH": os.environ["PATH"], "HOME": folder,
                       "BAO_ADDR": f"http://127.0.0.1:{server.server_port}",
                       "BAO_TOKEN": "synthetic", "OPENBAO_STAFF_JWT_FILE": str(pins)}
                for args in ([], ["--check"]):
                    with self.subTest(args=args):
                        requests.clear()
                        result = subprocess.run([str(CONFIGURE), *args], env=env,
                                                capture_output=True, timeout=5)
                        self.assertEqual(requests, [], "setup contacted OpenBao during the hold")
                        self.assertEqual(result.returncode, 1)
                        self.assertIn(b"staff approval is blocked", result.stderr)
                        self.assertIn(b"arcforgelabs/platform#463", result.stderr)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
