#!/usr/bin/env python3
"""Offline entry/child boundary and native sshd parser proof. No daemon or PIN."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import pwd
import runpy
import socket
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from jinja2 import Environment, StrictUndefined, UndefinedError
import yaml

ROLE = Path(__file__).resolve().parents[1]
ROOT = ROLE.parents[2]
SOURCE = ROLE / "files/openbao-recovery2059-status"
MOD = runpy.run_path(str(SOURCE))
GLOBALS = MOD["main"].__globals__
ENTRY = MOD["ENTRY"]
ACCOUNT = MOD["ACCOUNT"]
HOST = MOD["HOST"]


def undefined(hint):
    raise UndefinedError(hint)


ENV = Environment(undefined=StrictUndefined, trim_blocks=True)
ENV.globals["undef"] = undefined
INVENTORY = yaml.safe_load((ROOT / "ansible/inventory/hosts.yml").read_text())
OPERATORS = INVENTORY["all"]["children"]["gateway"]["vars"]["platform_operators"]


def render(name, enabled=True, host=HOST, operators=None):
    values = {"inventory_hostname": host, "hostvars": {"prod-forge-gateway": {
        "platform_operators": OPERATORS if operators is None else operators}}}
    if enabled is not None:
        values["openbao_recovery2059_status_enabled"] = enabled
    return ENV.from_string((ROLE / "templates" / name).read_text()).render(values)


class EntryTest(unittest.TestCase):
    def invoke(self, argv, original="status", identity=True):
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.argv", [str(SOURCE), *argv]), patch.dict(os.environ, {}, clear=True):
            if original is not None:
                os.environ["SSH_ORIGINAL_COMMAND"] = original
            identity_check = unittest.mock.Mock(return_value=identity)
            with patch("os.close") as close, patch.dict(GLOBALS, {
                    "allowed_identity": identity_check,
                    "service_state": unittest.mock.Mock(return_value="active")}):
                state = GLOBALS["service_state"]
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = MOD["main"]()
                if argv != ["-c", ENTRY] or original != "status":
                    identity_check.assert_not_called()
                return rc, out.getvalue(), err.getvalue(), close.call_count, state.call_count

    def test_exact_status_and_fixed_envelope(self):
        rc, out, err, closed, calls = self.invoke(["-c", ENTRY])
        self.assertEqual((rc, err, closed, calls), (0, "", 1, 1))
        value = json.loads(out)
        self.assertEqual(value, {"version": 1, "host": HOST, "entry": "status-only",
                                "installation": "not-attested", "openbao_service": "active",
                                "recovery_acceptance": "not-qualified",
                                "privileged_operations": "absent"})
        self.assertLess(len(out.encode()), 300)

    def test_all_other_commands_refuse_before_input_or_child(self):
        for original in (None, "", " status", "status ", "status\n", "status x", "status;id",
                         "STATUS", "sftp", "internal-sftp", "scp -t /tmp/x",
                         "sh", "root", "generate-root", "enroll", "issuer", "approve", "read"):
            with self.subTest(original=original):
                self.assertEqual(self.invoke(["-c", ENTRY], original), (64, "", "refused\n", 0, 0))
        for argv in ([], ["status"], ["-c", "status"], ["-c", ENTRY, "x"], ["-i"]):
            self.assertEqual(self.invoke(argv), (64, "", "refused\n", 0, 0))
        self.assertEqual(self.invoke(["-c", ENTRY], identity=False), (64, "", "refused\n", 1, 0))

    def test_identity_main_host_nonroot_no_supplementary_groups(self):
        values = {"os.getuid": 10001, "os.geteuid": 10001, "os.getgid": 10001,
                  "os.getegid": 10001, "os.getgroups": [10001], "socket.gethostname": HOST,
                  "pwd.getpwuid": type("User", (), {"pw_name": ACCOUNT})()}
        def check(overrides):
            with contextlib.ExitStack() as stack:
                for name, value in {**values, **overrides}.items():
                    stack.enter_context(patch(name, return_value=value))
                return MOD["allowed_identity"]()
        self.assertTrue(check({}))
        # Vary each condition without trusting the actual fixture host.
        for name, value in (("os.getuid", 0), ("os.geteuid", 0), ("os.getgid", 0),
                            ("os.getegid", 0), ("os.getgroups", [10001, 27]),
                            ("socket.gethostname", HOST + "-unseal"),
                            ("pwd.getpwuid", type("User", (), {"pw_name": "foreign"})())):
            with self.subTest(name=name):
                self.assertFalse(check({name: value}))

    def test_child_fixed_argv_clean_environment_and_no_stdin(self):
        with tempfile.TemporaryDirectory() as directory:
            tool = Path(directory) / "systemctl"
            tool.write_text('#!/usr/bin/python3 -I\nimport os,sys\n'
                            'assert sys.argv[1:] == ["--no-pager","--no-ask-password",'
                            '"is-active","openbao.service"]\n'
                            'assert set(os.environ) <= {"PATH","LANG","LC_ALL","LC_CTYPE"}\n'
                            'assert sys.stdin.buffer.read() == b""\n'
                            'print("active")\n')
            tool.chmod(0o755)
            with patch.dict(GLOBALS, {"SYSTEMCTL": str(tool)}), patch.dict(os.environ, {
                    "SYSTEMD_HOST": "not-used.invalid", "BAO_TOKEN": "fake-never-forwarded"}):
                self.assertEqual(MOD["service_state"](), "active")

    def test_child_output_and_exit_status_sanitized_and_bounded(self):
        with tempfile.TemporaryDirectory() as directory:
            tool = Path(directory) / "systemctl"
            for payload, rc, expected in ((b"active\n", 0, "active"), (b"failed\n", 3, "failed"),
                                          (b"inactive\n", 3, "inactive"), (b"active\n", 3, "unknown"),
                                          (b"active", 0, "unknown"), (b"\xff\n", 0, "unknown"),
                                          (b"active\nfake-private-text\n", 0, "unknown"),
                                          (b"x" * 65, 0, "unknown"), (b"x" * 100000, 0, "unknown")):
                tool.write_text('#!/usr/bin/python3 -I\nimport os,sys\n'
                                'os.write(2,b"fake-private-error")\n'
                                f'os.write(1,{payload!r})\nsys.exit({rc})\n')
                tool.chmod(0o755)
                with patch.dict(GLOBALS, {"SYSTEMCTL": str(tool)}):
                    self.assertEqual(MOD["service_state"](), expected)
            with patch.dict(GLOBALS, {"SYSTEMCTL": str(tool) + "-absent"}):
                self.assertEqual(MOD["service_state"](), "unknown")

    def test_timeout_including_closed_stdout_and_inherited_pipe(self):
        with tempfile.TemporaryDirectory() as directory:
            tool = Path(directory) / "systemctl"
            for body in ('import time; time.sleep(30)',
                         'import os,time; os.close(1); time.sleep(30)',
                         'import os,time; p=os.fork(); time.sleep(30) if p == 0 else os._exit(0)'):
                tool.write_text('#!/usr/bin/python3 -I\n' + body + '\n')
                tool.chmod(0o755)
                with patch.dict(GLOBALS, {"SYSTEMCTL": str(tool), "TIMEOUT": 0.1}):
                    start = time.monotonic()
                    self.assertEqual(MOD["service_state"](), "unknown")
                    self.assertLess(time.monotonic() - start, 1.0)

    def test_executable_entry_with_explicit_fixture_identity_and_fixed_child(self):
        # Rewrite ONLY fixture identity and the fixed native executable path.
        # This does not prove installed identity, custody, systemd or human approval.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "json.py").write_text('raise RuntimeError("untrusted module must not load")\n')
            tool = root / "systemctl"
            tool.write_text('#!/usr/bin/python3 -I\nprint("active")\n')
            tool.chmod(0o755)
            entry = root / "entry"
            source = SOURCE.read_text().replace('ACCOUNT = "openbao-recovery2059"',
                                                'ACCOUNT = ' + repr(pwd.getpwuid(os.getuid()).pw_name))
            source = source.replace('HOST = "prod-forge-openbao"', 'HOST = ' + repr(socket.gethostname()))
            source = source.replace('set(os.getgroups()) <= {gid}', 'set() <= {gid}')
            source = source.replace('SYSTEMCTL = "/usr/bin/systemctl"', 'SYSTEMCTL = ' + repr(str(tool)))
            entry.write_text(source)
            entry.chmod(0o755)
            env = {"SSH_ORIGINAL_COMMAND": "status", "PYTHONPATH": directory,
                   "SYSTEMD_HOST": "ignored.invalid"}
            # Open, idle stdin must not block the entry. No source stdin is read.
            with subprocess.Popen([str(entry), "-c", ENTRY], env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                proc.wait(timeout=2)
                out, err = proc.communicate()
                self.assertEqual((proc.returncode, err), (0, b""))
                self.assertEqual(json.loads(out)["openbao_service"], "active")
            supplied = subprocess.run([str(entry), "-c", ENTRY], env=env,
                                      input=b"fake-private-input", capture_output=True, timeout=2)
            self.assertEqual(supplied.returncode, 0, supplied.stderr)
            self.assertNotIn(b"fake-private", supplied.stdout + supplied.stderr)
            refused = subprocess.run([str(entry), "-c", ENTRY],
                                     env={"SSH_ORIGINAL_COMMAND": "approve"}, input=b"fake-private-input",
                                     capture_output=True, timeout=2)
            self.assertEqual((refused.returncode, refused.stdout, refused.stderr), (64, b"", b"refused\n"))


class SshTest(unittest.TestCase):
    def test_disabled_preserves_original_policy_and_main_host_only(self):
        existing = "PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\nAllowUsers root\n"
        directives = lambda text: [line.strip() for line in text.splitlines()
                                   if line.strip() and not line.lstrip().startswith("#")]
        for flag in (None, False):
            self.assertEqual(render("openbao-recovery2059-authorized_keys.j2", flag).strip(), "")
            config = render("openbao-recovery2059-sshd.conf.j2", flag)
            self.assertNotIn("Match User", config)
            self.assertIn("AllowUsers root\n", config)
            self.assertEqual(directives(config), directives(existing))
        for flag in ("false", "true", 1, []):
            for template in ("openbao-recovery2059-authorized_keys.j2", "openbao-recovery2059-sshd.conf.j2"):
                with self.assertRaises(UndefinedError):
                    render(template, flag)
        for host in (HOST + "-unseal", HOST + "-drill", HOST + "-2", "foreign"):
            for template in ("openbao-recovery2059-authorized_keys.j2", "openbao-recovery2059-sshd.conf.j2"):
                with self.assertRaises(UndefinedError):
                    render(template, host=host)
        defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.assertIs(defaults["openbao_recovery2059_status_enabled"], False)
        hosts = INVENTORY["all"]["children"]["openbao"]["hosts"]
        self.assertIs(hosts[HOST]["openbao_recovery2059_status_enabled"], True)
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
        placement = next(t for t in tasks if t.get("ansible.builtin.include_tasks") == "recovery2059.yml")
        self.assertEqual(placement["when"], "openbao_recovery2059_status_enabled")

    def test_exact_existing_public_hardware_inventory_pins(self):
        text = render("openbao-recovery2059-authorized_keys.j2")
        lines = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
        human = next(op for op in OPERATORS if op["name"] == "samuel")
        pins = [human["ssh_public_key"], *human["ssh_backup_keys"]]
        self.assertEqual(len(lines), 3)
        for line, pin in zip(lines, pins):
            self.assertEqual(line, 'restrict,verify-required,command="' + ENTRY + '" ' + ' '.join(pin.split()[1:3]))
            with tempfile.TemporaryDirectory() as directory:
                key = Path(directory) / "public"
                key.write_text(line + "\n")
                result = subprocess.run(["ssh-keygen", "-lf", str(key)], capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
        for change in ("missing", "duplicate-human", "software", "duplicate-key", "same-key-new-label", "extra-option", "newline"):
            ops = copy.deepcopy(OPERATORS)
            human = next(op for op in ops if op["name"] == "samuel")
            if change == "missing":
                ops.remove(human)
            elif change == "duplicate-human":
                ops.append(copy.deepcopy(human))
            elif change == "software":
                human["ssh_public_key"] = human["ssh_public_key"].replace("sk-ssh-ed25519@openssh.com", "ssh-ed25519")
            elif change == "duplicate-key":
                human["ssh_backup_keys"][0] = human["ssh_public_key"]
            elif change == "same-key-new-label":
                human["ssh_backup_keys"][0] = human["ssh_public_key"] + "-other-label"
            elif change == "extra-option":
                human["ssh_public_key"] = human["ssh_public_key"].replace("verify-required ", "verify-required,no-touch-required ")
            else:
                human["ssh_public_key"] += "\n"
            with self.subTest(change=change), self.assertRaises(UndefinedError):
                render("openbao-recovery2059-authorized_keys.j2", operators=ops)

    def native(self, directory, user, enabled=True, prefix="", suffix=""):
        root = Path(directory)
        hostkey = root / "host"
        if not hostkey.exists():
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(hostkey)], check=True)
        config = root / "sshd_config"
        config.write_text(f"HostKey {hostkey}\n" + prefix + render("openbao-recovery2059-sshd.conf.j2", enabled) + suffix)
        result = subprocess.run(["/usr/sbin/sshd", "-T", "-f", str(config), "-C",
                                 f"user={user},host=fixture.invalid,addr=192.0.2.1"],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        values = {}
        for line in result.stdout.splitlines():
            key, value = line.split(" ", 1)
            values[key] = (values[key] + " " + value) if key in values else value
        return values

    def assert_restricted(self, config):
        expected = {
            "allowusers": "root openbao-recovery2059", "authenticationmethods": "publickey",
            "pubkeyauthentication": "yes", "pubkeyacceptedalgorithms": "sk-ssh-ed25519@openssh.com",
            "pubkeyauthoptions": "touch-required verify-required",
            "authorizedkeysfile": "/etc/ssh/openbao-recovery2059/authorized_keys",
            "authorizedkeyscommand": "none", "authorizedprincipalsfile": "none",
            "authorizedprincipalscommand": "none", "trustedusercakeys": "none",
            "forcecommand": ENTRY, "disableforwarding": "yes", "permitopen": "none",
            "permitlisten": "none", "permittunnel": "no", "maxsessions": "1",
        }
        for name in ("passwordauthentication", "kbdinteractiveauthentication", "hostbasedauthentication",
                     "gssapiauthentication", "allowagentforwarding", "allowtcpforwarding",
                     "allowstreamlocalforwarding", "x11forwarding", "permittty", "permituserrc",
                     "permituserenvironment"):
            expected[name] = "no"
        for name, value in expected.items():
            self.assertEqual(config[name], value, name)

    def test_native_match_and_root_setup_unchanged(self):
        # A synthetic SOFTWARE HOST key only enables -T. It approves no person.
        with tempfile.TemporaryDirectory() as directory:
            self.assert_restricted(self.native(directory, ACCOUNT, suffix=(
                "TrustedUserCAKeys /fixture/alternate-ca\n"
                "AuthorizedKeysFile .ssh/authorized_keys\n"
                "AuthorizedKeysCommand /bin/echo\n"
                "AuthorizedKeysCommandUser root\n"
                "AuthorizedPrincipalsFile /fixture/principals\n"
                "AuthorizedPrincipalsCommand /bin/echo\n"
                "AuthorizedPrincipalsCommandUser root\n")))
            disabled = self.native(directory, "root", False)
            root = self.native(directory, "root")
            disabled.pop("allowusers")
            self.assertEqual({k: v for k, v in root.items() if k != "allowusers"}, disabled)
            # OpenSSH prints either documented synonym, depending on version.
            self.assertIn(root["permitrootlogin"], ("without-password", "prohibit-password"))
            self.assertEqual(root["forcecommand"], "none")

    def test_native_locale_acceptance_does_not_weaken_entry_but_earlier_match_refuses(self):
        with tempfile.TemporaryDirectory() as directory:
            locale = self.native(directory, ACCOUNT, prefix="AcceptEnv LANG LC_*\n")
            self.assert_restricted(locale)
            self.assertEqual(locale["acceptenv"], "LANG LC_*")
            contaminated = self.native(directory, ACCOUNT, prefix=f"Match User {ACCOUNT}\n ForceCommand /bin/sh\nMatch all\n")
            with self.assertRaises(AssertionError):
                self.assert_restricted(contaminated)


class RoleTest(unittest.TestCase):
    def ansible(self, root, tasks, values=None, handlers=None):
        play = [{"name": "Offline hardware-entry role boundary", "hosts": "localhost",
                 "connection": "local", "gather_facts": False,
                 "vars": values or {}, "tasks": tasks, "handlers": handlers or []}]
        (root / "play.yml").write_text(yaml.safe_dump(play, sort_keys=False))
        (root / "ansible.cfg").write_text("[defaults]\ninterpreter_python=/usr/bin/python3\n")
        env = {**os.environ, "ANSIBLE_CONFIG": str(root / "ansible.cfg"),
               "ANSIBLE_LOCAL_TEMP": str(root / "local"), "ANSIBLE_NOCOLOR": "1"}
        binary = shutil.which("ansible-playbook")
        self.assertIsNotNone(binary, "use the existing pinned Ansible proof environment")
        return subprocess.run([binary, "-i", "localhost,", str(root / "play.yml")],
                              env=env, cwd=root, capture_output=True, text=True, timeout=90)

    def test_native_account_and_path_collision_guards(self):
        source = yaml.safe_load((ROLE / "tasks/recovery2059.yml").read_text())
        guard = next(t for t in source if t["name"].startswith("Refuse a foreign account"))
        account = ["x", "991", "991", "Ansible openbao recovery2059",
                   "/etc/ssh/openbao-recovery2059", ENTRY]
        group = ["x", "991", ""]
        tasks = []
        host_guard = yaml.safe_load((ROLE / "tasks/main.yml").read_text())[0]
        for host, enabled, failure in ((HOST, True, False), (HOST + "-2", False, False),
                                       (HOST + "-2", True, True), (HOST, "true", True)):
            task = copy.deepcopy(host_guard)
            task.update(vars={"inventory_hostname": host, "openbao_seal": "transit",
                              "openbao_recovery2059_status_enabled": enabled,
                              "openbao_raft_peers": [], "ansible_distribution": "Ubuntu",
                              "ansible_distribution_release": "resolute", "ansible_architecture": "x86_64"},
                        register="checked", ignore_errors=True)
            tasks.extend([task, {"ansible.builtin.assert": {"that": "checked.failed == " + str(failure).lower()}}])
        for user, grp, failure in ((None, None, False), (account, group, False),
                                   (None, group, True), (account, None, True),
                                   ([*account[:3], "foreign", *account[4:]], group, True),
                                   (["x", "0", *account[2:]], group, True)):
            task = copy.deepcopy(guard)
            task.update(vars={"getent_passwd": {ACCOUNT: user}, "getent_group": {ACCOUNT: grp}},
                        register="checked", ignore_errors=True)
            tasks.extend([task, {"ansible.builtin.assert": {"that": "checked.failed == " + str(failure).lower()}}])
        for name, values, failure in (
                ("Refuse existing supplementary group access", {"openbao_recovery2059_groups": {"stdout": "991"}}, False),
                ("Refuse existing supplementary group access", {"openbao_recovery2059_groups": {"stdout": "991 27"}}, True),
                ("Refuse other primary users of the private group", {}, False),
                ("Refuse other primary users of the private group", {"getent_passwd": {ACCOUNT: account, "foreign": account}}, True)):
            task = copy.deepcopy(next(t for t in source if t["name"] == name))
            task.update(vars={"getent_passwd": {ACCOUNT: account}, "getent_group": {ACCOUNT: group}, **values},
                        register="checked", ignore_errors=True)
            tasks.extend([task, {"ansible.builtin.assert": {"that": "checked.failed == " + str(failure).lower()}}])
        path_guard = next(t for t in source if t["name"].startswith("Refuse foreign or writable"))
        path = {"exists": True, "uid": 0, "gid": 0, "mode": "0755", "islnk": False,
                "isreg": True, "isdir": False, "nlink": 1}
        for stat, user, failure in ((path, account, False), (path, None, True),
                                    ({**path, "uid": 123}, account, True),
                                    ({**path, "islnk": True}, account, True),
                                    ({**path, "mode": "0777"}, account, True),
                                    ({**path, "nlink": 2}, account, True)):
            task = copy.deepcopy(path_guard)
            task.pop("loop"); task.pop("loop_control")
            task.update(vars={"item": {"item": ENTRY, "stat": stat},
                              "getent_passwd": {ACCOUNT: user}}, register="checked", ignore_errors=True)
            tasks.extend([task, {"ansible.builtin.assert": {"that": "checked.failed == " + str(failure).lower()}}])
        with tempfile.TemporaryDirectory() as directory:
            result = self.ansible(Path(directory), tasks)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_root_mode_synonyms_keep_password_modes_denied(self):
        block = next(t for t in yaml.safe_load((ROLE / "tasks/sshd.yml").read_text()) if "block" in t)
        source = next(t for t in block["block"] if t["name"].startswith("Preserve all effective gateway root"))
        tasks = []
        for mode, failure in (("without-password", False), ("prohibit-password", False),
                              ("yes", True), ("no", True), ("forced-commands-only", True)):
            task = copy.deepcopy(source)
            task.pop("when")
            task.update(vars={
                "openbao_sshd_root_before": {"stdout_lines": ["allowusers root", "permitrootlogin " + mode]},
                "openbao_sshd_root_after": {"stdout_lines": ["allowusers root", "allowusers " + ACCOUNT,
                                                           "permitrootlogin " + mode]},
            }, register="checked", ignore_errors=True)
            tasks.extend([task, {"ansible.builtin.assert": {"that": "checked.failed == " + str(failure).lower()}}])
        with tempfile.TemporaryDirectory() as directory:
            result = self.ansible(Path(directory), tasks)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_full_ssh_integration_idempotency_and_failure_restore(self):
        # Run the real SSH task block against an isolated complete configuration.
        # Only fixture paths and file ownership change. No daemon or account changes.
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config, fragment, hostkey = (root / name for name in ("sshd_config", "10-openbao.conf", "host"))
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(hostkey)], check=True)
            original = render("openbao-recovery2059-sshd.conf.j2", False)
            fragment.write_text(original); fragment.chmod(0o644)
            source = (ROLE / "tasks/sshd.yml").read_text().replace(
                "/etc/ssh/sshd_config.d/10-openbao.conf", str(fragment))
            source = source.replace(".uid == 0", ".uid == " + str(os.getuid()))
            source = source.replace(".gid == 0", ".gid == " + str(os.getgid()))
            tasks = yaml.safe_load(source)
            def adapt(items):
                for task in items:
                    for key in ("block", "rescue"):
                        if key in task:
                            adapt(task[key])
                    for key in ("ansible.builtin.template", "ansible.builtin.copy"):
                        if key in task:
                            task[key]["owner"], task[key]["group"] = str(os.getuid()), str(os.getgid())
                    if "ansible.builtin.template" in task:
                        task["ansible.builtin.template"]["src"] = str(ROLE / "templates/openbao-recovery2059-sshd.conf.j2")
                        task["ansible.builtin.template"]["validate"] = f"/usr/sbin/sshd -t -h {hostkey} -f %s"
                    command = task.get("ansible.builtin.command")
                    if command == "/usr/sbin/sshd -t":
                        task["ansible.builtin.command"] = {"argv": ["/usr/sbin/sshd", "-t", "-f", str(config)]}
                    elif isinstance(command, dict) and command["argv"][0] == "/usr/sbin/sshd":
                        command["argv"].extend(["-f", str(config)])
            adapt(tasks)
            values = {"inventory_hostname": HOST, "openbao_recovery2059_status_enabled": True}
            handlers = [{"name": "Reload sshd", "ansible.builtin.copy": {
                "dest": str(root / "reload-requested"), "content": "fixture reload only"}}]
            config.write_text(f"HostKey {hostkey}\nAcceptEnv LANG LC_*\nInclude {fragment}\nUsePAM yes\nSubsystem sftp internal-sftp\n")
            proof = tasks + [{"ansible.builtin.assert": {"that": "openbao_sshd_placed.changed"}}]
            proof += copy.deepcopy(tasks) + [{"ansible.builtin.assert": {"that": "not openbao_sshd_placed.changed"}}]
            result = self.ansible(root, proof, values, handlers)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(fragment.read_text(), render("openbao-recovery2059-sshd.conf.j2"))
            self.assertTrue((root / "reload-requested").exists())
            (root / "reload-requested").unlink()
            fragment.write_text(original)
            config.write_text(f"HostKey {hostkey}\nMatch User {ACCOUNT}\n ForceCommand /bin/sh\nMatch all\nInclude {fragment}\n")
            result = self.ansible(root, tasks, values, handlers)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("SSH integration failed", result.stdout)
            self.assertEqual(fragment.read_text(), original)
            self.assertFalse((root / "reload-requested").exists())


if __name__ == "__main__":
    unittest.main()
