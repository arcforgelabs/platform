#!/usr/bin/env python3
"""unseal-ceremony.sh with stand-in sops and ssh: no YubiKey, key or network.

    python3 -I scripts/openbao/test-unseal-ceremony.py
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().with_name("unseal-ceremony.sh")
SHARE = "c3ludGhldGljLXNoYXJl"
COMMIT = "a" * 40
SOPS = """#!/usr/bin/env bash
echo sops-start >>"$LOG/order"
sleep 0.3
echo sops-end >>"$LOG/order"
printf '%s' "$FAKE_SHARE"
exit "$SOPS_EXIT"
"""
SSH = """#!/usr/bin/env bash
echo ssh-start >>"$LOG/order"
printf '%s\\n' "$@" >"$LOG/ssh-args"
env | grep -v '^FAKE_SHARE=' >"$LOG/ssh-env"
cat >"$LOG/ssh-stdin"
exit "$SSH_EXIT"
"""


class Ceremony(unittest.TestCase):
    def ceremony(self, *args, share=SHARE, sops_exit=0, ssh_exit=0):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in ("bin", "log", "scripts/openbao", "secrets/recovery"):
            (tmp / folder).mkdir(parents=True)
        shutil.copy(SCRIPT, tmp / "scripts/openbao")
        (tmp / "secrets/recovery/openbao-unseal-init-test.sops.json").write_text("{}")
        for name, body in (("sops", SOPS), ("ssh", SSH)):
            (tmp / "bin" / name).write_text(body)
            (tmp / "bin" / name).chmod(0o755)
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LOG": str(tmp / "log"), "FAKE_SHARE": share,
               "SOPS_EXIT": str(sops_exit), "SSH_EXIT": str(ssh_exit), "OPENBAO_GATEWAY": "test-gateway"}
        # -x: the script must turn tracing off before it holds the share.
        done = subprocess.run(["bash", "-x", str(tmp / "scripts/openbao/unseal-ceremony.sh"), *args],
                              env=env, capture_output=True, text=True, timeout=30)
        log = {p.name: p.read_text() for p in (tmp / "log").iterdir()}
        self.assertNotIn(SHARE, done.stdout + done.stderr)
        return done, log

    def test_kit_opens_before_sign_in_and_share_goes_only_to_stdin(self):
        done, log = self.ceremony(COMMIT)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(log["order"].split(), ["sops-start", "sops-end", "ssh-start"])
        self.assertEqual(log["ssh-stdin"], SHARE + "\n")
        self.assertEqual(log["ssh-args"].split(),
                         ["-T", "test-gateway", "sudo", "-n", "platform-openbao", "unseal-open", COMMIT])
        self.assertNotIn(SHARE, log["ssh-env"])

    def test_a_kit_that_does_not_open_sends_nothing(self):
        for share, code in ((SHARE, 1), ("", 1), ("", 0)):
            with self.subTest(share=bool(share), code=code):
                done, log = self.ceremony(COMMIT, share=share, sops_exit=code)
                self.assertNotEqual(done.returncode, 0)
                self.assertNotIn("ssh-start", log["order"])
                self.assertIn("nothing was sent", done.stderr)

    def test_gateway_failure_is_reported(self):
        self.assertEqual(self.ceremony(COMMIT, ssh_exit=7)[0].returncode, 7)

    def test_only_a_full_commit_is_accepted(self):
        for args in ((), ("main",), ("a" * 39,), (COMMIT, COMMIT)):
            with self.subTest(args=args):
                done, log = self.ceremony(*args)
                self.assertEqual(done.returncode, 2)
                self.assertEqual(log, {})


if __name__ == "__main__":
    unittest.main()
