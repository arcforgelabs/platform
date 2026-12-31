"""Exercise both sides of the inactive Reef job without a network or real key."""
import runpy
import importlib.util
import json
import os
from dataclasses import replace
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
REEF_BOX = operator_hosts["reef_box"]()

ROLES = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROLES / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


gate = load("reef_diagnostics", "gateway-runner/files/reef_diagnostics.py")
box = load("reef_box", "openclaw-gateway/files/support-diagnostics.py")
JOB = gate.Job("1" * 8 + "-1111-4111-8111-111111111111", "c11111", REEF_BOX,
               "22222222-2222-4222-8222-222222222222", "33333333-3333-4333-8333-333333333333",
               gate.ACTION, 1000, 6000)
ACCESS = gate.Access(JOB.account, JOB.box, JOB.account, JOB.box, JOB.grant_id, JOB.action,
                     900, 7000, True, JOB.staff_subject, True)
RESULT = {"state": "connected", "checkedAt": 1200}


class Admission(unittest.TestCase):
    def setUp(self):
        self.console = Mock()
        self.console.claim.side_effect = [True, False]
        self.console.current.return_value = ACCESS
        self.read = Mock(return_value=RESULT)

    def run_job(self, job=JOB, target=JOB.box, times=(1100, 1300, 1301)):
        return gate.run(job, target_box=target, console=self.console,
                        read_channels=self.read, clock_ms=iter(times).__next__)

    def test_allowed_once(self):
        self.assertEqual(self.run_job(), RESULT)
        self.assertRaises(gate.Refused, self.run_job)
        self.read.assert_called_once_with()
        self.assertEqual(self.console.current.call_count, 3)
        self.console.record.assert_called_with(JOB, "checked")

    def test_reason_still_requires_a_live_grant(self):
        self.read.return_value = dict(RESULT, state="none_enabled")
        self.assertEqual(self.run_job(), self.read.return_value)
        self.console.claim.side_effect = [True]
        self.console.current.side_effect = [ACCESS, replace(ACCESS, customer_authorized=False)]
        self.assertRaises(gate.Refused, self.run_job)

    def test_wrong_target_method_or_window(self):
        self.assertRaises(gate.Refused, self.run_job, JOB, "c99999")
        for change in (dict(box="c99999"), dict(action="config.get"), dict(expires_ms=61001),
                       dict(id=""), dict(grant_id="bad"), dict(staff_subject="customer")):
            self.assertRaises(gate.Refused, self.run_job, replace(JOB, **change))
        self.console.claim.assert_not_called()
        self.read.assert_not_called()

    def test_no_call_without_exact_access(self):
        for change in (dict(owner_account="c22222"), dict(grant_account="c22222"),
                       dict(grant_box="c22222"), dict(box="c22222"), dict(grant_id=JOB.id),
                       dict(customer_authorized=False), dict(current_support_member=False),
                       dict(verified_staff_subject=JOB.id), dict(action="box.shell"),
                       dict(starts_ms=1001), dict(ends_ms=1100), dict(ends_ms=10**10)):
            with self.subTest(change=change):
                self.console.claim.side_effect = [True]
                self.console.current.return_value = replace(ACCESS, **change)
                self.assertRaises(gate.Refused, self.run_job)
        self.read.assert_not_called()

    def test_late_or_revoked(self):
        for latest in (replace(ACCESS, grant_id=JOB.id), replace(ACCESS, customer_authorized=False),
                       replace(ACCESS, current_support_member=False), OSError("private")):
            self.console.claim.side_effect = [True]
            self.console.current.side_effect = [ACCESS, latest]
            self.assertRaises(gate.Refused, self.run_job)
            self.console.record.assert_called_with(JOB, "withheld")
        self.assertEqual(self.read.call_count, 4)

    def test_time_edges_and_bad_replies(self):
        for times in ((900, 1200), (6000, 6200), (1100, 6000), (1201, 1300), (1100, 1199)):
            self.console.claim.side_effect = [True]
            self.assertRaises(gate.Refused, self.run_job, times=times)
        for bad in (None, {**RESULT, "logs": "secret"}, {**RESULT, "state": "secret"}):
            self.read.return_value = bad
            self.console.claim.side_effect = [True]
            self.assertRaises(gate.Refused, self.run_job)

    def test_audit_must_not_outlive_grant(self):
        self.assertRaises(gate.Refused, self.run_job, times=(1100, 1300, 6000))
        self.console.record.assert_called_with(JOB, "withheld")
        self.console.claim.side_effect = [True]
        self.console.current.side_effect = [ACCESS, ACCESS, replace(ACCESS, customer_authorized=False)]
        self.assertRaises(gate.Refused, self.run_job)
        self.console.record.assert_called_with(JOB, "withheld")

    def test_no_retry_or_leak_on_error(self):
        self.read.side_effect = RuntimeError("private")
        for _ in range(2):
            with self.assertRaises(gate.Refused) as error:
                self.run_job()
            self.assertNotIn("private", str(error.exception))
        self.read.assert_called_once()

    def test_audit_failure_stops_call(self):
        self.console.record.side_effect = OSError()
        self.assertRaises(gate.Refused, self.run_job)
        self.read.assert_not_called()


class LocalCheck(unittest.TestCase):
    def test_accounts(self):
        for accounts, expected in [
            ([{"connected": True, "phone": "private"}], "connected"),
            ([{"connected": False}, {"enabled": False, "connected": True}], "disconnected"),
            ([{"connected": True}, {"connected": False}], "mixed"),
            ([{"linked": True, "running": True}], "unreported"),
            ([{"connected": 1}], "invalid_reply"), ([], "none_enabled"), (["private"], "invalid_reply"),
            ([{"configured": False}, {"connected": True}], "connected"),
            ([{"configured": False}, {"enabled": False}], "none_enabled"),
            ([{"configured": "no"}], "invalid_reply"),
            ([{"connected": True}, {"running": True}], "unreported")
        ]:
            self.assertEqual(box.connection_state({"channelAccounts": {"sample": accounts}}), expected)

    def test_local_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".openclaw").mkdir()
            (home / ".arcforge").mkdir()
            config = home / ".openclaw/openclaw.json"
            config.write_text('{"gateway":{"mode":"local","bind":"loopback"}}')
            (home / ".arcforge/secrets.json").write_text('{"gateway":{"password":"fixture"}}')
            cli = home / "fixture.py"
            cli.write_text("""
import json, os, sys
assert sys.argv[1:] == ['gateway','call','channels.status','--expect-url','ws://127.0.0.1:18789',
                        '--params', '{"probe":false}', '--json']
assert 'OPENCLAW_GATEWAY_URL' not in os.environ
assert os.environ['OPENCLAW_GATEWAY_PASSWORD'] == 'fixture'
print(json.dumps({'channelAccounts': {'sample': [{'connected': True, 'name': 'private'}]}}))
""")
            cmd = [sys.executable, str(cli)]
            with patch.dict(os.environ, OPENCLAW_GATEWAY_URL="ws://example.invalid"):
                self.assertEqual(box.check(cmd, home), "connected")
            config.write_text('{"gateway":{"mode":"remote","bind":"loopback"}}')
            self.assertRaises(ValueError, box.check, cmd, home)

    def test_reject_arguments_and_hide_timeout(self):
        self.assertEqual(box.main(["config.get"]), 2)
        with patch.dict(os.environ, OPENCLAW_CLI_JSON='["fixture"]'), \
                patch.object(box, "check", side_effect=subprocess.TimeoutExpired("private", 1)), \
                patch("builtins.print") as output:
            self.assertEqual(box.main([]), 0)
            reply = json.loads(output.call_args.args[0])
            self.assertEqual(set(reply), {"state", "checkedAt"})
            self.assertEqual(reply["state"], "call_timeout")


class TimerTests(unittest.TestCase):
    def test_owner_and_real_process_arguments(self):
        import runpy
        import shlex
        files = ROLES / "gateway-runner/files"
        unit = (files / "platform-reef-diagnostics.service").read_text()
        owner, *args = shlex.split(unit.split("ExecStart=")[1].splitlines()[0])
        self.assertEqual(owner, "/usr/local/sbin/platform-customer-gateway")
        self.assertEqual(args, ["reef-rpc", REEF_BOX, "main"])
        gateway = runpy.run_path(str(files / Path(owner).name))
        poll = Mock(return_value=0)
        with patch("os.geteuid", return_value=0), patch("runpy.run_path", return_value={"poll":poll}):
            self.assertEqual(gateway["main"](args), 0)
            poll.assert_called_once_with(gateway["run_gateway"])
            with self.assertRaises(SystemExit):
                gateway["main"](["reef-rpc", "c11111", "main"])
        # Exercise the actual Linux interpreter and /proc argument check.
        # Only replace the production path custody check in this fixture.
        with tempfile.TemporaryDirectory() as root:
            script = Path(root) / Path(owner).name
            script.write_text("import time\nprint('ready', flush=True)\ntime.sleep(10)\n")
            ctx = runpy.run_path(str(files / "platform-job-context"))
            with subprocess.Popen(["/usr/bin/python3","-I",str(script),*args],stdout=subprocess.PIPE) as proc:
                try:
                    self.assertEqual(proc.stdout.readline(), b"ready\n")
                    with patch.dict(ctx["invocation"].__globals__, trusted=os.path.realpath, UID=os.geteuid()):
                        self.assertEqual(ctx["invocation"](ctx["process"](proc.pid),str(script)),args)
                finally:
                    proc.kill()

    def test_stalled_console_stops_at_expiry(self):
        import runpy
        import time
        timer = runpy.run_path(str(ROLES / "gateway-runner/files/platform-reef-diagnostics"))
        client = Mock()
        client.json.side_effect = lambda *_: time.sleep(2)
        remote = timer["Remote"](client, vars(gate))
        with self.assertRaises(TimeoutError):
            remote.current(replace(JOB, expires_ms=timer["now"]()+60))

    def test_fixed_ssh_and_local_command(self):
        import runpy
        import shlex
        timer = runpy.run_path(str(ROLES / "gateway-runner/files/platform-reef-diagnostics"))
        remote = Mock()
        remote.gate = {"run":lambda job, **kw:kw["read_channels"]()}
        remote.send.return_value = {"ok":True}
        with patch("subprocess.Popen") as launch:
            proc = launch.return_value.__enter__.return_value
            proc.returncode = 0
            proc.communicate.return_value = (b'{"state":"unknown","checkedAt":1}', None)
            job = replace(JOB, expires_ms=timer["now"]()+60000)
            self.assertEqual(timer["diagnostic"](job,remote,ROLES.parents[1],{}, "key","proxy"),0)
            cmd = launch.call_args.args[0]
            self.assertIn("StrictHostKeyChecking=yes", cmd)
            self.assertEqual(cmd[-4:-1], ["-l", "arcforge", f"{REEF_BOX}-02-build.arcforge.space"])
            argv = shlex.split(cmd[-1])
            self.assertEqual(json.loads(argv[6].split("=",1)[1]), ["bash","-lc",'exec openclaw "$@"',"openclaw"])


if __name__ == "__main__":
    unittest.main()
