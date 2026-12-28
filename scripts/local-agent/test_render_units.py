import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from render_units import units


CONTAINER = "a" * 64
PAIRING = "12345678-1234-4321-8888-123456789abc"
NAME = "arcforge-local-" + PAIRING
ARGS = (CONTAINER, "c7k2mq", PAIRING, "/home/agent")


class LocalAgent(unittest.TestCase):
    def test_one_enrollment_no_pair_or_access_mutation(self):
        files = units(*ARGS)
        commands = {
            line for text in files.values() for line in text.splitlines()
            if line.startswith("Exec")
        }
        self.assertEqual(commands, {
            f"ExecStart=/usr/bin/podman start --attach {CONTAINER}",
            f"ExecStop=/usr/bin/podman stop --time 20 {CONTAINER}",
            f"ExecStart=/usr/bin/podman exec {CONTAINER} /runtime/cloudflared "
            "tunnel --no-autoupdate --protocol quic run --token-file "
            "/home/agent/.arcforge-local/delivery/token",
            f"ExecStart=/usr/bin/podman exec {CONTAINER} node "
            f"/runtime/arcforge-local-ready.mjs c7k2mq {PAIRING} "
            "/home/agent/.arcforge-local/delivery/report.json",
        })

    def test_rejects_ambiguous_targets_and_unit_injection(self):
        for index, bad in enumerate(("latest", "acct\n", PAIRING.upper(),
                                     "/home/../other", "connector%u")):
            args = [*ARGS, "cloudflared"]
            args[index] = bad
            with self.subTest(index=index), self.assertRaises(ValueError):
                units(*args)

    @unittest.skipUnless(shutil.which("systemd-analyze") and Path("/usr/bin/podman").exists(),
                         "requires systemd and Podman")
    def test_systemd_accepts_target_and_siblings(self):
        with tempfile.TemporaryDirectory() as directory:
            for name, text in units(*ARGS).items():
                (Path(directory) / name).write_text(text, encoding="utf-8")
            subprocess.run(["systemd-analyze", "verify", "--recursive-errors=yes",
                            str(Path(directory) / (NAME + ".target"))], check=True)
