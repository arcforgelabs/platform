#!/usr/bin/env python3
"""Offline tests for platform-wazuh: python3 ansible/roles/gateway-runner/tests/test-platform-wazuh.py"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "..", "files")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


pw = load("platform_wazuh", os.path.join(FILES, "platform-wazuh"))
SHA = "a" * 40

# The shape wazuh-passwords-tool.sh -a writes (values made up).
TOOL_OUTPUT = """\
27/10/2026 10:52:01 INFO: The password for user admin is Ab1.made-up
27/10/2026 10:52:01 INFO: The password for user kibanaserver is Cd2.made-up
27/10/2026 10:52:01 INFO: The password for user admin_backup is Ef3.made-up
27/10/2026 10:52:09 INFO: The password for Wazuh API user wazuh is Gh4.made-up
27/10/2026 10:52:09 INFO: The password for Wazuh API user wazuh-wui is Ij5.made-up
"""

# A stand-in for sops: reads stdin, prints a SOPS-shaped file without it.
FAKE_SOPS = "cat >/dev/null; printf 'admin: ENC[x]\\nwazuh_wui: ENC[y]\\nsops:\\n  age: []\\n'"


class PlatformWazuhTests(unittest.TestCase):
    def test_gateway_candidate_check_and_apply_cannot_skip_hardware(self):
        rs, work = self.fake_role_self()
        rs.operation_requires_go.return_value = True
        rs.require_owner_go.side_effect = rs.Refused("required YubiKey denied")
        for tail in ([], ["--check"]):
            with mock.patch.object(pw, "load_role_self", return_value=rs), mock.patch.object(pw, "fetch") as fetch, mock.patch.object(pw.subprocess, "run") as run, mock.patch.object(pw.os, "geteuid", return_value=0):
                self.assertEqual(pw.main(["agents", "prod-forge-gateway", SHA, *tail]), 1)
                fetch.assert_not_called()
                run.assert_not_called()
                self.assertEqual(rs.locks, [])

    def test_argv_takes_only_the_fixed_steps(self):
        with mock.patch.object(pw.os, "geteuid", return_value=0):
            for argv in ([], ["passwords"], ["seal"], ["shred", "-f"], ["status", "-v"], ["manager"],
                         ["manager", SHA[:39]], ["manager", SHA, "--limit", "all"], ["shell"],
                         ["finish"], ["finish", "main", SHA], ["shred", SHA], ["agents", SHA], ["agents", "wazuh-1", SHA],
                         ["agents", "Bad_Host", SHA], ["agents", "prod-staff-keycloak", SHA, "-e", "x=y"],
                         ["agents", "all", "Main"]):
                with self.assertRaises(SystemExit, msg=argv):
                    pw.main(argv)

    def test_root_only(self):
        with mock.patch.object(pw.os, "geteuid", return_value=1000), \
                mock.patch.object(pw.subprocess, "run") as run:
            for argv in (["status"], ["seal", SHA], ["shred"], ["manager", SHA]):
                with self.assertRaises(SystemExit):
                    pw.main(argv)
        run.assert_not_called()

    def test_pick_takes_only_admin_and_wazuh_wui(self):
        self.assertEqual(pw.pick(TOOL_OUTPUT), {"admin": "Ab1.made-up", "wazuh-wui": "Ij5.made-up"})
        missing = "\n".join(l for l in TOOL_OUTPUT.splitlines() if "wazuh-wui" not in l)
        twice = TOOL_OUTPUT + "INFO: The password for user admin is Zz9.made-up\n"
        for text in ("", missing, twice):
            with self.assertRaises(pw.Refused):
                pw.pick(text)

    def test_status_never_opens_the_password_file(self):
        cmd = pw.REMOTE["status"]
        self.assertNotIn("wazuh-passwords.txt", cmd)
        self.assertIn("grep -vi pass", cmd)

    def test_status_event_metadata_skips_a_cut_line(self):
        """#1157: archives.json is read while it grows; its last line is cut."""
        events = "\n".join([
            json.dumps({"agent": {"name": "prod-forge-openbao-2"}, "timestamp": "t1", "full_log": "secret-payload"}),
            json.dumps({"agent": {"name": "someone-else"}, "timestamp": "t2"}),
            json.dumps({"timestamp": "t3"}),
            json.dumps({"agent": {"name": "prod-forge-openbao-3"}, "timestamp": "t4"}),
            '{"agent": {"name": "prod-forge-openbao-3"}, "timestamp": "t5", "full_log": "cut sho',
        ])
        result = subprocess.run(["jq", "-Rr", pw.EVENT_METADATA], input=events, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["prod-forge-openbao-2\tt1", "prod-forge-openbao-3\tt4"])
        self.assertIn("jq -Rr", pw.REMOTE["status"])

    def test_report_hides_every_password(self):
        failed = TOOL_OUTPUT + "27/10/2026 10:52:10 ERROR: Invalid admin user credentials\n"
        shown = pw.hide(failed)
        for value in ("Ab1.made-up", "Cd2.made-up", "Ef3.made-up", "Gh4.made-up", "Ij5.made-up"):
            self.assertNotIn(value, shown)
        self.assertIn("user kibanaserver is <hidden>", shown)
        self.assertIn("ERROR: Invalid admin user credentials", shown)
        # A line that repeats a value elsewhere is dropped whole.
        self.assertNotIn("echo", pw.hide(TOOL_OUTPUT + "echo Ab1.made-up\n"))


        rs, work = self.fake_role_self()
        with self.patched(rs, work), self.fake_ssh_and_sops(work, FAKE_SOPS) as calls:
            self.assertEqual(pw.main(["seal", SHA]), 0)
        target = os.path.join(work, "out", f"{SHA}-seal", pw.SEALED)
        with open(target) as f:
            sealed = f.read()
        self.assertIn("\nsops:", sealed)
        for value in ("Ab1.made-up", "Ij5.made-up"):
            self.assertNotIn(value, sealed)
        # The values reached sops on stdin only, never argv.
        sops = calls["sops"]
        self.assertIn("Ab1.made-up", sops["input"])
        self.assertNotIn("Ab1.made-up", " ".join(sops["args"]))
        self.assertEqual(sops["cwd"], os.path.join(work, SHA))

    def test_seal_refuses_when_sops_returns_plain_text(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work), self.fake_ssh_and_sops(work, "cat") as _:
            self.assertEqual(pw.main(["seal", SHA]), 1)
        self.assertFalse(os.path.exists(os.path.join(work, "out", f"{SHA}-seal", pw.SEALED)))

    def test_shred_refused_until_a_sealed_copy_exists(self):
        work = tempfile.mkdtemp()
        rs, _ = self.fake_role_self()
        with mock.patch.object(pw, "WORK", work), mock.patch.object(pw.os, "geteuid", return_value=0), \
                mock.patch.object(pw, "load_role_self", return_value=rs), \
                mock.patch.object(pw, "trust_rebuilt_host"), mock.patch.object(pw.subprocess, "run") as run:
            self.assertEqual(pw.main(["shred"]), 1)
            self.assertEqual(rs.locks, [("wazuh", False), ("gateway-role", True)])
            run.assert_not_called()
            path = os.path.join(work, "out", f"{SHA}-seal", pw.SEALED)
            os.makedirs(os.path.dirname(path))
            open(path, "w").close()
            run.return_value.returncode = 0
            self.assertEqual(pw.main(["shred"]), 0)
        self.assertEqual(run.call_args.args[0], pw.SSH + [pw.REMOTE["shred"]])

    def test_finish_runs_the_commits_script_on_wazuh_1(self):
        rs, work = self.fake_role_self()
        real_unpack = rs.unpack

        def unpack(stream, dest, tops):
            real_unpack(stream, dest, tops)
            os.makedirs(os.path.join(dest, "tofu", "wazuh-host"))
            with open(os.path.join(dest, pw.FINISH), "w") as f:
                f.write("echo finish\n")

        rs.unpack = unpack
        with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(pw.main(["finish", SHA]), 0)
        self.assertEqual(rs.locks, [("wazuh", False), ("gateway-role", True)])
        self.assertEqual(run.call_args.args[0], pw.SSH + ["bash -s"])
        self.assertEqual(run.call_args.kwargs["input"], "echo finish\n")
        rs, work = self.fake_role_self(on_main_status="behind")
        with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
            self.assertEqual(pw.main(["finish", SHA]), 1)
        run.assert_not_called()

    def test_manager_refused_when_the_commit_is_not_on_main(self):
        rs, work = self.fake_role_self(on_main_status="behind")
        with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
            self.assertEqual(pw.main(["manager", SHA]), 1)
        run.assert_not_called()

    def test_manager_runs_the_fixed_playbook_on_wazuh_1_only(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(pw.main(["manager", SHA]), 0)
        (cmd,), kw = run.call_args
        self.assertEqual(cmd, ["ansible-playbook", "playbooks/security-monitoring.yml", "--limit", "wazuh-1"])
        self.assertEqual(kw["cwd"], os.path.join(work, SHA, "ansible"))
        self.assertEqual(kw["env"]["SOPS_AGE_KEY_FILE"], pw.SOPS_KEY)

    def test_agents_runs_the_playbook_on_one_host(self):
        for extra, tail in (([], []), (["--no-alloy-token"], ["-e", "security_agent_grafana_token_from_tofu=false"])):
            rs, work = self.fake_role_self()
            with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
                run.return_value.returncode = 0
                self.assertEqual(pw.main(["agents", "prod-staff-keycloak", SHA] + extra), 0)
            (cmd,), kw = run.call_args
            self.assertEqual(cmd, ["ansible-playbook", "playbooks/security-monitoring.yml",
                                   "--limit", "prod-staff-keycloak"] + tail)
            self.assertEqual(kw["cwd"], os.path.join(work, SHA, "ansible"))

    def test_check_keeps_the_fixed_host_and_role_locks(self):
        for argv, host in ((["manager", SHA, "--check"], "wazuh-1"),
                           (["agents", "prod-keycloak", SHA, "--check"], "prod-keycloak")):
            rs, work = self.fake_role_self()
            with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
                run.return_value.returncode = 0
                self.assertEqual(pw.main(argv), 0)
            self.assertEqual(run.call_args.args[0], ["ansible-playbook", "playbooks/security-monitoring.yml",
                                                   "--limit", host, "--check", "--diff"])
            self.assertEqual(rs.locks, [("wazuh", False), ("gateway-role", True)])

    def test_manager_never_enrolls_a_missing_or_changed_device(self):
        device = {"ID": "new", "DNSName": pw.TAILNET_NAME + ".", "Tags": ["tag:wazuh"]}
        for args in ([], ["--check"]):
            with tempfile.TemporaryDirectory() as work:
                marker = os.path.join(work, "wazuh-1.node")
                with self.fake_tailnet(work, [device]) as held:
                    self.assertEqual(pw.main(["manager", SHA, *args]), 1)
                    self.assertFalse(os.path.exists(marker))
                    with open(marker, "w") as f:
                        f.write("original\n")
                    self.assertEqual(pw.main(["manager", SHA, *args]), 1)
                    self.assertEqual([c[0] for c in held.calls], ["tailscale"])
                    with open(marker) as f:
                        self.assertEqual(f.read(), "original\n")

    def test_manager_rechecks_after_checkout_and_requires_strict_ssh(self):
        for args in ([], ["--check"]):
            rs, work = self.fake_role_self()
            with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
                pw.require_recorded_host.side_effect = [None, pw.Refused("changed")]
                self.assertEqual(pw.main(["manager", SHA, *args]), 1)
                run.assert_not_called()
                pw.require_recorded_host.side_effect = None
                run.return_value.returncode = 4
                self.assertEqual(pw.main(["manager", SHA, *args]), 4)
                rs.record.assert_not_called()
                env = run.call_args.kwargs["env"]
                self.assertEqual(env["ANSIBLE_HOST_KEY_CHECKING"], "True")
                opts = env["ANSIBLE_SSH_ARGS"].split()
                for option in ("StrictHostKeyChecking=yes", "ControlMaster=no", "ControlPath=none",
                               "ControlPersist=no", "UpdateHostKeys=no", "UserKnownHostsFile=" + pw.KNOWN_HOSTS,
                               "GlobalKnownHostsFile=/dev/null", "VerifyHostKeyDNS=no", "BatchMode=yes"):
                    self.assertIn(option, opts)
                self.assertNotIn("accept-new", env["ANSIBLE_SSH_ARGS"])

    def test_status_and_report_use_known_keys_and_shared_locks(self):
        work = tempfile.mkdtemp()
        device = {"ID": "nNew", "DNSName": pw.TAILNET_NAME + ".", "Tags": ["tag:wazuh"],
                  "TailscaleIPs": ["100.87.132.109"]}
        marker = os.path.join(work, "wazuh-1.node")
        with open(marker, "w") as f:
            f.write("nNew\n")
        with self.fake_tailnet(work, [device]) as held:
            self.assertEqual(pw.main(["status"]), 0)
            self.assertEqual(pw.main(["report"]), 0)
        self.assertEqual(set(held.locks), {("gateway-role", True), ("wazuh", False)})
        ssh = [c for c in held.calls if c[0] == "ssh"]
        self.assertEqual([c[-1] for c in ssh], [pw.REMOTE["status"], pw.REMOTE["read"]])
        self.assertTrue(all("StrictHostKeyChecking=yes" in c for c in ssh))
        self.assertNotIn("accept-new", " ".join(" ".join(c) for c in held.calls if c[0] == "ssh"))
        self.assertFalse([c for c in held.calls if c[0] == "ssh-keygen"])
        with open(marker) as marker_file:
            self.assertEqual(marker_file.read(), "nNew\n")

    def test_status_refuses_an_unknown_host_key_without_rewriting_trust(self):
        work = tempfile.mkdtemp()
        device = {"ID": "nNew", "DNSName": pw.TAILNET_NAME + ".", "Tags": ["tag:wazuh"]}
        marker = os.path.join(work, "wazuh-1.node")
        with open(marker, "w") as f:
            f.write("nNew\n")

        def run(cmd, **kw):
            calls.append(cmd)
            if cmd[0] == "tailscale":
                return subprocess.CompletedProcess(cmd, 0, json.dumps({"Peer": {"1": device}}), "")
            if cmd[0] == "ssh":
                return subprocess.CompletedProcess(cmd, 255, "", "Host key verification failed.")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        calls = []
        rs, _ = self.fake_role_self()
        with mock.patch.object(pw, "WORK", work), mock.patch.object(pw.os, "geteuid", return_value=0), \
                mock.patch.object(pw, "load_role_self", return_value=rs), \
                mock.patch.object(pw.subprocess, "run", side_effect=run):
            self.assertEqual(pw.main(["status"]), 255)
        ssh = [c for c in calls if c[0] == "ssh"]
        self.assertEqual(len(ssh), 1)
        self.assertIn("StrictHostKeyChecking=yes", ssh[0])
        self.assertFalse([c for c in calls if c[0] == "ssh-keygen"])
        with open(marker) as marker_file:
            self.assertEqual(marker_file.read(), "nNew\n")

    def test_report_separates_ssh_refusal_from_a_missing_password_file(self):
        work = tempfile.mkdtemp()
        device = {"ID": "nNew", "DNSName": pw.TAILNET_NAME + ".", "Tags": ["tag:wazuh"]}
        marker = os.path.join(work, "wazuh-1.node")
        with open(marker, "w") as f:
            f.write("nNew\n")
        secret = "Host key verification failed. do-not-print"

        def run(cmd, **kw):
            if cmd[0] == "tailscale":
                return subprocess.CompletedProcess(cmd, 0, json.dumps({"Peer": {"1": device}}), "")
            if cmd[0] == "ssh":
                return subprocess.CompletedProcess(cmd, ssh_code, "", secret)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        rs, _ = self.fake_role_self()
        ssh_code = 255
        err = io.StringIO()
        with mock.patch.object(pw, "WORK", work), mock.patch.object(pw.os, "geteuid", return_value=0), \
                mock.patch.object(pw, "load_role_self", return_value=rs), \
                mock.patch.object(pw.subprocess, "run", side_effect=run), \
                mock.patch.object(pw.sys, "stderr", err):
            self.assertEqual(pw.main(["report"]), 255)
        shown = err.getvalue()
        self.assertIn("SSH to wazuh-1 failed", shown)
        self.assertNotIn("no first-boot password file", shown)
        self.assertNotIn(secret, shown)
        ssh_code = 1
        err = io.StringIO()
        with mock.patch.object(pw, "WORK", work), mock.patch.object(pw.os, "geteuid", return_value=0), \
                mock.patch.object(pw, "load_role_self", return_value=rs), \
                mock.patch.object(pw.subprocess, "run", side_effect=run), \
                mock.patch.object(pw.sys, "stderr", err):
            self.assertEqual(pw.main(["report"]), 1)
        shown = err.getvalue()
        self.assertIn("no first-boot password file", shown)
        self.assertNotIn("SSH to wazuh-1 failed", shown)
        self.assertNotIn(secret, shown)

    def test_status_and_report_refuse_a_missing_or_changed_marker_without_mutation(self):
        work = tempfile.mkdtemp()
        device = {"ID": "nNew", "DNSName": pw.TAILNET_NAME + ".", "Tags": ["tag:wazuh"],
                  "TailscaleIPs": ["100.87.132.109"]}
        marker = os.path.join(work, "wazuh-1.node")
        with self.fake_tailnet(work, [device]) as held:
            self.assertEqual(pw.main(["status"]), 1)
            self.assertEqual(pw.main(["report"]), 1)
        self.assertFalse(os.path.exists(marker))
        self.assertFalse([c for c in held.calls if c[0] in ("ssh", "ssh-keygen")])
        with open(marker, "w") as f:
            f.write("nOld\n")
        with self.fake_tailnet(work, [device]) as held:
            self.assertEqual(pw.main(["status"]), 1)
            self.assertEqual(pw.main(["report"]), 1)
        with open(marker) as marker_file:
            self.assertEqual(marker_file.read(), "nOld\n")
        self.assertFalse([c for c in held.calls if c[0] in ("ssh", "ssh-keygen")])

    def test_alloy_pause_is_one_fixed_command_with_known_keys(self):
        work = tempfile.mkdtemp()
        device = {"ID": "nNew", "DNSName": pw.TAILNET_NAME + ".", "Tags": ["tag:wazuh"]}
        with open(os.path.join(work, "wazuh-1.node"), "w") as f:
            f.write("nNew\n")
        with self.fake_tailnet(work, [device]) as held:
            self.assertEqual(pw.main(["alloy-pause"]), 0)
        self.assertEqual(set(held.locks), {("gateway-role", True), ("wazuh", False)})
        ssh = [c for c in held.calls if c[0] == "ssh"]
        self.assertEqual(ssh, [pw.SSH_KNOWN + [pw.REMOTE["alloy-pause"]]])
        self.assertFalse([c for c in held.calls if c[0] in ("ssh-keygen", "ansible-playbook")])
        remote = pw.REMOTE["alloy-pause"]
        # The resume timer is made before Alloy stops, for a fixed time.
        self.assertLess(remote.index("systemd-run"), remote.index("systemctl stop alloy.service"))
        self.assertIn("--on-active=20min", remote)
        self.assertIn("/usr/bin/systemctl start alloy.service", remote)
        self.assertIn("--unit=arcforge-alloy-resume ", remote)

    def test_alloy_pause_takes_no_argument_and_needs_the_recorded_host(self):
        with mock.patch.object(pw.os, "geteuid", return_value=0):
            for argv in (["alloy-pause", "60"], ["alloy-pause", SHA], ["alloy-pause", "--minutes", "5"]):
                with self.assertRaises(SystemExit, msg=argv):
                    pw.main(argv)
        work = tempfile.mkdtemp()
        device = {"ID": "nNew", "DNSName": pw.TAILNET_NAME + ".", "Tags": ["tag:wazuh"]}
        with self.fake_tailnet(work, [device]) as held:
            self.assertEqual(pw.main(["alloy-pause"]), 1)
        self.assertFalse([c for c in held.calls if c[0] in ("ssh", "ssh-keygen")])
        self.assertFalse(os.path.exists(os.path.join(work, "wazuh-1.node")))

    def test_status_refuses_when_the_wazuh_lock_is_held(self):
        rs, work = self.fake_role_self()

        def host_lock(name, shared=False):
            if name == "wazuh":
                raise rs.Refused("another job holds the wazuh lock")
            rs.locks.append((name, shared))

        rs.host_lock = host_lock
        with mock.patch.object(pw, "WORK", work), mock.patch.object(pw.os, "geteuid", return_value=0), \
                mock.patch.object(pw, "load_role_self", return_value=rs), \
                mock.patch.object(pw.subprocess, "run") as run:
            self.assertEqual(pw.main(["status"]), 1)
            self.assertEqual(pw.main(["report"]), 1)
        run.assert_not_called()
        self.assertFalse(os.path.exists(os.path.join(work, "wazuh-1.node")))

    def test_no_ssh_unless_one_tagged_wazuh_1_device(self):
        """A recorded ID alone is insufficient."""
        work = tempfile.mkdtemp()
        with open(os.path.join(work, "wazuh-1.node"), "w") as f:
            f.write("nA\n")
        one = {"ID": "nA", "DNSName": pw.TAILNET_NAME + ".", "Tags": ["tag:wazuh"]}
        for peers in ([], [one, dict(one, ID="nB")], [dict(one, Tags=["tag:gateway"])]):
            with self.fake_tailnet(work, peers) as held:
                self.assertEqual(pw.main(["manager", SHA]), 1)
            self.assertEqual([c[0] for c in held.calls], ["tailscale"], msg=peers)
            with open(os.path.join(work, "wazuh-1.node")) as f:
                self.assertEqual(f.read(), "nA\n")

    # Helpers

    @contextlib.contextmanager
    def fake_tailnet(self, work, peers):
        calls = []
        rs, _ = self.fake_role_self()

        def run(cmd, **kw):
            calls.append(cmd)
            if cmd[0] == "ssh" and cmd[-1:] == [pw.REMOTE["read"]]:
                return subprocess.CompletedProcess(cmd, 0, TOOL_OUTPUT, "")
            out = json.dumps({"Peer": {str(i): p for i, p in enumerate(peers)}}) if cmd[0] == "tailscale" else ""
            return subprocess.CompletedProcess(cmd, 0, out, "")

        held = types.SimpleNamespace(calls=calls, locks=rs.locks)
        with mock.patch.object(pw, "WORK", work), mock.patch.object(pw.os, "geteuid", return_value=0), \
                mock.patch.object(pw, "load_role_self", return_value=rs), \
                mock.patch.object(pw.subprocess, "run", side_effect=run):
            yield held

    def fake_role_self(self, on_main_status="identical"):
        work = tempfile.mkdtemp()
        config = os.path.join(work, "runner.json")
        with open(config, "w") as f:
            json.dump({"repo": "arcforgelabs/platform"}, f)

        class Refused(Exception):
            pass

        def on_main(github, repo, token, sha):
            if on_main_status not in ("identical", "ahead"):
                raise Refused("not on main")

        def unpack(stream, dest, tops):
            os.makedirs(os.path.join(dest, "ansible"), exist_ok=True)

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            require_owner_go=mock.Mock(), record=mock.Mock(), operation_requires_go=mock.Mock(return_value=False),
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            load=lambda name, path: tools, on_main=on_main,
            resolve=lambda github, repo, token, ref: on_main(github, repo, token, ref) or ref, unpack=unpack,
            ROLE_LOCK="gateway-role", locks=[],
        )
        rs.installed_source = lambda: types.SimpleNamespace(
            checkout=lambda sha, dest: rs.unpack(None, dest, ("fixture-" + sha,)))
        rs.host_lock = lambda name, shared=False: rs.locks.append((name, shared))
        return rs, work

    @contextlib.contextmanager
    def fake_ssh_and_sops(self, work, sops_script):
        """ssh prints TOOL_OUTPUT; sops is a real child process (sops_script)."""
        calls = {}
        real_run = subprocess.run

        def run(cmd, **kw):
            if cmd[:len(pw.SSH)] == pw.SSH:
                return subprocess.CompletedProcess(cmd, 0, TOOL_OUTPUT, "")
            calls["sops"] = {"args": cmd, "input": kw.get("input", ""), "cwd": kw.get("cwd")}
            return real_run(["sh", "-c", sops_script], **{k: v for k, v in kw.items() if k != "env"})

        with mock.patch.object(pw.subprocess, "run", side_effect=run):
            yield calls

    @contextlib.contextmanager
    def patched(self, rs, work):
        with mock.patch.object(pw, "require_recorded_host"), mock.patch.object(pw, "load_role_self", return_value=rs), \
                mock.patch.object(pw, "WORK", work), mock.patch.object(pw, "trust_rebuilt_host"), \
                mock.patch.object(pw.os, "geteuid", return_value=0):
            yield


if __name__ == "__main__":
    unittest.main()
