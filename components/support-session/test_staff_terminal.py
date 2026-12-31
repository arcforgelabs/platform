"""Offline tests only. Do not contact a customer or request an authenticator."""
import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import staff_terminal as terminal


JOB = "maintenance-000000000001"
INSTANCE = b"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
BOOT = b"bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
PUBLIC = terminal.hardware_types()[0].encode() + b" Zml4dHVyZQ==\n"
APPLIED = b"a" * 32 + b" " + b"b" * 32 + b"\n"
IDENTITY = b" ".join([INSTANCE, JOB.encode(), APPLIED.strip(), BOOT]) + b" "
LEASE = IDENTITY + b"1200 1500\n"
STAFF = IDENTITY + b"prod-gw-brtnrg-01 samuel " + hashlib.sha256(PUBLIC).hexdigest().encode() + b"\n"


class StaffTerminal(unittest.TestCase):
    def test_binding(self):
        args = [JOB, INSTANCE, BOOT, PUBLIC, LEASE, APPLIED, STAFF, 1000]
        terminal.binding(*args)
        for index, value in [
            (0, JOB + "a"), (0, "../" + JOB), (1, INSTANCE.upper()), (2, INSTANCE),
            (3, PUBLIC * 2), (3, PUBLIC.replace(b"sk-", b"")), (3, PUBLIC.replace(b"Z", b"A")),
            (4, LEASE.replace(b"1500", b"99999999999999")), (4, LEASE + b"\n"),
            (5, APPLIED.upper()), (6, STAFF.replace(b"samuel", b"other")),
            (6, STAFF.replace(b"brtnrg", b"other")), (7, 1200),
        ]:
            with self.subTest(index=index), self.assertRaises(ValueError):
                terminal.binding(*args[:index], value, *args[index + 1:])

    def test_ssh_policy(self):
        daemon = os.environ.get("TEST_SSHD") or shutil.which("sshd")
        if not daemon:
            self.skipTest("requires OpenSSH server with -G")
        args = terminal.arguments()
        self.assertEqual(args[1], "-i")
        output = subprocess.check_output([daemon, "-G", *args[2:]], text=True, timeout=5)
        options = set(output.splitlines())
        self.assertEqual([x for x in output.splitlines() if x.startswith("hostkey ")],
                         ["hostkey /etc/ssh/ssh_host_ed25519_key"])
        self.assertIn("hostkeyalgorithms ssh-ed25519", options)
        for expected in (
            "permitrootlogin no", "passwordauthentication no", "kbdinteractiveauthentication no",
            "disableforwarding yes", "permittty yes", "allowusers samuel", "maxsessions 1",
            "pubkeyauthoptions touch-required verify-required", "authenticationmethods publickey",
            "pubkeyacceptedalgorithms " + ",".join(terminal.hardware_types()),
            "authorizedkeysfile /etc/arc-support/operator.pub",
        ):
            self.assertIn(expected, options)

    @unittest.skipUnless(os.geteuid() == 0, "requires isolated root-owned fixture")
    def test_enrollment_and_single_use(self):
        with tempfile.TemporaryDirectory() as temp, socket.socket(socket.AF_UNIX) as publisher:
            root = Path(temp)
            scope = root / JOB
            scope.mkdir()
            publisher.bind(str(scope / "in"))
            (scope / "started").touch()
            (root / "host-instance").write_bytes(INSTANCE + b" " + BOOT + b"\n")
            (root / "boot").write_bytes(BOOT)
            (root / "operator.pub").write_bytes(PUBLIC)
            (scope / "lease").write_bytes(LEASE)
            (scope / "applied").write_bytes(APPLIED)
            with (patch.multiple(terminal, ROOT=root, ENROLLED=root / "operator.pub", BOOT=root / "boot"),
                  patch.dict(os.environ, CREDENTIALS_DIRECTORY=temp, NOTIFY_SOCKET="@test"),
                  patch.object(terminal.time, "clock_gettime_ns", return_value=1000),
                  patch.object(terminal.socket, "socket") as sockets):
                with self.assertRaises(FileNotFoundError):
                    terminal.serve(JOB)
                sockets.assert_not_called()
                decision = scope / "staff"
                decision.write_bytes(STAFF)
                decision.chmod(0o666)
                with self.assertRaises(ValueError):
                    terminal.serve(JOB)
                sockets.assert_not_called()
                decision.chmod(0o600)
                listener = sockets.return_value.__enter__.return_value
                def withdraw():
                    decision.unlink()
                    return sockets.return_value, None
                listener.accept.side_effect = withdraw
                with self.assertRaises(FileNotFoundError):
                    terminal.serve(JOB)
                listener.bind.assert_called_once_with(("127.0.0.1", 2223))
                decision.write_bytes(STAFF)
                with self.assertRaises(FileExistsError):
                    terminal.serve(JOB)
                listener.accept.assert_called_once()


if __name__ == "__main__":
    unittest.main()
