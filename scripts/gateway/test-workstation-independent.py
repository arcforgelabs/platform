#!/usr/bin/env python3
"""Offline transport proof without workstation files. No live issuer, SSH, or key touch."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("operator_client", ROOT / "scripts/gateway/operator-client.py")
client = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(client)


class WorkstationLossTests(unittest.TestCase):
    def exercise(self, fail=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "fresh-home"
            home.mkdir(mode=0o700)
            token = root / "fixture-token"
            token.write_text("synthetic-machine-token")
            token.chmod(0o600)
            known = root / "known-hosts"
            known.write_text("synthetic owner-installed host pin\n")
            known.chmod(0o600)
            config = {"machine_identity": "prod-arc-haven",
                      "gateway_host": "gateway.example.test",
                      "openbao_addr": "https://issuer.example.test",
                      "machine_token_file": str(token), "known_hosts": str(known)}
            captured = []
            original = client.capture

            def capture(argv, env, data=None):
                # Use real OpenSSH for ephemeral keys. Replace only the remote SSH boundary.
                self.assertEqual(env, {"PATH": "/usr/bin:/bin", "LANG": "C"})
                if argv[0] == "/usr/bin/ssh-keygen":
                    return original(argv, env, data)
                self.assertEqual(argv[0], "/usr/bin/ssh")
                captured.append(argv)
                key = Path(argv[argv.index("-i") + 1])
                self.assertEqual(key.parent.parent, Path("/dev/shm"))
                self.assertTrue(key.is_file())
                self.assertEqual(key.stat().st_mode & 0o077, 0)
                self.assertTrue(Path(str(key) + "-cert.pub").is_file())
                self.assertEqual(argv[-2:], ["arc-operator@gateway.example.test", "job-list"])
                self.assertEqual(argv[1:7], ["-F", "/dev/null", "-p", "2222", "-T", "-i"])
                for setting in ("IdentityAgent=none", "IdentitiesOnly=yes", "StrictHostKeyChecking=yes",
                                "ForwardAgent=no", "ClearAllForwardings=yes", "ControlMaster=no",
                                "ControlPath=none", "PermitLocalCommand=no", "KnownHostsCommand=none",
                                "UserKnownHostsFile=" + str(known)):
                    self.assertIn(setting, argv)
                if fail:
                    raise client.Refused("synthetic remote refusal")
                return b"{}"

            def issue(request, timeout):
                self.assertEqual(request.full_url, "https://issuer.example.test/v1/ssh-operators/sign/openclaw")
                self.assertEqual(timeout, 10)
                body = json.loads(request.data)
                self.assertEqual(body["valid_principals"], "arc-platform-operator")
                self.assertEqual(body["ttl"], "5m")
                self.assertTrue(body["public_key"].startswith("ssh-ed25519 "))
                return io.BytesIO(json.dumps({"data": {"signed_key":
                    "ssh-ed25519-cert-v01@openssh.com SYNTHETIC"}}).encode())

            class Issuer:
                open = staticmethod(issue)

            # Hostile ambient client settings must not select a signer or shared connection.
            with patch.dict(os.environ, {"HOME": str(home), "SSH_AUTH_SOCK": "/missing/workstation-agent",
                                         "SSH_ASKPASS": "/missing/workstation-prompt"}), \
                    patch.object(client.ssl, "create_default_context", return_value=None), \
                    patch.object(client.urllib.request, "build_opener", return_value=Issuer()), \
                    patch.object(client, "capture", side_effect=capture):
                if fail:
                    with self.assertRaisesRegex(client.Refused, "synthetic remote refusal"):
                        client.request("job-list", config)
                else:
                    self.assertEqual(client.request("job-list", config), b"{}")
            self.assertEqual(len(captured), 1)
            key = Path(captured[0][captured[0].index("-i") + 1])
            self.assertFalse(key.parent.exists())
            self.assertEqual(list(home.iterdir()), [])
            self.assertEqual(token.read_text(), "synthetic-machine-token")
            self.assertEqual(known.read_text(), "synthetic owner-installed host pin\n")

    def test_read_uses_no_workstation_files_or_ambient_signer(self):
        self.exercise()

    def test_refusal_cleans_ephemeral_identity_without_fallback(self):
        self.exercise(fail=True)


if __name__ == "__main__":
    unittest.main()
