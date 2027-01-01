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
STAFF = IDENTITY + b"prod-gw-c00001-01 fixture " + hashlib.sha256(PUBLIC).hexdigest().encode() + b"\n"


class StaffTerminal(unittest.TestCase):
    def test_binding(self):
        args = [JOB, INSTANCE, BOOT, PUBLIC, LEASE, APPLIED, STAFF, 1000, b"prod-gw-c00001-01", "fixture"]
        terminal.binding(*args)
        for index, value in [
            (0, JOB + "a"), (0, "../" + JOB), (1, INSTANCE.upper()), (2, INSTANCE),
            (3, PUBLIC * 2), (3, PUBLIC.replace(b"sk-", b"")), (3, PUBLIC.replace(b"Z", b"A")),
            (4, LEASE.replace(b"1500", b"99999999999999")), (4, LEASE + b"\n"),
            (5, APPLIED.upper()), (6, STAFF.replace(b"fixture", b"other")),
            (6, STAFF.replace(b"c00001", b"other")), (7, 1200),
        ]:
            with self.subTest(index=index), self.assertRaises(ValueError):
                terminal.binding(*args[:index], value, *args[index + 1:])

    @unittest.skipUnless(os.geteuid() == 0, "requires isolated root-owned fixture")
    def test_operator_binding_is_private(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "operator"
            path.write_bytes(b"fixture")
            for mode in (0o644, 0o640):
                path.chmod(mode)
                with self.assertRaises(ValueError):
                    terminal.record(path, private=True)
                self.assertEqual(terminal.record(path), b"fixture")
            for mode in (0o400, 0o600):
                path.chmod(mode)
                self.assertEqual(terminal.record(path, private=True), b"fixture")

    def test_credential_uses_independent_host_directory(self):
        unit = Path(__file__).with_name("arc-staff-terminal@.service").read_text()
        self.assertEqual([line for line in unit.splitlines() if line.startswith("LoadCredential=")],
                         ["LoadCredential=host-instance:/run/arc-support-host/host-instance"])
        self.assertNotIn("[Install]", unit)

    def test_gateway_fingerprint_contract(self):
        import base64
        import runpy
        from unittest.mock import Mock
        gateway = Path(__file__).resolve().parents[2] / "ansible/roles/gateway-runner/files/platform-stage-restore"
        compare = runpy.run_path(str(gateway))["compare_stage_host"]
        host = "prod-gw-c00001-01"
        public = b"ssh-ed25519 " + base64.b64encode(
            bytes.fromhex("0000000b7373682d6564323535313900000020")+bytes(range(32)))
        customer = Mock()
        customer.bounded_observation.return_value = b"\n".join([BOOT,host.encode(),INSTANCE,public,BOOT])
        with (patch.dict(compare.__globals__, HOST=host, pinned_peer=lambda *a,**kw: (["fixture"], "")),
              patch.object(subprocess,"check_output",return_value="fixture " + public.decode())):
            proof = compare(customer, {"server":INSTANCE.decode()}, {}, Path)
        private = " ".join(proof).encode()+b"\n"
        def check(instance=INSTANCE, key=public, entry=private, boot=BOOT):
            with patch.object(terminal, "record", side_effect=[instance,key,entry]) as reader:
                terminal.check_machine(host.encode(),INSTANCE,boot)
                reader.assert_called_with(terminal.ENROLLED.parent / "machine", private=True)
        check(key=public+b" fixture\n")
        for changed in [dict(instance=BOOT),dict(boot=BOOT.replace(b"b",b"c")),
                        dict(key=public[:-1]+b"A"),dict(key=public+b"\n"+public),
                        dict(entry=private*2),dict(entry=b"")]:
            with self.assertRaises(ValueError):
                check(**changed)

    def test_private_machine_and_operator(self):
        from types import SimpleNamespace
        host = b"prod-gw-c00001-01"
        value = b"fixture " + INSTANCE + b" " + host + b" " + hashlib.sha256(PUBLIC).hexdigest().encode() + b"\n"
        with (patch.object(terminal.socket, "gethostname", return_value=host.decode()),
              patch.object(terminal, "record", return_value=value) as read,
              patch.object(terminal.pwd, "getpwnam", return_value=SimpleNamespace(pw_name="fixture", pw_uid=1001)) as user):
            self.assertEqual(terminal.local_identity(INSTANCE, PUBLIC), (host, "fixture"))
            for bad in (value*2, value.replace(b"fixture", b"*"), value.replace(host,b"other"),
                        value.replace(INSTANCE, BOOT), value[:-3]+b"zz\n"):
                read.return_value = bad
                with self.assertRaises(ValueError):
                    terminal.local_identity(INSTANCE, PUBLIC)
            read.return_value = value
            user.return_value.pw_uid = 0
            with self.assertRaises(ValueError):
                terminal.local_identity(INSTANCE, PUBLIC)

    def test_ssh_policy(self):
        daemon = os.environ.get("TEST_SSHD") or shutil.which("sshd")
        if not daemon:
            self.skipTest("requires OpenSSH server with -G")
        args = terminal.arguments("fixture")
        self.assertEqual(args[1], "-i")
        output = subprocess.check_output([daemon, "-G", *args[2:]], text=True, timeout=5)
        options = set(output.splitlines())
        self.assertEqual([x for x in output.splitlines() if x.startswith("hostkey ")],
                         ["hostkey /etc/ssh/ssh_host_ed25519_key"])
        self.assertIn("hostkeyalgorithms ssh-ed25519", options)
        for expected in (
            "permitrootlogin no", "passwordauthentication no", "kbdinteractiveauthentication no",
            "disableforwarding yes", "permittty yes", "allowusers fixture", "maxsessions 1",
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
                  patch.object(terminal, "require_claim") as require_claim,
                  patch.object(terminal, "check_machine") as check_machine,
                  patch.object(terminal, "local_identity", return_value=(b"prod-gw-c00001-01", "fixture")),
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
                check_machine.reset_mock()
                require_claim.reset_mock()
                listener.accept.side_effect = withdraw
                with self.assertRaises(FileNotFoundError):
                    terminal.serve(JOB)
                self.assertEqual(check_machine.call_count, 2)
                self.assertEqual(require_claim.call_count, 1)
                listener.bind.assert_called_once_with(("127.0.0.1", 2223))
                decision.write_bytes(STAFF)
                with self.assertRaises(FileExistsError):
                    terminal.serve(JOB)
                listener.accept.assert_called_once()


if __name__ == "__main__":
    unittest.main()
