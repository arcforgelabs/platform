#!/usr/bin/env python3
"""Isolated SSH parser/custody and native kernel-lineage contracts. No login."""
import runpy
import copy
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import jinja2

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
REEF_BOX = operator_hosts["reef_box"]()

ROLE = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('native_owner', str(ROLE / 'files/platform-ordinary-provider'))
owner = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(owner)
SHA = 'a' * 40


def environment():
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(ROLE / 'templates'))
    env.filters['to_json'] = json.dumps
    env.filters['hash'] = lambda value, algorithm: hashlib.new(algorithm, value.encode()).hexdigest()
    return env


class RehearsalPolicy(unittest.TestCase):
    def test_real_mint_list_excludes_preview_placement(self):
        import yaml
        scripts = yaml.safe_load((ROLE / "defaults/main.yml").read_text())["platform_mint_scripts"]
        self.assertIn("platform-console", [row["dest"] for row in scripts])
        template = environment().get_template("sudoers-operators.j2")
        for name in ("samuel", "other"):
            rendered = template.render(ansible_managed="fixture",
                platform_operators=[dict(self.hardware_operator(), name=name)],
                platform_mint_scripts=scripts, inventory_hostname="prod-forge-gateway",
                platform_direct_role_enabled=True)
            lines = [line for line in rendered.splitlines() if "/sbin/platform-console " in line]
            self.assertEqual(len(lines), 1)
            pattern = lines[0].split("/sbin/platform-console ", 1)[1]
            self.assertTrue(pattern.startswith("^(") and pattern.endswith("$"))
            self.assertIsNone(re.fullmatch(pattern, "staff-preview-token " + SHA))
            self.assertIsNotNone(re.fullmatch(pattern, "runner-token " + SHA))
            self.assertNotIn("STAFF_PREVIEW_PLACE", rendered)

    def test_only_fixed_inactive_package_journal(self):
        template = environment().get_template("sudoers-operators.j2")
        for name, enabled in (("samuel", True), ("other", True), ("samuel", False)):
            rendered = template.render(ansible_managed="fixture",
                platform_operators=[dict(self.hardware_operator(), name=name)],
                platform_mint_scripts=[], inventory_hostname="prod-forge-gateway",
                platform_direct_role_enabled=enabled)
            lines = [line for line in rendered.splitlines() if "^stage-host-package " in line]
            if name != "samuel" or not enabled:
                self.assertFalse(lines)
                continue
            self.assertEqual(len(lines), 1)
            pattern = lines[0].split("/sbin/platform-role-direct ", 1)[1]
            job = "stage-host-package " + SHA + " stage-2835-host-package"
            self.assertIsNotNone(re.fullmatch(pattern, job))
            for other in (job+" extra", job.replace("2835", "9999"), job.replace(SHA, "main")):
                self.assertIsNone(re.fullmatch(pattern, other))

    def test_attended_staff_preview_placement_only(self):
        import yaml
        scripts = yaml.safe_load((ROLE / "defaults/main.yml").read_text())["platform_mint_scripts"]
        template = environment().get_template("sudoers-operators.j2")
        expected = [
            "Cmnd_Alias STAFF_PREVIEW_PLACE = /usr/local/sbin/platform-console ^staff-preview-token [0-9a-f]{40}$",
            "Defaults!STAFF_PREVIEW_PLACE !use_pty, !log_input, !log_output",
            "samuel ALL=(root) NOPASSWD: STAFF_PREVIEW_PLACE",
        ]
        for change in ({}, {"inventory_hostname": "prod-forge-gateway-next"},
                       {"platform_direct_role_enabled": False}, {"platform_stack_keys_preview_only": False},
                       {"platform_stack_keys_agent_enabled": False}, {"platform_stack_keys_preview_only": "true"},
                       {"platform_operators": [dict(self.hardware_operator(), name="other")]},
                       {"platform_operators": [dict(name="samuel")]}):
            values = dict(ansible_managed="fixture", platform_operators=[dict(self.hardware_operator(), name="samuel")],
                          platform_mint_scripts=scripts, inventory_hostname="prod-forge-gateway", platform_direct_role_enabled=True,
                          platform_stack_keys_preview_only=True, platform_stack_keys_agent_enabled=True)
            rendered = template.render(**(values | change))
            lines = [row for row in rendered.splitlines() if "STAFF_PREVIEW_PLACE" in row or "staff-preview-token" in row]
            self.assertEqual(lines, [] if change else expected)
            self.assertNotIn("/usr/local/sbin/platform-console *", rendered)
            if not change:
                visudo = "/usr/sbin/visudo.ws" if Path("/usr/sbin/visudo.ws").is_file() else "/usr/sbin/visudo"
                parsed = subprocess.run([visudo, "-cf", "-"], input=rendered, capture_output=True, text=True)
                self.assertEqual(parsed.returncode, 0, parsed.stderr)

    def test_exact_router_snapshot_only(self):
        template = environment().get_template("sudoers-operators.j2")
        for host, enabled, name, keys, offered in [
            ("prod-forge-gateway", True, "samuel", True, True),
            ("prod-forge-gateway", False, "samuel", True, False),
            ("prod-forge-gateway", "false", "samuel", True, False),
            ("prod-forge-gateway-next", True, "samuel", True, False),
            ("prod-forge-gateway", True, "other", True, False),
            ("prod-forge-gateway", True, "samuel", False, False),
        ]:
            op = dict(self.hardware_operator() if keys else {}, name=name)
            output = template.render(ansible_managed="fixture", platform_operators=[op],
                                     platform_mint_scripts=[], inventory_hostname=host,
                                     platform_direct_role_enabled=enabled)
            lines = [line for line in output.splitlines() if "platform-clawrouter" in line]
            self.assertEqual(lines, ["samuel ALL=(root) NOPASSWD: /usr/local/libexec/platform-runner/platform-clawrouter ^snapshot$"] if offered else [])

    def test_sure_capacity_only_for_named_gateway_operator(self):
        template = environment().get_template("sudoers-operators.j2")
        for host, enabled, name, offered in [
            ("prod-forge-gateway", True, "samuel", True),
            ("prod-forge-gateway", False, "samuel", False),
            ("prod-forge-gateway-next", True, "samuel", False),
            ("prod-forge-gateway", True, "other", False),
        ]:
            operator = dict(self.hardware_operator(), name=name)
            sudo = template.render(ansible_managed="fixture", platform_operators=[operator],
                                   platform_mint_scripts=[], inventory_hostname=host,
                                   platform_direct_role_enabled=enabled)
            lines = [line for line in sudo.splitlines() if "platform-sure-capacity" in line]
            self.assertEqual(lines, ['samuel ALL=(root) NOPASSWD: /usr/local/sbin/platform-sure-capacity ""'] if offered else [])
            visudo = "/usr/sbin/visudo.ws" if Path("/usr/sbin/visudo.ws").exists() else "/usr/sbin/visudo"
            subprocess.run([visudo, "-cf", "-"], input=sudo, text=True, check=True)

    def test_capacity_snapshot(self):
        loader = importlib.machinery.SourceFileLoader("capacity", str(ROLE / "files/platform-sure-capacity"))
        capacity = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(capacity)
        with mock.patch.object(subprocess, "run") as run:
            good = dict.fromkeys(capacity.FIELDS, 1)
            run.return_value.stdout = json.dumps(good)
            self.assertEqual(capacity.snapshot(), good)
            self.assertEqual(run.call_args.args[0][-2:], ["root@sure-1", "/usr/bin/python3 -IB -"])
            self.assertEqual(run.call_args.kwargs["input"], capacity.PROBE)
            self.assertIn("StrictHostKeyChecking=yes", run.call_args.args[0])
            for bad in [{}, dict(good, extra=1), dict(good, ram_mib=True), dict(good, cpu_count=-1)]:
                run.return_value.stdout = json.dumps(bad)
                with self.assertRaises(ValueError):
                    capacity.snapshot()
        stats = iter(["cpu 1 0 0 1", "cpu 2 0 0 4"])
        def read(path):
            if path.name == "stat":
                return next(stats) + " 0 0 0 0"
            return {"hostname": "sure-1", "vmstat": "oom_kill 0",
                    "meminfo": "MemTotal: 4096\nMemAvailable: 2048\nSwapTotal: 0\nSwapFree: 0"}[path.name]
        with mock.patch.object(Path, "read_text", read), mock.patch("time.sleep"), \
                mock.patch("os.statvfs", return_value=types.SimpleNamespace(f_bavail=512, f_frsize=4096)), \
                mock.patch("builtins.print") as output:
            exec(capacity.PROBE, {})
        data = json.loads(output.call_args.args[0])
        self.assertEqual(data.keys(), capacity.FIELDS)
        self.assertEqual((data["available_mib"], data["cpu_busy_pct"], data["docker_free_mib"]), (2, 25, 2))

    def hardware_operator(self):
        hardware = dict(name="samuel", ssh_public_key="verify-required sk-ssh-ed25519@openssh.com AAAA")
        return hardware

    def test_console_plan_admission_pins_order_and_exact_source_form(self):
        sha = SHA
        order = "console-2766-release"
        with mock.patch.object(owner, "load"), mock.patch.object(
                owner, "root_file", side_effect=ValueError("checking installed owner")) as verify:
            with self.assertRaisesRegex(ValueError, "checking installed owner"):
                owner.native_admission(["first-reply-handoff", sha, "first-reply-2819-delivery"], direct_role=True)
            with self.assertRaisesRegex(ValueError, "checking installed owner"):
                owner.native_admission(["harbor-handoff", sha, "harbor-1580-delivery"], direct_role=True)
            with self.assertRaises(ValueError):
                owner.native_admission(["first-reply-handoff", sha, "unrelated"], direct_role=True)
            with self.assertRaises(ValueError):
                owner.native_admission(["harbor-handoff", sha, "first-reply-2819-delivery"], direct_role=True)
            for command in ("console-plan-2766", "console-plan-2766-status", "access-plan-2377", "access-plan-2377-status",
                            "stage-plan-2377", "stage-plan-2377-status",
                            "stage-check-2377", "stage-check-2377-status",
                            "access-diagnose-2377", "access-diagnose-2377-status"):
                if command.startswith("access-"):
                    order = "clawrouter-2377-groups-plan-01"
                if command.startswith("stage-check"):
                    order = "clawrouter-2377-stage-check-01"
                if command.startswith("stage-plan"):
                    order = "clawrouter-2377-stage-plan-01"
                if command.startswith("access-diagnose"):
                    order = "clawrouter-2377-groups-diagnose-01"
                with self.assertRaisesRegex(ValueError, "checking installed owner"):
                    owner.native_admission([command, sha, order], direct_role=True)
                self.assertTrue(verify.call_args.args[0].endswith("/sbin/platform-role-direct"))
                verify.reset_mock()
                for args in ([command, sha[:12], order], [command, sha, "other"], [command, sha, order, "apply"],
                             ["console-plan-2399", "5bd54359cc7f91a388ab1ab621cfaca091810731", "console-2399-release-5bd54359"],
                             [command + "-apply", sha, order]):
                    with self.assertRaisesRegex(ValueError, "invalid fixed direct role"):
                        owner.native_admission(args, direct_role=True)
                    verify.assert_not_called()

    def test_reason_command_reaches_installed_owner_check_only_for_exact_forms(self):
        with mock.patch.object(owner, "load"), mock.patch.object(
                owner, "root_file", side_effect=ValueError("checking installed owner")) as verify:
            for argv in (["console-d1-0055", SHA, "console-2766-d1"],
                         ["console-d1-0055-reconcile", SHA, "console-2766-d1"],
                         ["console-d1-0055-status", "console-2766-d1"],
                         ["console-d1-0043", SHA, "reef-check"],
                         ["console-d1-0043-reconcile", SHA, "reef-check"],
                         ["console-d1-0043-status", "reef-check"]):
                with self.assertRaisesRegex(ValueError, "checking installed owner"):
                    owner.native_admission(argv, direct_role=True)
                self.assertTrue(verify.call_args.args[0].endswith("/sbin/platform-role-direct"))
                verify.reset_mock()
                for invalid in (argv + ["--sql"], [argv[0].replace("0043", "0044").replace("0055", "0056"), *argv[1:]]):
                    with self.assertRaisesRegex(ValueError, "invalid fixed direct role"):
                        owner.native_admission(invalid, direct_role=True)
                    verify.assert_not_called()

    def test_direct_console_sudo_escapes_journal_range_once(self):
        template = environment().get_template("sudoers-operators.j2")
        hardware = self.hardware_operator()
        sudo = template.render(ansible_managed="fixture", platform_operators=[hardware],
                               platform_mint_scripts=[], inventory_hostname="prod-forge-gateway",
                               platform_direct_role_enabled=True)
        command = "/usr/local/sbin/platform-role-direct"
        journal = r"[a-z0-9][a-z0-9-]{2\,63}$"
        self.assertIn(
            f"samuel ALL=(root) NOPASSWD: {command} ^console-d1-0041(-reconcile)? [0-9a-f]{{40}} {journal}, "
            f"{command} ^console-d1-0041-status {journal}",
            sudo.splitlines(),
        )
        self.assertIn(
            f"samuel ALL=(root) NOPASSWD: {command} ^console-d1-0042(-reconcile)? [0-9a-f]{{40}} {journal}, "
            f"{command} ^console-d1-0042-status {journal}",
            sudo.splitlines(),
        )
        self.assertIn(
            f"samuel ALL=(root) NOPASSWD: {command} ^console-d1-0043(-reconcile)? [0-9a-f]{{40}} {journal}, "
            f"{command} ^console-d1-0043-status {journal}",
            sudo.splitlines(),
        )

        self.assertIn(
            f"samuel ALL=(root) NOPASSWD: {command} ^console-d1-0055(-reconcile)? [0-9a-f]{{40}} console-2766-d1$, "
            f"{command} ^console-d1-0055-status console-2766-d1$",
            sudo.splitlines(),
        )

    def test_rehearsal_sudo_requires_its_own_opt_in_on_the_production_gateway(self):
        template = environment().get_template("sudoers-operators.j2")
        hardware = dict(name="samuel", ssh_public_key="verify-required sk-ssh-ed25519@openssh.com AAAA")
        for host, enabled, offered in [
            ("prod-forge-gateway", False, False),
            ("prod-forge-gateway", "false", False),
            ("prod-forge-gateway", True, True),
            ("prod-forge-gateway-next", True, False),
        ]:
            with self.subTest(host=host, enabled=enabled):
                sudo = template.render(ansible_managed="fixture", platform_operators=[hardware],
                                       platform_mint_scripts=[dict(dest="platform-keycloak-rehearsal")],
                                       inventory_hostname=host, platform_keycloak_rehearsal_enabled=enabled)
                self.assertEqual("/usr/local/sbin/platform-keycloak-rehearsal" in sudo, offered)


class NativePolicy(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='native-policy-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.env = environment()
        self.operators = [dict(name='fixture', ssh_public_key='verify-required sk-ssh-ed25519@openssh.com AAAA primary', ssh_backup_keys=['verify-required sk-ssh-ed25519@openssh.com BBBB backup1', 'verify-required sk-ecdsa-sha2-nistp256@openssh.com CCCC backup2']), dict(name='plain', ssh_public_key='ssh-ed25519 DDDD'), dict(name='mixed', ssh_public_key='verify-required sk-ssh-ed25519@openssh.com EEEE', ssh_backup_keys=['ssh-ed25519 FFFF'])]
        self.dropin = self.env.get_template('ordinary-operator-sshd.j2').render(ansible_managed='fixture', platform_operators=self.operators)
        self.config = self.base / 'sshd_config'
        hostkey = self.base / 'hostkey'
        subprocess.run(['/usr/bin/ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(hostkey)], check=True, capture_output=True)
        self.config.write_text(self.dropin + '\nHostKey ' + str(hostkey) + '\nPidFile ' + str(self.base / 'pid') + '\nUseDNS no\nAuthorizedKeysCommand none\nTrustedUserCAKeys /fixture/alternate-ca\n')
        subprocess.run(['/usr/sbin/sshd', '-t', '-f', str(self.config)], check=True, capture_output=True)
        self.settings = self.effective('fixture')

    def effective(self, account):
        return subprocess.run(['/usr/sbin/sshd', '-T', '-f', str(self.config), '-C', 'user=' + account + ',host=localhost,addr=127.0.0.1'], check=True, text=True, capture_output=True).stdout

    def test_direct_gateway_role_sudo_is_named_hardware_only_and_default_off(self):
        template = self.env.get_template("sudoers-operators.j2")
        hardware = dict(self.operators[0], name="samuel")
        route = "samuel ALL=(root) NOPASSWD: /usr/local/sbin/platform-role-direct"
        for host, enabled, operator, offered in [
            ("prod-forge-gateway", True, hardware, True),
            ("prod-forge-gateway", False, hardware, False),
            ("prod-forge-gateway-next", True, hardware, False),
            ("prod-forge-gateway", True, self.operators[0], False),
            ("prod-forge-gateway", True, dict(self.operators[1], name="samuel"), False),
        ]:
            with self.subTest(host=host, enabled=enabled, operator=operator["name"]):
                sudo = template.render(ansible_managed="fixture", platform_operators=[operator],
                                       platform_mint_scripts=[], inventory_hostname=host,
                                       platform_direct_role_enabled=enabled)
                self.assertEqual(route in sudo, offered)
                self.assertEqual(route + " ^vultr-retire [0-9a-f]{40} trial-[a-f0-9]{12}-(setup|[a-f0-9]{32}|close|abort|check)$" in sudo, offered)
                self.assertEqual(route + " ^first-reply-handoff [0-9a-f]{40} first-reply-2819-delivery$" in sudo, offered)
                self.assertEqual(route + " ^harbor-handoff [0-9a-f]{40} harbor-1580-delivery$" in sudo, offered)
                self.assertEqual(route + " ^console-plan-2766(-status)? [0-9a-f]{40} console-2766-release$" in sudo, offered)
                self.assertEqual(route + " ^access-plan-2377(-status)? [0-9a-f]{40} clawrouter-2377-groups-plan-01$" in sudo, offered)
                self.assertEqual(route + " ^stage-plan-2377(-status)? [0-9a-f]{40} clawrouter-2377-stage-plan-0[12]$" in sudo, offered)
                self.assertEqual(route + " ^stage-check-2377(-status)? [0-9a-f]{40} clawrouter-2377-stage-check-01$" in sudo, offered)
                self.assertEqual(route + " ^access-diagnose-2377(-status)? [0-9a-f]{40} clawrouter-2377-groups-diagnose-0[12]$" in sudo, offered)
                self.assertEqual(route + " ^(check|tools) " in sudo, offered)
                self.assertEqual(route + " ^grafana-key-dates(-reconcile)? " in sudo, offered)
                self.assertEqual(route + " ^(archive-migrate|archive-migrate-reconcile) " in sudo, offered)
                self.assertEqual(route + " ^console-d1-0041(-reconcile)? " in sudo, offered)
                self.assertEqual(route + " ^console-d1-0042(-reconcile)? " in sudo, offered)
                self.assertEqual(route + " ^console-d1-0043(-reconcile)? " in sudo, offered)
                self.assertEqual(route + " ^reef-support-approval-check " in sudo, offered)
                self.assertNotIn(route + " ^reef-support-apply ", sudo)
                opted_in = template.render(ansible_managed="fixture", platform_operators=[operator],
                                           platform_mint_scripts=[], inventory_hostname=host,
                                           platform_direct_role_enabled=enabled,
                                           platform_reef_support_apply_enabled=True)
                self.assertEqual(route + " ^reef-support-apply " in opted_in, offered)
                self.assertEqual("!use_pty, !log_input, !log_output" in "\n".join(
                    line for line in sudo.splitlines() if "platform-role-direct" in line), offered)
                self.assertEqual("Defaults!SURE_PRIVATE_APPROVAL !use_pty, !log_input, !log_output" in sudo, offered)
                self.assertEqual("Defaults!SURE_ACTIVATION !use_pty, !log_input, !log_output" in sudo, offered)
                if offered:
                    self.assertIn("/usr/local/sbin/platform-keycloak ^sure-activate [0-9a-f]{40}$", sudo)
                    self.assertIn("/usr/local/sbin/platform-order-setup ^sure-state-bucket [0-9a-f]{40}$", sudo)
                    self.assertIn("/usr/local/sbin/platform-stack-setup ^keys sure-host [0-9a-f]{40}$", sudo)
                    self.assertNotIn("/usr/local/sbin/platform-device-pickup", sudo)
                    path = self.base / "sudoers"
                    path.write_text(sudo)
                    visudo = "/usr/sbin/visudo.ws" if Path("/usr/sbin/visudo.ws").is_file() else "/usr/sbin/visudo"
                    parsed = subprocess.run([visudo, "-cf", str(path)], capture_output=True, text=True)
                    self.assertEqual(parsed.returncode, 0, parsed.stderr)

    def test_real_sshd_effective_trust_and_same_sudo_uid_eligibility(self):
        sudo = self.env.get_template('sudoers-operators.j2').render(ansible_managed='fixture', platform_operators=self.operators, platform_mint_scripts=[])
        self.env.globals['lookup'] = lambda *args: self.dropin
        policy = json.loads(self.env.get_template('ordinary-operators.json.j2').render(platform_ordinary_sshd_checksum=hashlib.sha256(self.dropin.encode()).hexdigest(), platform_ordinary_operator_accounts={'results':[{'item':op,'uid':1001+i} for i,op in enumerate(self.operators)]}))
        self.assertEqual(set(policy['eligible']), {'1001'})
        self.assertEqual(policy['eligible']['1001']['keys_sha256'], hashlib.sha256(('\n'.join([self.operators[0]['ssh_public_key'], *self.operators[0]['ssh_backup_keys']])+'\n').encode()).hexdigest())
        for account in ('fixture','plain','mixed'):
            settings = set(self.effective(account).splitlines())
            for expected in ('authenticationmethods publickey','authorizedkeyscommand none','trustedusercakeys none','authorizedprincipalsfile none','authorizedprincipalscommand none','passwordauthentication no','kbdinteractiveauthentication no','hostbasedauthentication no','gssapiauthentication no','authorizedkeysfile /etc/arcforge/platform/ordinary-' + account + '.authorized_keys'):
                self.assertIn(expected, settings)
            row = next(line for line in sudo.splitlines() if line.startswith(account + ' ALL=') and 'platform-tofu plan' in line)
            self.assertEqual('platform-tofu apply' in row, account == 'fixture')
        self.assertIn('pubkeyauthoptions verify-required', self.settings)
        self.assertIn('pubkeyacceptedalgorithms sk-ssh-ed25519@openssh.com,sk-ecdsa-sha2-nistp256@openssh.com', self.settings)
        # The actual role copy retains ALL primary/backup values unchanged and
        # writes outside user-home parents; do not print any real key material.
        import yaml
        tasks = yaml.safe_load((ROLE/'tasks/operators.yml').read_text())
        keytask = next(t for t in tasks if t['name'] == "Set each ordinary operator's root-selected SSH keys")['ansible.builtin.copy']
        content = self.env.from_string(keytask['content']).render(item=self.operators[0])
        self.assertEqual(content.splitlines(), [self.operators[0]['ssh_public_key'], *self.operators[0]['ssh_backup_keys']])
        self.assertEqual(keytask['dest'], '/etc/arcforge/platform/ordinary-{{ item.name }}.authorized_keys')
        self.assertEqual(keytask['owner'], 'root')

    def test_real_inode_floor_probe_publish_and_interrupted_copy_recovery(self):
        import yaml
        tasks=yaml.safe_load((ROLE/'tasks/operators.yml').read_text())
        def code(name):
            return next(task['ansible.builtin.command']['argv'][-1] for task in tasks if task['name']==name).replace('/etc/arcforge/platform/ordinary-operators.json',str(self.base/'floor-policy'))
        probe=code('Inspect the ordinary authentication-floor metadata')
        stamp=code('Require a fresh SSH authentication after ordinary trust changes')
        target=self.base/'floor-policy';target.write_text('{}')
        def run(source):return subprocess.run([sys.executable,'-I','-c',source],capture_output=True,text=True)
        self.assertEqual(run(probe).returncode,3)
        self.assertEqual(run(stamp).returncode,0)
        self.assertEqual(run(probe).returncode,0)
        floor=json.loads(os.getxattr(target,'user.platform-native-floor'))
        self.assertEqual(floor['boot'],Path('/proc/sys/kernel/random/boot_id').read_text().strip())
        self.assertGreater(floor['ticks'],0)
        os.setxattr(target,'user.platform-native-floor',b'{"boot":"bad","ticks":1}')
        self.assertEqual(run(probe).returncode,3)
        replacement=self.base/'replacement';replacement.write_text('{}');replacement.replace(target)
        self.assertEqual(run(probe).returncode,3)
        self.assertEqual(run(stamp).returncode,0)
        self.assertEqual(run(probe).returncode,0)

    def test_user_parent_file_replacement_does_not_select_trust(self):
        home = self.base/'home'; home.mkdir(); (home/'.ssh').mkdir()
        selected = home/'.ssh/authorized_keys'; selected.write_text('original')
        selected.unlink(); selected.write_text('replacement')
        self.assertEqual(selected.read_text(), 'replacement')
        self.assertNotIn(str(home), self.settings)
        self.assertIn('authorizedkeysfile /etc/arcforge/platform/ordinary-fixture.authorized_keys', self.settings)
        # Actual production custody checker refuses this user-controlled tree.
        if os.getuid() != 0:
            with self.assertRaisesRegex(ValueError, 'root custody'):
                owner.root_file(selected)

    def model(self, split=False, sudo_image="/usr/bin/sudo"):
        # Explicit model of the two known sudo shapes, NOT native login proof.
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        keys = ('\n'.join([self.operators[0]['ssh_public_key'],*self.operators[0]['ssh_backup_keys']])+'\n').encode()
        (self.base/'ordinary-fixture.authorized_keys').write_bytes(keys)
        (self.base/'sshd.conf').write_text(self.dropin)
        policy = dict(version=1, ssh_policy_sha256=hashlib.sha256(self.dropin.encode()).hexdigest(), eligible={'1001':dict(account='fixture',keys_sha256=hashlib.sha256(keys).hexdigest())})
        (self.base/'policy').write_text(json.dumps(policy))
        rows={}
        def row(pid,parent,uid,exe,argv):
            rows[pid]=dict(pid=pid,parent=parent,ticks=str(pid+1000),uid=tuple(uid),exe=exe,argv=argv,login=1001,session=20,namespace='user:[fixture]')
        row(os.getpid(),10,[0]*4,'/usr/bin/python3',['python3','-I',str(ROLE/'files/platform-ordinary-provider'),'apply','tofu/console',SHA])
        row(10,11,[0]*4,sudo_image,['sudo','-n','platform-tofu','apply','tofu/console',SHA])
        row(11,12,[1001,0,0,0],sudo_image,['sudo','-n','platform-tofu','apply','tofu/console',SHA])
        row(12,13,[1001]*4,'/usr/bin/bash',['-bash'])
        row(13,14,[1001]*4,owner.SSHD,['sshd: fixture@pts/0'])
        row(14,15,[0]*4,owner.SSHD,['sshd: fixture [priv]'])
        row(15,1,[0]*4,owner.SSHD,['sshd: /usr/sbin/sshd -D [listener] 0 of 10-100 startups'])
        if split:
            fixture=json.loads((ROLE/'tests/fixtures/native-sshd-ubuntu2604.json').read_text())
            for pid in (13,14):
                rows[pid]['exe']=fixture['session_image']
                rows[pid]['argv']=[rows[pid]['argv'][0].replace('sshd: ',fixture['title_prefix'],1)]
        return rows, dict(boot=boot,ticks=1)

    def admission(self, rows, floor, during=None, probe_failure=None, custody_failure=None, sudo_image="/usr/bin/sudo", fergus=False, org_actions=False,
                  replacement_context=None, root_check=None, sure_args=None, sure_user="samuel", fleet_user=None, reef_user=None, staff=None):
        replacement = replacement_context is not None
        account = sure_user if sure_args else 'samuel' if replacement else 'fixture'
        argv = sure_args or (['clawhub', SHA] if org_actions else [SHA] if replacement else ['place', SHA] if fergus
                             else ['apply', 'tofu/console', SHA])
        if reef_user:
            account = reef_user
            argv = ["apply", f"tofu/customers@box-{REEF_BOX}", SHA]
        if staff:
            account, argv = staff
        if fleet_user:
            account = fleet_user
            argv = ["apply", "tofu/grafana", SHA, "--fleet-retire-snapshot"]
        context=replacement_context or types.SimpleNamespace(trusted=lambda p:p, process=lambda pid:dict(parent=10),
            invocation=lambda *a: argv, ticks=lambda pid:rows[pid]['ticks'])
        def root(path):
            path=str(path)
            if path==custody_failure:raise ValueError("native policy path lost root custody")
            if path==owner.POLICY: return self.base/'policy'
            if path==owner.SSH_DROPIN: return self.base/'sshd.conf'
            return root_check(path) if root_check else Path(path)
        def settings(*a,**kw):
            self.assertEqual(kw['timeout'],owner.NATIVE_PROBE_TIMEOUT)
            self.assertEqual(kw['env'],{'PATH':'/usr/bin:/bin'})
            if probe_failure and a[0][0]==probe_failure[0]:raise probe_failure[1]
            if a[0][0] == "/usr/bin/systemctl": return types.SimpleNamespace(stdout="15\n")
            if during: during()
            return types.SimpleNamespace(stdout=self.settings.replace('/etc/arcforge/platform/ordinary-fixture.authorized_keys', str(self.base / f'ordinary-{account}.authorized_keys')))
        # Synthetic process rows use an explicit classic image, independent of
        # this test host's installed alternatives. Real chain validation is
        # covered separately, never replaced in actual-proc negatives.
        with mock.patch.object(owner,'system_sudo',return_value=sudo_image), mock.patch.object(owner,'load',return_value=context), mock.patch.object(owner,'native_process',side_effect=lambda pid,*a:copy.deepcopy(rows[pid])), mock.patch.object(owner,'root_file',side_effect=root), mock.patch.object(owner.pwd,'getpwnam',return_value=types.SimpleNamespace(pw_uid=1001,pw_name=account,pw_shell='/bin/bash')), mock.patch.object(owner.os,'getxattr',return_value=json.dumps(floor).encode()), mock.patch.object(owner,'ssh_peer',return_value=(('127.0.0.1',22),('127.0.0.2',42000))), mock.patch.object(owner.subprocess,'run',side_effect=settings):
            return owner.native_admission(argv, fergus=fergus, replacement=replacement, org_actions=org_actions,
                                          sure_setup=sure_args is not None and argv[0] != "runner-first-approval",
                                          first_approval=argv[0] == "runner-first-approval")

    def test_reef_account_is_observed_not_inherited(self):
        for account in ("fixture", "samuel"):
            rows, floor = self.model(split=True)
            args = ["apply", f"tofu/customers@box-{REEF_BOX}", SHA]
            for pid in (10, 11):
                rows[pid]["argv"] = ["sudo", "-n", "platform-tofu", *args]
            for pid in (13, 14):
                rows[pid]["argv"][0] = rows[pid]["argv"][0].replace("fixture", account)
            if account == "samuel":
                policy = self.base / "policy"
                policy.write_text(policy.read_text().replace('"account": "fixture"', '"account": "samuel"'))
                (self.base / "ordinary-samuel.authorized_keys").write_bytes(
                    (self.base / "ordinary-fixture.authorized_keys").read_bytes())
            with mock.patch.dict(os.environ, SUDO_USER="samuel" if account == "fixture" else "fixture"):
                self.assertEqual(self.admission(rows, floor, reef_user=account), account)
        self.assertFalse(owner.reef_apply(args + ["--other"]))
        self.assertFalse(owner.reef_apply(["apply", "tofu/customers", SHA]))

    def test_reef_staging_requires_the_rechecked_operator(self):
        args = ["apply", f"tofu/customers@box-{REEF_BOX}", SHA]
        trusted = mock.MagicMock(LIBEXEC="/fixture", PATH="/usr/bin")
        def checkout(sha, dest):
            staging = Path(dest, "tofu/customers/reef-move.tf")
            staging.parent.mkdir(parents=True)
            staging.touch()
        trusted.installed_source.return_value.checkout.side_effect = checkout
        child = trusted.start.return_value.__enter__.return_value
        child.run.return_value.returncode = 0
        with (mock.patch.object(owner, "load", return_value=trusted),
              mock.patch.object(owner, "WORK", str(self.base)),
              mock.patch.object(owner.os, "geteuid", return_value=0),
              mock.patch.object(owner, "native_admission", side_effect=["samuel", "fixture", "samuel", "samuel"])):
            with self.assertRaisesRegex(ValueError, "Reef staging requires"):
                owner.main(args)
            child.run.assert_not_called()
            self.assertEqual(owner.main(args), 0)
            self.assertEqual(child.run.call_args.kwargs["env"]["SUDO_USER"], "samuel")

    def test_history_account_comes_from_hardware_lineage(self):
        args = ["apply", "tofu/staff-keycloak", SHA, "--gateway-history-enable"]
        for account in ("fixture", "samuel"):
            rows, floor = self.model(split=True)
            for pid in (10, 11):
                rows[pid]["argv"] = ["sudo", "-n", "platform-tofu", *args]
            for pid in (13, 14):
                rows[pid]["argv"][0] = rows[pid]["argv"][0].replace("fixture", account)
            policy = self.base / "policy"
            policy.write_text(policy.read_text().replace('"account": "fixture"', f'"account": "{account}"'))
            if account == "samuel":
                (self.base / "ordinary-samuel.authorized_keys").write_bytes(
                    (self.base / "ordinary-fixture.authorized_keys").read_bytes())
                with mock.patch.dict(os.environ, SUDO_USER="fixture"):
                    self.assertEqual(self.admission(rows, floor, staff=(account, args)), account)
            else:
                with mock.patch.dict(os.environ, SUDO_USER="samuel"), self.assertRaisesRegex(ValueError, "Staff setup"):
                    self.admission(rows, floor, staff=(account, args))

    def test_history_forwards_only_rechecked_identity(self):
        self.check_staff_pair("--gateway-history-enable", "--gateway-history-remove", "--gateway-history-check")

    def test_console_forwards_only_rechecked_identity(self):
        self.check_staff_pair("--console-2059-enable", "--console-2059-remove")

    def check_staff_pair(self, *selectors):
        base = ["apply", "tofu/staff-keycloak", SHA]
        trusted = mock.MagicMock(LIBEXEC="/fixture", PATH="/usr/bin")
        child = trusted.start.return_value.__enter__.return_value
        child.run.return_value.returncode = 0
        with (mock.patch.object(owner, "load", return_value=trusted),
              mock.patch.object(owner, "WORK", str(self.base)),
              mock.patch.object(owner.os, "geteuid", return_value=0),
              mock.patch.dict(os.environ, SUDO_USER="fixture"),
              mock.patch.object(owner, "native_admission") as check):
            for flag in selectors:
                args = base + [flag]
                self.assertTrue(owner.attended_staff(args))
                for invalid in (base, args + ["extra"], base + [flag + "-other"],
                                ["apply", "tofu/keycloak", SHA, flag], base[:2] + ["bad", flag]):
                    self.assertFalse(owner.attended_staff(invalid))
                child.run.reset_mock()
                check.side_effect = ["samuel", "fixture", "samuel", "samuel"]
                with self.assertRaisesRegex(ValueError, "lost native admission"):
                    owner.main(args)
                child.run.assert_not_called()
                self.assertEqual(owner.main(args), 0)
                self.assertEqual(child.run.call_args.kwargs["env"]["SUDO_USER"], "samuel")
            check.side_effect = [None, None]
            self.assertEqual(owner.main(base), 0)
            self.assertNotIn("SUDO_USER", child.run.call_args.kwargs["env"])

    def test_fleet_account_comes_from_hardware_lineage(self):
        for account in ("fixture", "samuel"):
            rows, floor = self.model(split=True)
            for pid in (10, 11):
                rows[pid]["argv"] = ["sudo", "-n", "platform-tofu", "apply", "tofu/grafana", SHA, "--fleet-retire-snapshot"]
            for pid in (13, 14):
                rows[pid]["argv"][0] = rows[pid]["argv"][0].replace("fixture", account)
            policy = self.base / "policy"
            policy.write_text(policy.read_text().replace('"account": "fixture"', f'"account": "{account}"'))
            if account == "samuel":
                (self.base / "ordinary-samuel.authorized_keys").write_bytes(
                    (self.base / "ordinary-fixture.authorized_keys").read_bytes())
                with mock.patch.dict(os.environ, SUDO_USER="fixture"):
                    self.assertEqual(self.admission(rows, floor, fleet_user=account), account)
            else:
                with mock.patch.dict(os.environ, SUDO_USER="samuel"), self.assertRaisesRegex(ValueError, "fleet snapshot"):
                    self.admission(rows, floor, fleet_user=account)

    def test_hardware_lineage_accepts_only_fixed_setup_operations(self):
        for tool, argv in (("platform-order-setup", ["sure-state-bucket", SHA]),
                           ("platform-order-setup", ["clawrouter-staging-state-bucket", SHA]),
                           ("platform-openbao", ["runner-first-approval", SHA, "a"*64]),
                           ("platform-stack-setup", ["stage-read", "clawrouter-staging", SHA]),
                           ("platform-stack-setup", ["stage-read-end", "clawrouter-staging", SHA]),
                           ("platform-stack-setup", ["stage-pair", "clawrouter-staging", SHA]),
                           ("platform-stack-setup", ["stage-pair-end", "clawrouter-staging", SHA]),
                           ("platform-stack-setup", ["keys", "clawrouter-staging", SHA]),
                           ("platform-stack-setup", ["revoke-staging", "clawrouter-staging", SHA]),
                           ("platform-stack-setup", ["keys", "sure-host", SHA])):
            with self.subTest(tool=tool):
                rows, floor = self.model(split=True)
                for pid in (10, 11):
                    rows[pid]["argv"] = ["sudo", "-n", "/usr/local/sbin/" + tool, *argv]
                for pid in (13, 14):
                    rows[pid]["argv"][0] = rows[pid]["argv"][0].replace("fixture", "samuel")
                policy = self.base / "policy"
                policy.write_text(policy.read_text().replace('"account": "fixture"', '"account": "samuel"'))
                (self.base / "ordinary-samuel.authorized_keys").write_bytes(
                    (self.base / "ordinary-fixture.authorized_keys").read_bytes())
                self.assertEqual(self.admission(rows, floor, sure_args=argv)["boot"], floor["boot"].replace("-", ""))
                with self.assertRaisesRegex(ValueError, "ordinary account"):
                    self.admission(rows, floor, sure_args=argv, sure_user="fixture")
                with self.assertRaisesRegex(ValueError, "fixed Sure setup"):
                    self.admission(rows, floor, sure_args=["keys", "chatwoot-host", SHA])
                rows[10]["argv"][2] = "/usr/local/sbin/platform-tofu"
                with self.assertRaisesRegex(ValueError, "sudo"):
                    self.admission(rows, floor, sure_args=argv)

    def test_replacement_native_role_requires_plain_installed_entrypoint(self):
        import yaml
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.assertIn('platform-role-self', defaults['platform_shelf_plain'])
        self.assertEqual(defaults['platform_sbin_dir'], '/usr/local/sbin')
        tasks = yaml.safe_load((ROLE / 'tasks/shelf.yml').read_text())
        copy_task = next(t['ansible.builtin.copy'] for t in tasks
                         if t['name'] == "Keep the role run's own tools as plain files at their fixed paths")
        self.assertEqual((copy_task['owner'], copy_task['follow']), ('root', False))

        # Materialize both real file shapes in scratch. Only the host path
        # namespace, owner metadata and live SSH/sudo observations are modeled.
        # Native admission and the job context's path/argv binding are real.
        local = self.base / 'usr/local/sbin'
        shelf = self.base / 'opt/platform-tools/releases' / SHA / 'sbin'
        for directory in (local, shelf):
            directory.mkdir(parents=True)
        for directory in (local, shelf):
            for node in (directory, *directory.parents):
                if self.base in node.parents:
                    node.chmod(0o755)
        plain = local / 'platform-role-self'
        copy = shelf / plain.name
        for path in (plain, copy):
            path.write_bytes((ROLE / 'files' / plain.name).read_bytes())
            path.chmod(0o700)
        loader = importlib.machinery.SourceFileLoader('native_context_layout', str(ROLE / 'files/platform-job-context'))
        context = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(context)
        context.LOCAL_ROOTS = (str(local),)
        context.SHELF = re.compile(re.escape(str(shelf)) + r'/[^/]+')
        rows, floor = self.model(split=True)
        keys = self.base / 'ordinary-samuel.authorized_keys'
        (self.base / 'ordinary-fixture.authorized_keys').rename(keys)
        keys.chmod(0o600)
        policy_path = self.base / 'policy'
        policy = json.loads(policy_path.read_text())
        policy['eligible']['1001']['account'] = 'samuel'
        policy_path.write_text(json.dumps(policy))
        for pid in (10, 11):
            rows[pid]['argv'] = ['sudo', '-n', '/usr/local/sbin/platform-role-self', SHA]
        for pid in (13, 14):
            rows[pid]['argv'] = [rows[pid]['argv'][0].replace('fixture', 'samuel')]
        own = rows[os.getpid()]
        python = os.path.realpath('/usr/bin/python3')
        own['argv'] = [python, '-I', str(plain), SHA]
        context.process = lambda pid: rows[pid]
        context.ticks = lambda pid: rows[pid]['ticks']
        realpath = os.path.realpath
        def resolve(path, *args, **kwargs):
            if str(path) == f'/proc/{os.getpid()}/exe':
                return python
            return realpath(path, *args, **kwargs)

        def modeled_stat(stat_call):
            def observed(path, *args, **kw):
                info = stat_call(path, *args, **kw)
                if self.base in (path, *path.parents) or path in self.base.parents:
                    return types.SimpleNamespace(st_uid=0, st_mode=info.st_mode & ~0o022
                                                 if path in self.base.parents else info.st_mode)
                return info
            return observed

        root_file = owner.root_file
        def root_check(path):
            if path == '/usr/local/sbin/platform-role-self':
                return root_file(plain)
            if path == owner.SSH_SESSION:  # Ubuntu 26.04 image may be absent on the test host.
                return Path(path)
            return root_file(path)

        with mock.patch.object(owner, '__file__', str(shelf / 'platform-ordinary-provider')), \
                mock.patch.object(os.path, 'realpath', side_effect=resolve), \
                mock.patch.object(Path, 'stat', modeled_stat(Path.stat)), \
                mock.patch.object(Path, 'lstat', modeled_stat(Path.lstat)):
            def admit():
                return self.admission(rows, floor, replacement_context=context, root_check=root_check)
            self.assertEqual(admit()['boot'], floor['boot'].replace('-', ''))
            # Same bytes from the release shelf do not match the public entrypoint.
            own['argv'][2] = str(copy)
            with self.assertRaisesRegex(ValueError, 'not the installed tool invocation'):
                admit()
            own['argv'][2] = str(plain)
            plain.chmod(0o722)
            with self.assertRaisesRegex(ValueError, 'lost root custody'):
                admit()
            plain.unlink()
            plain.symlink_to(copy)
            with self.assertRaisesRegex(ValueError, 'lost root custody'):
                admit()

    def test_fixed_org_actions_reuses_native_lineage_and_exact_sudo(self):
        for split in (False, True):
            rows, floor = self.model(split=split)
            for pid in (10, 11):
                rows[pid]['argv'] = ['sudo', '-n', '/usr/local/sbin/platform-org-actions-pin', 'clawhub', SHA]
            self.admission(rows, floor, org_actions=True)
            rows[12]['uid'] = (0,) * 4
            with self.assertRaisesRegex(ValueError, 'root'):
                self.admission(rows, floor, org_actions=True)
        hardware_key = 'verify-required sk-ssh-ed25519' + '@' + 'openssh.com AAAA'
        ops = [dict(name='samuel', ssh_public_key=hardware_key),
               dict(name='plain', ssh_public_key='ssh-ed25519 BBBB'),
               dict(name='peer', ssh_public_key=hardware_key)]
        rendered = self.env.get_template('sudoers-operators.j2').render(ansible_managed='fixture',
            inventory_hostname='prod-forge-gateway', platform_operators=ops, platform_mint_scripts=[])
        rules = [row for row in rendered.splitlines() if 'ALL=' in row and 'platform-org-actions-pin' in row]
        self.assertEqual(rules, ['samuel ALL=(root) NOPASSWD: /usr/local/sbin/platform-org-actions-pin ^(clawhub|reconcile) [0-9a-f]{40}$'])
        self.assertNotIn('org-actions-pin', (ROLE/'files/platform-operator-command').read_text())

    def test_fixed_fergus_sibling_reuses_entire_native_hardware_lineage(self):
        for split in (False, True):
            rows,floor=self.model(split=split)
            for pid in (10,11):
                rows[pid]['argv']=['sudo','-n','/usr/local/sbin/platform-fergus-release-token','place',SHA]
            self.admission(rows,floor,fergus=True)
            rows[12]['uid']=(0,)*4
            with self.assertRaisesRegex(ValueError,'root'):
                self.admission(rows,floor,fergus=True)

    def test_model_positive_and_root_plain_mixed_cert_nested_su_negative(self):
        rows,floor=self.model(); self.admission(rows,floor)
        self.admission(rows,floor,during=lambda:rows[15].update(argv=['sshd: /usr/sbin/sshd -D [listener] 1 of 10-100 startups']))
        mutations=[('root',lambda r:r[12].update(uid=(0,)*4),'root'),('plain',lambda r:r[12].update(uid=(1002,)*4),'eligible'),('mixed',lambda r:r[12].update(uid=(1003,)*4),'eligible'),('nested-root',lambda r:r[11].update(exe='/usr/bin/python3',uid=(0,)*4),'root'),('su',lambda r:r[13].update(exe='/usr/bin/su'),'bounded'),('other-command',lambda r:r[10]['argv'].__setitem__(-2,'tofu/other'),'original command'),('unset-audit',lambda r:r[10].update(login=4294967295),'audit lineage'),('foreign-ruid',lambda r:r[11].update(uid=(1002,0,0,0)),'real UID'),('rogue-sshd',lambda r:r[15].update(pid=16),'managed SSH service'),('alternate-config',lambda r:r[15].update(argv=['sshd: /usr/sbin/sshd -D -f /tmp/rogue [listener]']),'listener shape')]
        for label,change,diagnostic in mutations:
            with self.subTest(label=label):
                rows,floor=self.model();change(rows)
                if label in ('plain','mixed'): rows[11]['uid']=(rows[12]['uid'][0],0,0,0)
                with self.assertRaisesRegex(ValueError,diagnostic): self.admission(rows,floor)
        rows,floor=self.model();p=self.base/'policy';data=json.loads(p.read_text());data['eligible']['1001']['account']='arc-operator';p.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,'eligible'):self.admission(rows,floor)
        rows,floor=self.model();floor['ticks']=10000000000
        with self.assertRaisesRegex(ValueError,'predates'):self.admission(rows,floor)

    def test_ubuntu2604_split_source_fixture_positive_and_listener_counter(self):
        # Source-qualified ABI model, not a real login/installed-root positive.
        rows,floor=self.model(split=True);self.admission(rows,floor)
        self.admission(rows,floor,during=lambda:rows[15].update(argv=['sshd: /usr/sbin/sshd -D [listener] 2 of 10-100 startups']))
        rows,floor=self.model(split=True)
        rows[11]['parent']=13;del rows[12] # no intermediate login shell
        self.admission(rows,floor)
        rows,floor=self.model(split=True)
        rows[10]['parent']=12;del rows[11] # classic sudo without PTY monitor
        self.admission(rows,floor)

    def test_ubuntu2604_split_does_not_admit_preauth_mixed_or_arbitrary_images(self):
        mutations=[('preauth-user',13,'exe','/usr/lib/openssh/sshd-auth','bounded'),
                   ('arbitrary-session',13,'exe','/tmp/sshd-session','bounded'),
                   ('other-distro-path',13,'exe','/usr/libexec/sshd-session','bounded'),
                   ('wrong-title',13,'argv',['sshd: fixture@pts/0'],'bounded'),
                   ('root-session',13,'uid',(0,)*4,'bounded'),
                   ('preauth-monitor',14,'exe','/usr/lib/openssh/sshd-auth','monitor shape'),
                   ('mixed-monitor',14,'exe',owner.SSHD,'monitor shape'),
                   ('unprivileged-monitor',14,'uid',(1001,)*4,'monitor shape'),
                   ('wrong-monitor-title',14,'argv',['sshd: fixture [priv]'],'monitor shape'),
                   ('split-listener',15,'exe',owner.SSH_SESSION,'listener shape'),
                   ('rogue-root-listener',15,'pid',16,'managed SSH service'),
                   ('alternate-config',15,'argv',['sshd: /usr/sbin/sshd -D -f /tmp/rogue [listener]'],'listener shape'),
                   ('root-invoker',12,'uid',(0,)*4,'root'),
                   ('unset-audit',10,'login',4294967295,'audit lineage'),
                   ('nested-root',11,'exe','/usr/bin/python3','root')]
        for label,pid,key,value,diagnostic in mutations:
            with self.subTest(label=label):
                rows,floor=self.model(split=True);rows[pid][key]=value
                with self.assertRaisesRegex(ValueError,diagnostic):self.admission(rows,floor)
        for uid in (1002,1003):
            rows,floor=self.model(split=True);rows[12]['uid']=(uid,)*4;rows[11]['uid']=(uid,0,0,0)
            with self.assertRaisesRegex(ValueError,'eligible'):self.admission(rows,floor)
        rows,floor=self.model(split=True)
        p=self.base/'policy';policy=json.loads(p.read_text());policy['eligible']['1001']['account']='arc-operator';p.write_text(json.dumps(policy))
        with self.assertRaisesRegex(ValueError,'eligible'):self.admission(rows,floor)
        rows,floor=self.model(split=True);rows[11]['uid']=(1002,0,0,0)
        with self.assertRaisesRegex(ValueError,'real UID'):self.admission(rows,floor)
        rows,floor=self.model(split=True);floor['ticks']=10000000000
        with self.assertRaisesRegex(ValueError,'predates'):self.admission(rows,floor)

    def test_ubuntu2604_split_custody_and_lifetime_remain_required(self):
        rows,floor=self.model(split=True)
        with self.assertRaisesRegex(ValueError,'root custody'):
            self.admission(rows,floor,custody_failure=owner.SSH_SESSION)
        for pid in (13,14,15):
            with self.subTest(pid=pid):
                rows,floor=self.model(split=True)
                with self.assertRaisesRegex(ValueError,'lineage changed'):
                    self.admission(rows,floor,during=lambda:rows[pid].update(ticks='changed'))

    def test_service_and_parser_failure_are_bounded_refusals(self):
        for tool in ('/usr/bin/systemctl',owner.SSHD):
            for error in (subprocess.CalledProcessError(1,[tool],output='private output',stderr='private stderr'),
                          subprocess.TimeoutExpired([tool],owner.NATIVE_PROBE_TIMEOUT),FileNotFoundError('missing tool')):
                rows,floor=self.model()
                with self.subTest(tool=tool,error=type(error).__name__),self.assertRaisesRegex(ValueError,'failed or timed out') as refusal:
                    self.admission(rows,floor,probe_failure=(tool,error))
                self.assertNotIn('private',str(refusal.exception))

    def test_actual_probe_timeout_terminates_only_the_private_probe(self):
        import time
        start=time.monotonic()
        with self.assertRaisesRegex(ValueError,'failed or timed out'):
            owner.native_probe([sys.executable,'-I','-c','import time;time.sleep(30)'])
        self.assertLess(time.monotonic()-start,4)

    def test_policy_keys_parent_drift_is_refused(self):
        for what in ('parent','keys','policy'):
            rows,floor=self.model()
            def drift():
                if what=='parent': rows[10]['ticks']='changed'
                elif what=='keys':(self.base/'ordinary-fixture.authorized_keys').write_text('changed')
                else:(self.base/'policy').write_text('{"version":99}')
            with self.subTest(what=what),self.assertRaisesRegex(ValueError,'changed'):
                self.admission(rows,floor,during=drift)

    def test_classic_sudo_model_images_are_explicit_not_host_alternatives(self):
        for image in ('/usr/bin/sudo', '/usr/bin/sudo.ws'):
            for split in (False, True):
                with self.subTest(image=image, split=split):
                    rows,floor=self.model(split=split,sudo_image=image)
                    self.admission(rows,floor,sudo_image=image)
                    rows[10]['exe']='/usr/bin/sudo-rs'
                    with self.assertRaisesRegex(ValueError,'native sudo'):
                        self.admission(rows,floor,sudo_image=image)

    def test_system_sudo_exact_classic_alternative_and_unsupported_chain(self):
        import stat
        # Exercise production system_sudo with synthetic filesystem metadata;
        # no host alternatives/sudo installation or command is changed/run.
        for target, first, real, failure in (
                (None,None,'/usr/bin/sudo',None),
                ('/usr/bin/sudo.ws','/etc/alternatives/sudo','/usr/bin/sudo.ws',None),
                ('/usr/bin/sudo-rs','/etc/alternatives/sudo','/usr/bin/sudo-rs','alternative chain'),
                ('/tmp/sudo.ws','/etc/alternatives/sudo','/tmp/sudo.ws','alternative chain'),
                ('/usr/bin/sudo.ws','/tmp/sudo','/usr/bin/sudo.ws','alternative chain'),
                (None,None,'/usr/bin/unknown-sudo','unknown sudo executable')):
            with self.subTest(target=target,first=first,real=real):
                links={} if target is None else {owner.SUDO:first,'/etc/alternatives/sudo':target}
                def info(path):
                    return types.SimpleNamespace(st_uid=0,st_mode=(stat.S_IFLNK|0o777) if str(path) in links else (stat.S_IFDIR|0o755))
                with mock.patch.object(Path,'is_symlink',lambda p:str(p) in links), \
                     mock.patch.object(Path,'lstat',info), \
                     mock.patch.object(owner.os,'readlink',side_effect=lambda p:links[str(p)]), \
                     mock.patch.object(owner.os.path,'realpath',return_value=real), \
                     mock.patch.object(owner,'root_file') as custody:
                    if failure:
                        with self.assertRaisesRegex(ValueError,failure):owner.system_sudo()
                        custody.assert_not_called()
                    else:
                        self.assertEqual(owner.system_sudo(),real)
                        custody.assert_called_once_with(real)
        with mock.patch.object(Path,'is_symlink',return_value=True), \
             mock.patch.object(Path,'lstat',return_value=types.SimpleNamespace(st_uid=1001,st_mode=stat.S_IFLNK|0o777)):
            with self.assertRaisesRegex(ValueError,'root custody'):owner.system_sudo()

    def test_missing_malformed_or_unreadable_kernel_metadata_is_refused(self):
        original=Path.read_text
        for field,error in (('loginuid',FileNotFoundError('private proc detail')),
                            ('sessionid',PermissionError('private proc detail')),
                            ('status',FileNotFoundError('private proc detail'))):
            def read(path,*a,**kw):
                if str(path)==f'/proc/{os.getpid()}/{field}':raise error
                return original(path,*a,**kw)
            with self.subTest(field=field),mock.patch.object(Path,'read_text',read):
                with self.assertRaisesRegex(ValueError,'observation unavailable or changed') as refusal:
                    owner.native_process(os.getpid(),lambda pid:'fixed-start')
                self.assertNotIn('private',str(refusal.exception))
        def malformed(path,*a,**kw):
            if str(path)==f'/proc/{os.getpid()}/loginuid':return 'not-an-audit-id'
            return original(path,*a,**kw)
        with mock.patch.object(Path,'read_text',malformed):
            with self.assertRaisesRegex(ValueError,'observation unavailable or changed'):
                owner.native_process(os.getpid(),lambda pid:'fixed-start')
        with mock.patch.object(owner.os,'readlink',side_effect=FileNotFoundError('missing namespace')):
            with self.assertRaisesRegex(ValueError,'observation unavailable or changed'):
                owner.native_process(os.getpid(),lambda pid:'fixed-start')
        with self.assertRaisesRegex(ValueError,'observation unavailable or changed'):
            owner.native_process(os.getpid(),lambda pid:None)

    def test_actual_proc_shared_tcp_socket_is_not_a_claimed_ssh_environment(self):
        listener=socket.socket(); listener.bind(("127.0.0.1",0)); listener.listen(2)
        client=socket.create_connection(listener.getsockname()); accepted,_=listener.accept()
        self.addCleanup(listener.close); self.addCleanup(client.close); self.addCleanup(accepted.close)
        child=subprocess.Popen([sys.executable,"-I","-c","import time;time.sleep(60)"],pass_fds=(accepted.fileno(),))
        try:
            local,remote=owner.ssh_peer({"pid":os.getpid()},{"pid":child.pid})
            self.assertEqual(local,accepted.getsockname()); self.assertEqual(remote,accepted.getpeername())
        finally:
            child.terminate();child.wait(timeout=5)
        other_client=socket.create_connection(listener.getsockname());other,_=listener.accept()
        self.addCleanup(other_client.close);self.addCleanup(other.close)
        child=subprocess.Popen([sys.executable,"-I","-c","import time;time.sleep(60)"],pass_fds=(accepted.fileno(),other.fileno()))
        try:
            with self.assertRaisesRegex(ValueError,"socket shape"):
                owner.ssh_peer({"pid":os.getpid()},{"pid":child.pid})
        finally:child.terminate();child.wait(timeout=5)

    def test_actual_proc_direct_and_nested_copied_environment_is_not_native_sudo(self):
        script=self.base/'negative.py'
        script.write_text(f'''import importlib.machinery,importlib.util,sys
loader=importlib.machinery.SourceFileLoader("native",{str(ROLE/'files/platform-ordinary-provider')!r})
n=importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name,loader));loader.exec_module(n)
loader=importlib.machinery.SourceFileLoader("proc",{str(ROLE/'files/platform-job-context')!r})
p=importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name,loader));loader.exec_module(p)
try:n.sudo_command(n.native_process(__import__('os').getppid(),p.ticks),"platform-tofu",["apply","tofu/console",{SHA!r}])
except ValueError as e: print(str(e));sys.exit(5)
sys.exit(99)
''')
        env=dict(os.environ,SUDO_USER='fixture',SUDO_UID='1001',SSH_CONNECTION='forged',SSH_TTY='/dev/pts/1')
        for nested in (False,True):
            cmd=[sys.executable,'-I',str(script)]
            if nested:cmd=[sys.executable,'-I','-c','import subprocess,sys;sys.exit(subprocess.run(sys.argv[1:]).returncode)',*cmd]
            result=subprocess.run(cmd,capture_output=True,text=True,env=env)
            self.assertEqual(result.returncode,5,result.stderr)
            # Missing proc audit files and an unqualified runner sudo alternative
            # refuse admission before the process lineage can be checked.
            self.assertIn(result.stdout.strip(), (
                'ordinary owner requires its native sudo admission',
                'native process observation unavailable or changed',
                'unknown sudo alternative chain; native qualification required'))
            self.assertNotIn('Traceback', result.stderr)


if __name__=='__main__':unittest.main()
