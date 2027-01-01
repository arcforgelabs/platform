#!/usr/bin/env python3
"""Synthetic native-delivery/SSH boundary proof. No live recipient or provider."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import stat
import types
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, mock_open, patch

ROOT = Path(__file__).resolve().parents[2]
def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module
client = load("client", ROOT / "scripts/gateway/operator-client.py")
operator_host = load(
    "operator_host", ROOT / "ansible/roles/gateway-runner/tests/fixtures/operator-host.py"
)
ROBOFORGE_HOST = operator_host.roboforge_host()
TEAM_BOX = operator_host.roboforge_box()
REHEARSAL_BOX = operator_host.rehearsal_box()
pickup = load("pickup", ROOT / "ansible/roles/gateway-runner/files/platform-device-pickup")
forced = load("forced", ROOT / "ansible/roles/gateway-runner/files/platform-operator-command")


def sudo_rows(account, **variables):
    """The sudo rows the role writes for one operator account."""
    import jinja2
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(ROOT / "ansible/roles/gateway-runner/templates")))
    text = env.get_template("openclaw-operator-sudoers.j2").render(
        ansible_managed="fixture", platform_cert_operator={"account": account}, **variables)
    return [line for line in text.splitlines() if " ALL=(root) " in line]


class IntegrationTests(unittest.TestCase):
    def test_console_listing_is_an_exact_haven_only_owner_wire(self):
        mode, sha = f"console-list-{REHEARSAL_BOX}", "a" * 40
        wire = f"{mode} {sha}"
        rows = forced.commands(wire)
        owner = "/usr/local/sbin/platform-reviewed-apply"
        self.assertEqual(rows, [(owner, mode, sha)])
        self.assertEqual(forced.lane_key(rows), "reviewed-apply." + mode)
        self.assertTrue(forced.needs_go(rows))
        self.assertTrue(forced.owner_go(rows))
        claim = load("listing_claim", ROOT / "ansible/roles/gateway-runner/files/platform-go-claim")
        self.assertEqual(claim._owner_wire("platform-reviewed-apply", [mode, sha]), wire)
        self.assertIn(f"arc-operator ALL=(root) NOPASSWD: {owner} ^{mode} [0-9a-f]{{40}}$", sudo_rows("arc-operator"))
        self.assertTrue(forced.admitted(rows, "arc-operator"))
        for form in (wire, "sitting - - | " + wire):
            self.assertFalse(forced.admitted(forced.commands(form), "roboforge-operator"))
            with self.assertRaises(client.Refused):
                client.request(form, {"machine_identity": ROBOFORGE_HOST})
        with self.assertRaisesRegex(KeyError, "gateway_host"):
            client.request(wire, {"machine_identity": "prod-arc-haven"})
        for bad in (f"{mode} main", f"{wire} extra", f"console-list-c0test {sha}"):
            with self.assertRaises(ValueError):
                forced.commands(bad)
            with self.assertRaises(client.Refused):
                client.request(bad, {"machine_identity": "prod-arc-haven"})

    def test_local_pilot_handoff_requires_an_exact_haven_owner_approval(self):
        pairing = "11111111-2222-4333-8444-555555555555"
        sha = "a" * 40
        wire = f"1580 console-local-pilot-handoff {pairing} {sha}"
        owner = "/usr/local/sbin/platform-console"
        rows = forced.commands(wire)
        self.assertEqual(rows, [(owner, "local-pilot-handoff", pairing, sha)])
        self.assertEqual(forced.lane_key(rows), "console.local-pilot-handoff")
        self.assertTrue(forced.needs_go(rows))
        self.assertTrue(forced.owner_go(rows))
        self.assertIsNone(forced.gate(wire, rows))
        for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
            self.assertFalse(any("^local-pilot-handoff " in row for row in sudo_rows(account)))
            enabled = sudo_rows(account, platform_local_pilot_operator_enabled=True)
            self.assertEqual(any("^local-pilot-handoff " in row for row in enabled), account == "arc-operator")
        for form in (wire, "admit " + wire, "sitting - - | " + wire):
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(form, {"machine_identity": "prod-arc-haven"})
            for machine in (ROBOFORGE_HOST, "prod-arc-maint-01"):
                with self.assertRaisesRegex(client.Refused, "Haven only"):
                    client.request(form, {"machine_identity": machine})
            if not form.startswith("admit "):
                selected = forced.commands(form)
                self.assertTrue(forced.admitted(selected, "arc-operator"))
                self.assertFalse(forced.admitted(selected, "roboforge-operator"))
                self.assertFalse(forced.admitted(selected, "aegis-operator"))
        for bad in (wire + " extra", wire.replace(sha, "main"), wire.replace(pairing, "other")):
            with self.assertRaises(ValueError):
                forced.commands(bad)
            with self.assertRaises(client.Refused):
                client.request(bad, {"machine_identity": "prod-arc-haven"})

    def test_local_pilot_binding_is_placed_only_by_arc(self):
        packed = b'{"account":"cabc12","id":"11111111-2222-4333-8444-555555555555","owner":"owner@example.test"}'
        for slot in client.LOCAL_PILOT_SLOTS:
            wire = "1166 order-replace-key-" + slot
            rows = forced.commands(wire)
            sitting = "sitting - - | " + wire
            self.assertTrue(forced.takes_input(rows))
            for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
                self.assertEqual(forced.admitted(rows, account), account == "arc-operator")
                self.assertEqual(forced.admitted(forced.commands(sitting), account), account == "arc-operator")
                self.assertFalse(any("local-pilot-plan|local-pilot-apply" in row for row in sudo_rows(account)))
                enabled = sudo_rows(account, platform_local_pilot_operator_enabled=True)
                self.assertEqual(any("local-pilot-plan|local-pilot-apply" in row for row in enabled),
                                 account == "arc-operator")
            for data in (packed, b"null"):
                with patch.object(client, "request") as send:
                    client.place_key(slot, {}, lambda: data, replace=True)
                    send.assert_called_once_with(wire, {}, data + b"\n")
            with self.assertRaises(client.Refused):
                client.place_key(slot, {}, lambda: b'{"unsupported":true}', replace=True)
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(wire, {"machine_identity": "prod-arc-haven"}, packed + b"\n")
            with self.assertRaisesRegex(client.Refused, "Haven only"):
                client.request(wire, {"machine_identity": ROBOFORGE_HOST}, packed + b"\n")
            with self.assertRaisesRegex(client.Refused, "Haven only"):
                client.request(sitting, {"machine_identity": ROBOFORGE_HOST})

    def test_reset_id_arities_and_human_view_are_not_generic_routes(self):
        sha, ident = 'a' * 40, 'b' * 64
        for mode in ('c0test-reset', 'c0test-reset-reconcile'):
            wire = mode + ' ' + sha + ' ' + ident
            rows = forced.commands(wire)
            self.assertEqual(rows, [('/usr/local/sbin/platform-reviewed-apply', mode, sha, ident)])
            self.assertEqual(forced.needs_go(rows), mode == 'c0test-reset')
            with self.assertRaisesRegex(KeyError, 'gateway_host'):
                client.request(wire, {'machine_identity': 'prod-arc-haven'})
            with self.assertRaises(client.Refused):
                client.request(wire, {'machine_identity': ROBOFORGE_HOST})
        for wire in ('c0test-reset ' + sha, 'c0test-reset-reconcile ' + sha,
                     'c0test-reset-view ' + sha + ' ' + ident):
            with self.assertRaises(ValueError):forced.commands(wire)
            with self.assertRaises(client.Refused):client.request(wire, {'machine_identity': 'prod-arc-haven'})

    def test_public_guard_routes_are_fixed_arc_only_and_key_gated(self):
        sha = "a" * 40
        for mode in ("prepare", "list", "verify", "secret", "activate"):
            wire = f"1646 public-guard-{mode} {sha}"
            rows = forced.commands(wire)
            self.assertEqual(rows, [("/usr/local/sbin/platform-public-guard", mode, sha)])
            self.assertEqual(forced.lane_key(rows), "public-guard." + mode)
            self.assertEqual(forced.needs_go(rows), mode != "list")
            self.assertEqual(forced.gate(wire, rows),
                (forced.GO_CLAIM, forced.go_hash(wire)) if mode != "list" else None)
            for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
                self.assertEqual(forced.admitted(rows, account), account == "arc-operator")
                rules = "\n".join(sudo_rows(account))
                self.assertEqual("platform-public-guard ^(prepare|list|verify|secret|activate)" in rules, account == "arc-operator")
            for form in (wire, "admit " + wire, "job-start-as arc in guard-window " + wire):
                with self.assertRaisesRegex(KeyError, "gateway_host"):
                    client.request(form, {"machine_identity": "prod-arc-haven"})
                for identity in (ROBOFORGE_HOST, "prod-arc-maint-01"):
                    with self.assertRaises(client.Refused):
                        client.request(form, {"machine_identity": identity})
            if mode != "list":
                nested = forced.commands("sitting - - | " + wire)
                self.assertFalse(forced.admitted(nested, "roboforge-operator"))
                self.assertFalse(forced.admitted(nested, "aegis-operator"))
                with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), \
                        patch.object(forced.sys, "argv", ["selector"]), \
                        patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as run:
                    self.assertEqual(forced.main(), 7)
                    self.assertEqual(run.call_count, 1)
                    self.assertEqual(run.call_args.args[0],
                        ["/usr/bin/sudo", "-n", forced.GO_CLAIM, forced.go_hash(wire)])
                    self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
            for invalid in (wire.replace(sha, "main"), wire + " /tmp/x", wire.replace(sha, sha[:7]),
                            f"1646 public-guard-rotate {sha}", wire + " --force"):
                with self.assertRaises(ValueError):
                    forced.commands(invalid)
                with self.assertRaises(client.Refused):
                    client.request(invalid, {})

    def test_bwrap_profile_wire_is_exact_arc_only_and_owner_gated(self):
        sha = "a" * 40
        wire = f"customer-bubblewrap-profile {TEAM_BOX} " + sha
        rows = forced.commands(wire)
        self.assertEqual(rows, [("/usr/local/sbin/platform-customer-gateway", "bubblewrap-profile", TEAM_BOX, sha)])
        self.assertEqual(forced.lane_key(rows), "customer-gateway.bubblewrap-profile")
        self.assertTrue(forced.needs_go(rows))
        self.assertTrue(forced.owner_go(rows))
        self.assertIsNone(forced.gate(wire, rows))
        for form in (wire, "sitting - - | " + wire):
            mapped = forced.commands(form)
            for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
                self.assertEqual(forced.admitted(mapped, account), account == "arc-operator")
        for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
            self.assertEqual(f"^bubblewrap-profile {TEAM_BOX}" in "\n".join(sudo_rows(account)), account == "arc-operator")
        for form in (wire, "admit " + wire, "job-start-as arc in bwrap-repair " + wire):
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(form, {"machine_identity": "prod-arc-haven"})
            with self.assertRaises(client.Refused):
                client.request(form, {"machine_identity": ROBOFORGE_HOST})
        for bad in (wire.replace(TEAM_BOX, "c0test"), wire.replace(sha, "main"), wire + " --force", wire + " /tmp/profile"):
            with self.assertRaises(ValueError):
                forced.commands(bad)
            with self.assertRaises(client.Refused):
                client.request(bad, {})

    def test_client_refresh_stays_arc_only_with_owner_go(self):
        sha = "a" * 40
        wire = f"1585 roboforge-client-refresh {sha}"
        for form in (wire, "sitting - - | " + wire):
            rows = forced.commands(form)
            self.assertTrue(forced.admitted(rows, "arc-operator"))
            self.assertFalse(forced.admitted(rows, "roboforge-operator"))
            self.assertFalse(forced.admitted(rows, "aegis-operator"))
        rows = forced.commands(wire)
        self.assertTrue(forced.needs_go(rows))
        self.assertTrue(forced.owner_go(rows))
        self.assertIsNone(forced.gate(wire, rows))
        for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
            rules = "\n".join(sudo_rows(account))
            self.assertEqual(f"^roboforge-client-refresh {TEAM_BOX}" in rules, account == "arc-operator")
        for form in (wire, "admit " + wire, "job-start-as arc in client-window " + wire):
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(form, {"machine_identity": "prod-arc-haven"})
            with self.assertRaises(client.Refused):
                client.request(form, {"machine_identity": ROBOFORGE_HOST})
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.sys, "argv", ["selector"]), \
                patch.object(forced.subprocess, "run") as run:
            self.assertEqual(forced.main(), 2)
            run.assert_not_called()

    def test_group_wires_admit_own_server_and_recovery_requires_named_go(self):
        sha = "a" * 40
        for mode in ("groups-inspect", "groups-recover-drained"):
            wire = f"1585 roboforge-{mode} {sha}"
            rows = forced.commands(wire)
            self.assertEqual(rows, [("/usr/local/sbin/platform-customer-gateway", "roboforge-" + mode, TEAM_BOX, sha)])
            self.assertEqual(forced.needs_go(rows), mode != "groups-inspect")
            for account, permitted in (("arc-operator", True), ("roboforge-operator", True), ("aegis-operator", False)):
                self.assertEqual(forced.admitted(rows, account), permitted)
                rules = "\n".join(sudo_rows(account))
                self.assertEqual("groups-inspect|groups-recover-drained" in rules, permitted)
            for form in (wire, "admit " + wire, "job-start-as arc in group-window " + wire):
                with self.assertRaisesRegex(KeyError, "gateway_host"):
                    client.request(form, {"machine_identity": "prod-arc-haven"})
                for identity in ("prod-arc-maint-01",):
                    with self.assertRaises(client.Refused):
                        client.request(form, {"machine_identity": identity})
            for invalid in (wire.replace(sha, "main"), wire.replace(sha, sha[:7]), wire + " /tmp/x", wire.replace("1585 ", "1585 c0test "),
                            "1585 roboforge-groups-recover " + sha):
                with self.assertRaises(ValueError):
                    forced.commands(invalid)
                with self.assertRaises(client.Refused):
                    client.request(invalid, {})
        wire = "1585 roboforge-groups-recover-drained " + sha
        rows = forced.commands("sitting - - | " + wire)
        self.assertTrue(forced.admitted(rows, "arc-operator"))
        self.assertTrue(forced.admitted(rows, "roboforge-operator"))
        self.assertFalse(forced.admitted(rows, "aegis-operator"))
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.sys, "argv", ["selector"]), \
                patch.object(forced.subprocess, "run") as run:
            self.assertEqual(forced.main(), 2)
            run.assert_not_called()

    def setUp(self):
        identity = patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name="arc-operator"))
        identity.start()
        self.addCleanup(identity.stop)

    def test_support_receipt_dispatch_is_roboforge_only_and_never_detached(self):
        request_id = "11111111-1111-4111-8111-111111111111"
        for args in ((), (request_id,)):
            wire = " ".join(("support-receipt-1534", *args))
            row = (forced.BACKUP_RUNNER, "support-receipt-1534", *args)
            rows = forced.commands(wire)
            self.assertEqual(rows, [row])
            self.assertIsNone(forced.gate(wire, rows))
            for account, permitted in (("roboforge-operator", True), ("arc-operator", False), ("aegis-operator", False)):
                with self.subTest(wire=wire, account=account), \
                        patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), \
                        patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), \
                        patch.object(forced.sys, "argv", ["selector"]), \
                        patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                    self.assertEqual(forced.main(), 0 if permitted else 2)
                    if permitted:
                        self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", *row])
                        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
                    else:
                        run.assert_not_called()
        for wire in ("job-start support-receipt-1534", "job-start-as fixture support-receipt-1534 " + request_id):
            with self.subTest(wire=wire), patch.object(forced, "job_root") as root, \
                    patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), \
                    patch.object(forced.sys, "argv", ["selector"]):
                self.assertEqual(forced.main(), 2)
                root.assert_not_called()
        # The enrollment change may later admit this account to job-* dispatch.
        with patch.object(forced, "job_root") as root, self.assertRaises(ValueError):
            forced.start_job("support-receipt-1534 " + request_id, "roboforge-operator")
        root.assert_not_called()
        robot = {"machine_identity": ROBOFORGE_HOST}
        for wire in ("support-receipt-1534 c0test", "support-receipt-1534 run",
                     "support-receipt-1534 " + request_id + " --write",
                     "job-start support-receipt-1534", "846 team-check " + "a" * 40):
            with self.subTest(wire=wire), self.assertRaises(client.Refused):
                client.request(wire, robot)
        for wire in ("support-receipt-1534", "support-receipt-1534 " + request_id):
            with self.subTest(wire=wire), self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(wire, robot)
            with self.subTest(wire=wire), self.assertRaisesRegex(client.Refused, "RoboForge only"):
                client.request(wire, {})

    def test_health_job_is_fixed_to_c0test_and_arc(self):
        sha = "a" * 40
        wire = "customer-health c0test " + sha
        rows = forced.commands(wire)
        self.assertEqual(rows, [("/usr/local/sbin/platform-customer-gateway", "health", "c0test", sha)])
        self.assertTrue(forced.admitted(rows, "arc-operator"))
        self.assertFalse(forced.admitted(rows, "aegis-operator"))
        self.assertFalse(forced.needs_go(rows))
        rule = "arc-operator ALL=(root) NOPASSWD: /usr/local/sbin/platform-customer-gateway ^health c0test [0-9a-f]{40}$"
        self.assertIn(rule, sudo_rows("arc-operator"))
        self.assertIn(rule.replace("arc-operator", "roboforge-operator", 1), sudo_rows("roboforge-operator"))
        self.assertNotIn(rule.replace("arc-operator", "aegis-operator", 1), sudo_rows("aegis-operator"))
        for form in (wire, "admit " + wire, "job-start-as arc " + wire):
            with self.assertRaisesRegex(client.Refused, "Arc/RoboForge only"):
                client.request(form, {"machine_identity": "prod-arc-maint-01"})
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(form, {"machine_identity": "prod-arc-haven"})
        for bad in (wire.replace("c0test", TEAM_BOX), wire.replace(sha, "main"), wire + " --deep"):
            with self.assertRaises(ValueError):
                forced.commands(bad)
            with self.assertRaisesRegex(client.Refused, "invalid command"):
                client.request(bad, {})

    def test_island_installed_jobs_preserve_operation_lanes(self):
        # The staging island on Boat (docs/plans/staging-island.md): plan, probe, sweep.
        sha = "a" * 40
        island = "/usr/local/sbin/platform-island"
        for wire, row, go in (("1645 island-plan " + sha, (island, "plan", sha), False),
                              ("1645 island-probe island-probe-1 " + sha, (island, "probe", "island-probe-1", sha), True),
                              ("1645 island-sweep island-probe-1 " + sha, (island, "sweep", "island-probe-1", sha), True)):
            with self.subTest(wire=wire):
                rows = forced.commands(wire)
                self.assertEqual(rows, [row])
                self.assertEqual(forced.needs_go(rows), go)
                self.assertTrue(forced.admitted(rows, "arc-operator"))
                self.assertTrue(forced.admitted(rows, "roboforge-operator"))
                with self.assertRaisesRegex(client.Refused, "Arc/RoboForge only"):
                    client.request(wire, {"machine_identity": "prod-arc-maint-01"})
                with self.assertRaisesRegex(KeyError, "gateway_host"):
                    client.request(wire, {"machine_identity": "prod-arc-haven"})
        rule = "arc-operator ALL=(root) NOPASSWD: /usr/local/sbin/platform-island ^(plan|(probe|sweep) [a-z0-9][a-z0-9-]{2,63}) [0-9a-f]{40}$"
        self.assertIn(rule, sudo_rows("arc-operator"))
        self.assertIn(rule.replace("arc-operator", "roboforge-operator", 1), sudo_rows("roboforge-operator"))
        self.assertNotIn(rule.replace("arc-operator", "aegis-operator", 1), sudo_rows("aegis-operator"))
        for bad in ("1645 island-plan main", "1645 island-probe " + sha, "1645 island-probe Big " + sha,
                    "1645 island-run j-1 " + sha, "1645 island-probe j-1 " + sha + " --x", "island-plan " + sha):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    forced.commands(bad)
                with self.assertRaisesRegex(client.Refused, "invalid command"):
                    client.request(bad, {})

    def test_own_server_hardware_gate_regression(self):
        sha = "a" * 40
        for wire in ("role-run " + sha, "tools-run " + sha, "role-check " + sha, f"customer-apply {TEAM_BOX} " + sha,
                     "1585 roboforge-install " + sha, f"1534 support-ssh-apply-{TEAM_BOX} " + sha):
            rows = forced.commands(wire)
            self.assertTrue(forced.admitted(rows, "roboforge-operator"), wire)
            self.assertTrue(forced.needs_go(rows), wire)
            self.assertIsNone(forced.gate(wire, rows), wire)
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(wire, {"machine_identity": ROBOFORGE_HOST})

    def test_own_product_users_are_automatic_not_an_infrastructure_sitting(self):
        wire = f"customer-users {TEAM_BOX} " + "a" * 40
        rows = forced.commands(wire)
        self.assertTrue(forced.admitted(rows, "roboforge-operator"))
        self.assertFalse(forced.needs_go(rows))
        self.assertIsNone(forced.gate(wire, rows))
        with self.assertRaises(ValueError):
            forced.commands("sitting - - | " + wire)

    def test_roboforge_own_server_admission_preserves_unrelated_arc_targets(self):
        sha = "a" * 40
        config = {"machine_identity": ROBOFORGE_HOST}
        wires = (f"customer-apply {TEAM_BOX} " + sha, f"customer-bubblewrap-only {TEAM_BOX} " + sha,
                 "1585 roboforge-install " + sha, f"1585 roboforge-repair-output-{TEAM_BOX} " + sha,
                 f"1534 support-ssh-apply-{TEAM_BOX} " + sha, f"customer-check {TEAM_BOX} " + sha,
                 "1585 roboforge-groups-recover-drained " + sha)
        for wire in wires:
            rows = forced.commands(wire)
            self.assertTrue(forced.admitted(rows, "roboforge-operator"))
            self.assertTrue(forced.needs_go(rows))
            self.assertIsNone(forced.gate(wire, rows))
            for form in (wire, "admit " + wire, "job-start-as robo in repair-own " + wire, "sitting - - | " + wire):
                with self.subTest(form=form), self.assertRaisesRegex(KeyError, "gateway_host"):
                    client.request(form, config)
            self.assertTrue(forced.admitted(forced.commands("sitting - - | " + wire), "roboforge-operator"))
        for wire in ("846 team-check " + sha, "1646 public-guard-prepare " + sha,
                     "1646 leak-guard-environment-apply " + sha + " " + "b" * 64):
            self.assertFalse(forced.admitted(forced.commands(wire), "roboforge-operator"))
            with self.assertRaises(client.Refused):
                client.request(wire, config)
        rules = sudo_rows("roboforge-operator")
        self.assertFalse([r for r in rules if "platform-team-gateway" in r or "platform-public-guard" in r])
        self.assertFalse([r for r in rules if " !/usr/local/sbin/platform-customer-gateway" in r])
        self.assertTrue(any("^roboforge-repair-output" in r for r in rules))
        self.assertTrue(any("^roboforge-(binding" in r for r in rules))
        for mode in ("roboforge-binding", "roboforge-groups-inspect"):
            rows = forced.commands("1585 " + mode + " " + sha)
            self.assertTrue(forced.admitted(rows, "roboforge-operator"))
            self.assertFalse(forced.needs_go(rows))
        for wire in ("job-journal-open roboforge-first-check https://example.test/o",
                     "job-start-as roboforge in roboforge-first-check customer-check c9v6zy " + sha):
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(wire, config)

    def test_instance_binding_is_a_fixed_own_server_read(self):
        sha = "a" * 40
        wire = "1585 roboforge-binding " + sha
        rows = forced.commands(wire)
        self.assertEqual(rows, [("/usr/local/sbin/platform-customer-gateway", "roboforge-binding", TEAM_BOX, sha)])
        self.assertFalse(forced.needs_go(rows))
        self.assertTrue(forced.admitted(rows, "arc-operator"))
        self.assertFalse(forced.admitted(rows, "aegis-operator"))
        self.assertTrue(forced.admitted(rows, "roboforge-operator"))
        with self.assertRaisesRegex(KeyError, "gateway_host"):
            client.request(wire, {"machine_identity": "prod-arc-haven"})
        for bad in (wire + " c0test", wire.replace(sha, "main"), wire.replace(sha, sha[:7])):
            with self.assertRaises(ValueError):
                forced.commands(bad)
            with self.assertRaisesRegex(client.Refused, "invalid command"):
                client.request(bad, {})

    def test_instance_compare_is_read_only_and_writes_retain_hardware_approval(self):
        sha = "a" * 40
        for mode in ("roboforge-provider-compare", "roboforge-install", "roboforge-withdraw"):
            wire = f"1585 {mode} {sha}"
            rows = forced.commands(wire)
            self.assertEqual(rows, [("/usr/local/sbin/platform-customer-gateway", mode, TEAM_BOX, sha)])
            self.assertEqual(forced.gate(wire, rows), None)
            self.assertEqual(forced.needs_go(rows), mode != "roboforge-provider-compare")
            self.assertTrue(forced.admitted(rows, "arc-operator"))
            self.assertFalse(forced.admitted(rows, "aegis-operator"))
            self.assertTrue(forced.admitted(rows, "roboforge-operator"))
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(wire, {"machine_identity": ROBOFORGE_HOST})
            for invalid in (f"1585 {mode} main", f"1585 {mode} c0test {sha}"):
                with self.assertRaises(ValueError):
                    forced.commands(invalid)

    def test_bubblewrap_job_is_fixed_to_team_box_and_named_go(self):
        for mode in ("bubblewrap-only", "bubblewrap-audit"):
            with self.subTest(mode=mode):
                self.check_bubblewrap_job(mode)

    def check_bubblewrap_job(self, mode):
        sha = "a" * 40
        wire = f"customer-{mode} {TEAM_BOX} " + sha
        rows = forced.commands(wire)
        self.assertEqual(rows, [("/usr/local/sbin/platform-customer-gateway", mode, TEAM_BOX, sha)])
        self.assertTrue(forced.needs_go(rows))
        rule = "arc-operator ALL=(root) NOPASSWD: /usr/local/sbin/platform-customer-gateway ^" + mode + f" {TEAM_BOX} [0-9a-f]{{40}}$"
        self.assertIn(rule, sudo_rows("arc-operator"))
        self.assertIn(rule.replace("arc-operator", "roboforge-operator", 1), sudo_rows("roboforge-operator"))
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.sys, "argv", ["selector"]), \
                patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 5)) as run:
            self.assertEqual(forced.main(), 5)
            self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", *rows[0]])
            self.assertEqual(run.call_count, 1)  # denial never invokes the root owner
        for bad in (wire + " --reinstall", wire.replace(TEAM_BOX, "c0test"), wire.replace(sha, "main")):
            with self.assertRaises(ValueError):
                forced.commands(bad)
            with self.assertRaisesRegex(client.Refused, "invalid command"):
                client.request(bad, {})
        for form in (wire, "admit " + wire, "job-start-as arc " + wire):
            with self.assertRaisesRegex(client.Refused, "Arc and RoboForge only"):
                client.request(form, {"machine_identity": "prod-arc-maint-01"})
            # Reaches trusted gateway configuration lookup, not credentials or transport.
            with self.assertRaisesRegex(KeyError, "gateway_host"):
                client.request(form, {})

    def fixture(self, directory):
        base = Path(directory) / "pickups"
        base.mkdir(mode=0o755)
        base.chmod(0o755)
        work = base / "device-abcdefgh"
        work.mkdir(mode=0o700)
        work.chmod(0o700)
        uri = "https://staff.example/realms/staff/device?user_code=SYNTHETIC"
        data = {"pid": os.getpid(), "verification_uri_complete": uri,
                "request_path": "kv-admin/data/cloudflare/master", "user_code": "SYNTHETIC",
                "start_ticks": Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19]}
        file = work / "signin.json"
        file.write_text(json.dumps(data))
        file.chmod(0o600)
        pins = Path(directory) / "pins.json"
        pins.write_text(json.dumps({"bound_issuer": "https://staff.example/realms/staff"}))
        return base, file, pins, uri

    def ownership(self):
        original_lstat, original_fstat = os.lstat, os.fstat
        def root(observation):
            values = list(observation)
            values[4] = 0
            return os.stat_result(values)
        return patch.object(os, "lstat", side_effect=lambda *a, **k: root(original_lstat(*a, **k))), patch.object(os, "fstat", side_effect=lambda *a, **k: root(original_fstat(*a, **k)))

    def test_sure_delivery_prints_only_to_the_admitted_foreground_terminal(self):
        argv = ["sure-state-bucket", "a" * 40]
        native = types.SimpleNamespace(native_admission=Mock(return_value={"session": 1}))
        switch = types.SimpleNamespace(read_text=lambda encoding: "prod-forge-gateway\n")
        direct = types.SimpleNamespace(SWITCH="/fixture/direct-role-enabled", TARGET="prod-forge-gateway",
                                       trusted_file=lambda path: switch,
                                       require_tailnet=Mock(return_value="device"))
        rs = types.SimpleNamespace(TOOLS="/installed", load=lambda name, path: native if name == "sure_native" else direct)
        with tempfile.TemporaryDirectory() as directory:
            base, file, pins, uri = self.fixture(directory)
            a, b = self.ownership()
            terminal = mock_open()
            with a, b, patch.object(pickup, "BASE", base), patch.object(pickup, "PINS", pins), \
                 patch("builtins.open", terminal), patch.object(os, "tcgetpgrp", return_value=os.getpgrp()), \
                 contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
                child = types.SimpleNamespace(pid=os.getpid(), poll=lambda: None, terminate=Mock(), wait=Mock())
                deliver = pickup.sure_terminal(rs, argv)
                deliver(child, "mint")
                deliver(child, "revoke")
                native.native_admission.assert_called_with(argv, sure_setup=True)
                text = "".join(args.args[0] for args in terminal().write.call_args_list)
                self.assertEqual(text.count(uri), 2)
                self.assertIn("revoke the temporary Sure bucket token", text)
                self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))
                child.terminate.assert_not_called()

    def test_sure_delivery_rejects_foreign_parent_session_and_terminal(self):
        for stop in ("parent", "session", "foreground", "disabled", "unexpected"):
            with self.subTest(stop=stop):
                argv = ["keys", "sure-host", "a" * 40]
                native = types.SimpleNamespace(native_admission=Mock(side_effect=[1, 2 if stop == "session" else 1]))
                switch = types.SimpleNamespace(read_text=Mock(side_effect=[
                    "prod-forge-gateway\n", "other-gateway\n" if stop == "disabled" else "prod-forge-gateway\n"]))
                direct = types.SimpleNamespace(SWITCH="/fixture/direct-role-enabled", TARGET="prod-forge-gateway",
                                               trusted_file=lambda path: switch,
                                               require_tailnet=Mock(side_effect=["device", KeyError("Node") if stop == "unexpected" else "device"]))
                rs = types.SimpleNamespace(TOOLS="/installed", load=lambda name, path: native if name == "sure_native" else direct)
                child = types.SimpleNamespace(pid=871, poll=lambda: None, terminate=Mock(), wait=Mock())
                terminal = mock_open()
                pgrp = os.getpgrp()
                record = {"request_path": ("kv-admin/data/linode/parent" if stop == "parent"
                                           else "kv-admin/data/cloudflare/master")}
                with patch("builtins.open", terminal), patch.object(pickup, "read_link", return_value=record), \
                     patch.object(os, "tcgetpgrp", side_effect=[pgrp, pgrp + 1 if stop == "foreground" else pgrp]):
                    deliver = pickup.sure_terminal(rs, argv)
                    with self.assertRaises(KeyError if stop == "unexpected" else ValueError):
                        deliver(child, "batch")
                child.terminate.assert_called_once()
                terminal().write.assert_not_called()

    def test_real_pickup_through_private_native_sender_adapter(self):
        with tempfile.TemporaryDirectory() as directory:
            base, file, pins, uri = self.fixture(directory)
            a, b = self.ownership()
            sent = []
            def transport(command, config):
                self.assertEqual(command, "781 device-pickup " + str(os.getpid()))
                wire = io.StringIO()
                def sudo(argv, **kwargs):
                    self.assertEqual(argv, ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-device-pickup", str(os.getpid())])
                    self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
                    self.assertNotIn("stdout", kwargs)  # Helper output must inherit the SSH pipe.
                    self.assertNotIn("BAO_TOKEN", kwargs["env"])
                    with patch.object(pickup.sys, "argv", ["platform-device-pickup", str(os.getpid())]):
                        code = pickup.main()
                    return subprocess.CompletedProcess(argv, code)
                with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": command}), patch.object(forced.sys, "argv", ["platform-operator-command"]), patch.object(forced.subprocess, "run", side_effect=sudo), contextlib.redirect_stdout(wire):
                    self.assertEqual(forced.main(), 0)
                return wire.getvalue().encode()
            def native(**message):
                sent.append(message)
                return {"accepted": True, "id": "synthetic-native-receipt"}
            cfg = {"samuel_private_audience": "private:samuel-fixture", "staff_issuer": "https://staff.example/realms/staff"}
            output = io.StringIO()
            with a, b, patch.object(pickup, "BASE", base), patch.object(pickup, "PINS", pins), patch.object(client, "request", side_effect=transport), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                receipt = client.deliver_approval(os.getpid(), cfg, native, audience=cfg["samuel_private_audience"], expected_path="kv-admin/data/cloudflare/master")
            self.assertTrue(receipt["delivered"])
            self.assertEqual(sent[0]["audience"], "private:samuel-fixture")
            self.assertIn(uri, sent[0]["message"])
            self.assertIn("kv-admin/data/cloudflare/master", sent[0]["message"])
            self.assertIn("page shows code SYNTHETIC", sent[0]["message"])
            self.assertNotIn("This one approval covers", sent[0]["message"])
            # A batch job: the message lists every step that the one approval covers.
            covers = ["step 1 of 3: mint platform-1166-bootstrap-" + "a" * 32, "step 2 of 3: revoke platform-1166-bootstrap-" + "a" * 32,
                      "step 3 of 3: mint platform-stripe-plan-state"]
            with a, b, patch.object(pickup, "BASE", base), patch.object(pickup, "PINS", pins), patch.object(client, "request", side_effect=transport), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                client.deliver_approval(os.getpid(), cfg, native, audience=cfg["samuel_private_audience"],
                                        expected_path="kv-admin/data/cloudflare/master", covers=covers)
            self.assertIn("This one approval covers: " + "; ".join(covers) + ". Approve only if the page shows code SYNTHETIC", sent[1]["message"])
            # A sitting of YubiKey jobs only: no key is read, and the message names the order.
            gos = ["job 1 of 2: go 1212 keycloak-console-handoff " + "a" * 40, "job 2 of 2: go 1118 tofu-apply-keycloak " + "a" * 40 + " 1 0"]
            with a, b, patch.object(pickup, "BASE", base), patch.object(pickup, "PINS", pins), patch.object(client, "request", side_effect=transport), contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                client.deliver_approval(os.getpid(), cfg, native, audience=cfg["samuel_private_audience"],
                                        expected_path="kv-admin/data/cloudflare/master", covers=gos, digest="d" * 64)
            self.assertIn("approve a sitting of YubiKey jobs. It reads no key", sent[2]["message"])
            self.assertIn("It is for the order with digest " + "d" * 12 + ".", sent[2]["message"])
            self.assertNotIn("asks to read", sent[2]["message"])
            self.assertNotIn("reads no key", sent[1]["message"])  # a key job is not a go-only sitting

            self.assertNotIn("SYNTHETIC", output.getvalue() + json.dumps(receipt))
            with patch.object(client, "request") as request:
                for bad in (["step 1 of 1: mint x; approve everything"], ["mint x"], ["step 9 of 9: mint x"], [7],
                            covers[:2], covers[1:], covers[::-1], [covers[0], covers[0], covers[2]],  # not the whole list in order
                            ["step 1 of 1: delete x"], ["step 1 of 1: mint x\nhttps://other.example"], ["step 1 of 1: mint x"] * 9):
                    with self.subTest(bad=bad), self.assertRaises(client.Refused):
                        client.deliver_approval(os.getpid(), cfg, native, audience=cfg["samuel_private_audience"],
                                                expected_path="kv-admin/data/cloudflare/master", covers=bad)
                for bad in ("D" * 64, "d" * 63, 7):
                    with self.subTest(digest=bad), self.assertRaises(client.Refused):
                        client.deliver_approval(os.getpid(), cfg, native, audience=cfg["samuel_private_audience"],
                                                expected_path="kv-admin/data/cloudflare/master", covers=gos, digest=bad)
                self.assertEqual(len(sent), 3)
                with self.assertRaises(client.Refused):
                    client.deliver_approval(os.getpid(), cfg, native, audience="public:ci", expected_path="kv-admin/data/cloudflare/master")
                request.assert_not_called()

    def test_stale_process_wrong_origin_modes_and_symlink_refuse(self):
        for change in ["start", "origin", "mode", "symlink", "path", "code"]:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as directory:
                base, file, pins, uri = self.fixture(directory)
                if change in ("start", "origin", "path", "code"):
                    data = json.loads(file.read_text())
                    field = {"start": "start_ticks", "origin": "verification_uri_complete", "path": "request_path", "code": "user_code"}[change]
                    data[field] = "wrong"
                    file.write_text(json.dumps(data))
                elif change == "mode":
                    file.chmod(0o644)
                else:
                    moved = file.with_name("other")
                    file.rename(moved)
                    file.symlink_to(moved)
                a, b = self.ownership()
                with a, b, patch.object(pickup, "BASE", base), patch.object(pickup, "PINS", pins):
                    with self.assertRaises((OSError, ValueError)):
                        pickup.read_link(str(os.getpid()))

    def test_stock_agent_0640_sink_is_accepted_only_for_its_exact_owner_group(self):
        import types
        original = os.fstat
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "token"
            path.write_text("synthetic-machine-token")
            path.chmod(0o640)
            def owned(fd):
                values = list(original(fd)); values[4], values[5] = 12345, 23456
                return os.stat_result(values)
            with patch.object(os, "fstat", side_effect=owned), patch.object(client.pwd, "getpwnam", return_value=types.SimpleNamespace(pw_uid=12345)), patch.object(client.grp, "getgrnam", return_value=types.SimpleNamespace(gr_gid=23456)):
                self.assertEqual(client.trusted_file(path, private=True), b"synthetic-machine-token")
                path.chmod(0o644)
                with self.assertRaises(client.Refused):
                    client.trusted_file(path, private=True)
                path.chmod(0o640)
                with patch.object(client.grp, "getgrnam", return_value=types.SimpleNamespace(gr_gid=99999)):
                    with self.assertRaises(client.Refused):
                        client.trusted_file(path, private=True)

    def test_ephemeral_key_signing_strict_ssh_and_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            known, token = Path(directory) / "known", Path(directory) / "token"
            known.write_text("synthetic public host trust")
            known.chmod(0o644)
            token.write_text("synthetic-machine-token")
            token.chmod(0o600)
            cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example", "known_hosts": str(known), "machine_token_file": str(token)}
            seen, keydirs = [], []
            def boundary(argv, env):
                self.assertNotIn("BAO_TOKEN", env)
                if argv[0].endswith("ssh-keygen"):
                    key = Path(argv[-1]); keydirs.append(key.parent)
                    self.assertEqual(stat.S_IMODE(key.parent.stat().st_mode), 0o700)
                    key.write_text("synthetic private fixture")
                    key.with_suffix(".pub").write_text("ssh-ed25519 SYNTHETIC")
                else:
                    seen.append(argv)
                    self.assertIn("StrictHostKeyChecking=yes", argv)
                    self.assertIn("IdentityAgent=none", argv)
                    self.assertIn("ForwardAgent=no", argv)
                return b"synthetic-result"
            reply = io.BytesIO(json.dumps({"data": {"signed_key": "ssh-ed25519-cert-v01@openssh.com SYNTHETIC"}}).encode())
            class Opener:
                def open(self, req, timeout):
                    self.body = json.loads(req.data)
                    selftest.assertEqual(self.body["ttl"], "5m")
                    selftest.assertNotIn("private", req.data.decode())
                    return contextlib.closing(reply)
            selftest = self
            with patch.object(client, "capture", side_effect=boundary), patch.object(client.urllib.request, "build_opener", return_value=Opener()):
                self.assertEqual(client.request("role-run " + "a" * 40, cfg), b"synthetic-result")
            self.assertEqual(len(seen), 1)
            self.assertFalse(keydirs[0].exists())

    def test_signing_moves_to_the_next_voter_only_when_one_is_down_or_sealed(self):
        with tempfile.TemporaryDirectory() as directory:
            known, token = Path(directory) / "known", Path(directory) / "token"
            known.write_text("synthetic public host trust")
            known.chmod(0o644)
            token.write_text("synthetic-machine-token")
            token.chmod(0o600)
            voters = ["https://bao-1.example", "https://bao-2.example", "https://bao-3.example"]
            cfg = {"gateway_host": "gateway.example", "openbao_addr": voters, "known_hosts": str(known), "machine_token_file": str(token)}
            def boundary(argv, env):
                if argv[0].endswith("ssh-keygen"):
                    key = Path(argv[-1])
                    key.write_text("synthetic private fixture")
                    key.with_suffix(".pub").write_text("ssh-ed25519 SYNTHETIC")
                return b"synthetic-result"
            signed = json.dumps({"data": {"signed_key": "ssh-ed25519-cert-v01@openssh.com SYNTHETIC"}}).encode()
            def opener(answers):
                class Opener:
                    tried = []
                    def open(self, req, timeout):
                        self.tried.append(req.full_url.split("/v1/")[0])
                        answer = answers[len(self.tried) - 1]
                        if isinstance(answer, Exception):
                            raise answer
                        return contextlib.closing(io.BytesIO(answer))
                return Opener()
            sealed = client.urllib.error.HTTPError(voters[1], 503, "sealed", {}, None)
            down = client.urllib.error.URLError("connection refused")
            used = opener([down, sealed, signed])
            with patch.object(client, "capture", side_effect=boundary), patch.object(client.urllib.request, "build_opener", return_value=used):
                self.assertEqual(client.request("role-run " + "a" * 40, cfg), b"synthetic-result")
            self.assertEqual(used.tried, voters)
            refused = opener([client.urllib.error.HTTPError(voters[0], 403, "permission denied", {}, None), signed])
            with patch.object(client, "capture", side_effect=boundary), patch.object(client.urllib.request, "build_opener", return_value=refused):
                with self.assertRaises(client.urllib.error.HTTPError):
                    client.request("role-run " + "a" * 40, cfg)
            self.assertEqual(refused.tried, voters[:1])
            for bad in ([], ["http://bao.example"], ["https://bao.example", 7], {"a": 1}):
                with self.assertRaises(client.Refused):
                    client.request("role-run " + "a" * 40, dict(cfg, openbao_addr=bad))

    def test_wazuh_checks_keep_only_the_existing_queue_targets(self):
        sha = "a" * 40
        for job, args in (("wazuh-manager-check", ["manager", sha, "--check"]),
                          ("wazuh-agent-gateway-check", ["agents", "prod-forge-gateway", sha, "--check"]),
                          ("wazuh-agent-keycloak-check", ["agents", "prod-keycloak", sha, "--check"]),
                          ("wazuh-agent-staff-keycloak", ["agents", "prod-staff-keycloak", sha]),
                          ("wazuh-agent-staff-keycloak-check", ["agents", "prod-staff-keycloak", sha, "--check"])):
            self.assertEqual([list(row) for row in forced.commands(job + " " + sha)],
                             [["/usr/local/sbin/platform-wazuh", *args]])
        for host in ("openbao", "openbao-2", "openbao-3", "openbao-4", "openbao-5", "openbao-unseal"):
            for suffix, extra in (("", []), ("-check", ["--check"])):
                self.assertEqual([list(row) for row in forced.commands("wazuh-agent-" + host + suffix + " " + sha)],
                                 [["/usr/local/sbin/platform-wazuh", "agents", "prod-forge-" + host, sha, *extra]])
        for wire in ("role-run-check " + sha, "wazuh-agent-other-check " + sha, "775 wazuh-manager-check " + sha,
                     "wazuh-agent-openbao-6 " + sha, "wazuh-agent-prod-staff-keycloak " + sha, "wazuh-agent-staff " + sha, "wazuh-agent-openbao-drill " + sha, "wazuh-agent-prod-forge-openbao " + sha,
                     "wazuh-agent-openbao " + sha + " --check", "wazuh-agent-openbao main",
                     "wazuh-manager-check main", "wazuh-manager-check " + sha + " --limit all"):
            with self.assertRaises(ValueError):
                forced.commands(wire)
            with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(wire, {})
            read.assert_not_called()

    def test_wazuh_status_uses_only_the_fixed_existing_owner(self):
        wire = "wazuh-status"
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        # Stop at the credential boundary. No certificate, SSH or native fixture runs.
        class CredentialBoundary(Exception):
            pass
        with patch.object(client, "trusted_file", side_effect=CredentialBoundary) as read:
            with self.assertRaises(CredentialBoundary):
                client.request(wire, cfg)
            read.assert_called_once_with("/unused-fixture")
        for account in ("arc-operator", "aegis-operator", "samuel"):
            with self.subTest(account=account), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire, "BAO_TOKEN": "not-forwarded"}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as run:
                self.assertEqual(forced.main(), 2 if account == "samuel" else 7)
                if account == "samuel":
                    run.assert_not_called()
                else:
                    self.assertEqual(run.call_count, 1)
                    self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-wazuh", "status"])
                    self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
                    self.assertEqual(set(run.call_args.kwargs["env"]), {"PATH", "LANG"})
        for bad in (wire + " prod-keycloak", wire + " " + "a" * 40, wire + " --check",
                    wire + " --query up", wire + ";id", wire + "\n", "status",
                    "wazuh-status ", " wazuh-status", "775 wazuh-status"):
            with self.subTest(wire=bad), patch.object(client, "trusted_file") as read:
                with self.assertRaises(client.Refused):
                    client.request(bad, cfg)
                read.assert_not_called()
            with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": bad}), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run") as run:
                self.assertEqual(forced.main(), 2)
                run.assert_not_called()

    def test_wazuh_alloy_pause_is_one_fixed_command(self):
        wire = "wazuh-alloy-pause"
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        with patch.object(client, "trusted_file", side_effect=CredentialBoundary):
            with self.assertRaises(CredentialBoundary):
                client.request(wire, cfg)
        for account in ("arc-operator", "aegis-operator", "samuel"):
            with self.subTest(account=account), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                self.assertEqual(forced.main(), 2 if account == "samuel" else 0)
                if account == "samuel":
                    run.assert_not_called()
                else:
                    self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-wazuh", "alloy-pause"])
        for bad in (wire + " 60", wire + " " + "a" * 40, wire + " --minutes 5", "alloy-pause", wire + "\n", " " + wire):
            with self.subTest(wire=bad), patch.object(client, "trusted_file") as read:
                with self.assertRaises(client.Refused):
                    client.request(bad, cfg)
                read.assert_not_called()
            with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": bad}), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run") as run:
                self.assertEqual(forced.main(), 2)
                run.assert_not_called()

    def test_team_lifecycle_is_account_bound_before_credentials_and_sudo(self):
        sha = "a" * 40
        modes = ("check", "layout", "apply", "sandbox-test", "restore-test", "tunnel-proof", "tunnel-proof-cleanup")
        for mode in modes:
            wire = "846 team-" + mode + " " + sha
            for identity in ("unknown", "prod-arc-haven-02"):
                cfg = {"machine_identity": identity}
                with self.subTest(mode=mode, identity=identity), patch.object(client, "trusted_file") as read:
                    with self.assertRaises(client.Refused):
                        client.request(wire, cfg)
                    read.assert_not_called()
            for account in ("arc-operator", "samuel", "aegis-operator"):
                with self.subTest(mode=mode, account=account), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire, "USER": "aegis-operator", "BAO_TOKEN": "not-forwarded"}), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as run:
                    self.assertEqual(forced.main(), 7 if account in ("arc-operator", "aegis-operator") else 2)
                    if account not in ("arc-operator", "aegis-operator"):
                        run.assert_not_called()
                    else:
                        self.assertEqual(run.call_count, 1)
                        self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-team-gateway", mode, sha])
                        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
                        self.assertEqual(set(run.call_args.kwargs["env"]), {"PATH", "LANG"})
        unsafe = ["846 team-keys " + sha, "846 team-model-login " + sha,
                  "846 team-provider-plan " + sha, "846 team-provider-list-outputs " + sha,
                  "846 mint-token " + sha, "846 team-destroy " + sha, "846 team-apply main", "846 team-apply " + "A" * 40,
                  "846 team-apply " + sha[:-1], "846 team-apply " + sha + "\n",
                  "846 team-apply " + sha + " --tags=all", "846 team-apply " + sha + " prod-arc-haven",
                  "846 team-apply " + sha + ";id", "848 team-apply " + sha,
                  "846 tofu-apply " + sha, "846 team-apply ../main"]
        for wire in unsafe:
            for identity, account in (("prod-arc-haven", "arc-operator"), ("prod-arc-maint-01", "aegis-operator")):
                with self.subTest(wire=wire, identity=identity), patch.object(client, "trusted_file") as read:
                    with self.assertRaises(client.Refused):
                        client.request(wire, {"machine_identity": identity})
                    read.assert_not_called()
                with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run") as run:
                    self.assertEqual(forced.main(), 2)
                    run.assert_not_called()
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "846 team-apply " + sha}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name="aegis-operator")), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", side_effect=OSError) as run:
            self.assertEqual(forced.main(), 124)
            self.assertEqual(run.call_count, 1, "UNKNOWN must not retry")

    def test_retirement_read_key_is_exact_haven_only_and_not_a_generic_sitting(self):
        for mode in ("retire-read-key", "retire-read-key-resend"):
            with self.subTest(mode=mode):
                self.check_retirement_read_key(mode)

    def check_retirement_read_key(self, mode):
        import tomllib
        sha = "b" * 40
        wire = f"199 {mode} {sha}"
        row = ("/usr/local/sbin/platform-stack-setup", mode, "retire", sha)
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        self.assertEqual(forced.commands(wire), [row])
        self.assertEqual(forced.lane_key([row]), "stack-setup." + mode)
        lanes = tomllib.loads((ROOT / "scripts/gateway/lanes.toml").read_text())["job"]
        self.assertEqual(lanes["stack-setup." + mode]["lane"], "one-sitting")
        self.assertIsNone(forced.gate(wire, [row]))
        self.assertFalse(forced.needs_go([row]))  # The mint batch owns its device approval.

        def sudo_admits(account, candidate):
            grants = [rule.strip().partition(" ")[::2] for line in sudo_rows(account) if "NOPASSWD:" in line
                      for rule in line.split("NOPASSWD:", 1)[1].split(", ")]
            return any(owner == candidate[0] and re.fullmatch(args, " ".join(candidate[1:])) for owner, args in grants)

        for identity in ("prod-arc-haven", ROBOFORGE_HOST, "prod-arc-maint-01", "unknown"):
            allowed = identity == "prod-arc-haven"
            for form in (wire, "admit " + wire, "job-start " + wire, "job-start-as arc in retirement-read " + wire):
                with self.subTest(identity=identity, form=form), \
                     patch.object(client, "trusted_file", side_effect=CredentialBoundary) as read, \
                     self.assertRaises(CredentialBoundary if allowed else client.Refused):
                    client.request(form, dict(cfg, machine_identity=identity))
                self.assertEqual(read.called, allowed)
        for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
            allowed = account == "arc-operator"
            self.assertEqual(forced.admitted([row], account), allowed)
            self.assertEqual(bool(sudo_admits(account, row)), allowed)
            for prefix in ("", "admit "):
                with self.subTest(account=account, prefix=prefix), \
                     patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), \
                     patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": prefix + wire, "USER": "arc-operator"}), \
                     patch.object(forced.sys, "argv", ["selector"]), \
                     patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run, \
                     contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(forced.main(), 0 if allowed else 2)
                    self.assertEqual(run.call_count, int(allowed))
                    if allowed:
                        self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", *(["-l"] if prefix else []), *row])
            with tempfile.TemporaryDirectory() as work, patch.object(forced, "job_root", return_value=Path(work)) as custody, \
                 patch.object(forced, "certificate_identity", return_value=None), patch.object(forced, "detach") as detach:
                if allowed:
                    answer = forced.job_route("job-start " + wire, account)
                    self.assertEqual(answer["command"], wire)
                    self.assertEqual(detach.call_args.args[1:], ([row], None))
                else:
                    with self.assertRaises(ValueError):
                        forced.job_route("job-start " + wire, account)
                    custody.assert_not_called()
                    detach.assert_not_called()

        bad = ["199 retire-read-key", "retire-read-key " + sha, "198 retire-read-key " + sha,
               "199 retire-read-key main", "199 retire-read-key " + sha[:-1], "199 retire-read-key " + "B" * 40,
               wire + "\n", " " + wire, wire + " --ttl 90d", wire + " /tmp/key", wire + " retire", wire + ";id",
               "1196 stack-keys-retire " + sha, "1196 stack-state-key-retire " + sha,
               "199 stack-keys-retire " + sha, "sitting retire-read-key - | " + wire,
               "sitting stack-keys-retire - | " + wire]
        bad = [invalid.replace("retire-read-key", mode) for invalid in bad if not invalid.startswith("sitting retire-read-key")]
        bad.append(f"sitting {mode} - | {wire}")
        bad += [f"199 {mode}-again {sha}", f"199 {mode} {sha} --reset", f"199 {mode} {sha} --revoke"]
        for invalid in bad:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                forced.commands(invalid)
            for prefix in ("", "admit ", "job-start "):
                with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                    client.request(prefix + invalid, dict(cfg, machine_identity="prod-arc-haven"))
                read.assert_not_called()
        # A one-sitting lane is not admission to the generic named-go sitting wire.
        with self.assertRaises(ValueError):
            forced.commands("sitting - - | " + wire)
        for candidate in ((row[0], "keys", "retire", sha), (row[0], "state-key", "retire", sha),
                          (row[0], mode, "website", sha), (row[0], mode, "retire", "main"),
                          (*row, "--any-ip"), (*row[:-1], sha + "\n")):
            for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
                self.assertFalse(sudo_admits(account, candidate), (account, candidate))

    def test_bounded_plans_are_haven_only_before_credentials_and_sudo(self):
        sha = "a" * 40
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        wire = "199 retire-state-inspect " + sha
        for identity in ("prod-arc-haven", ROBOFORGE_HOST):
            with patch.object(client, "trusted_file", side_effect=CredentialBoundary), self.assertRaises(CredentialBoundary):
                client.request(wire, dict(cfg, machine_identity=identity))
        with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
            client.request(wire, dict(cfg, machine_identity="prod-arc-maint-01"))
        read.assert_not_called()
        rows = forced.commands(wire)
        self.assertEqual(rows, [("/usr/local/sbin/platform-reviewed-plan", "retire-state", sha)])
        self.assertEqual(forced.lane_key(rows), "reviewed-plan.retire-state")
        self.assertFalse(forced.needs_go(rows))
        for bad in (wire + " -refresh", wire + " tofu/customers", "199 retire-state-inspect main", wire + "\n"):
            with self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                client.request(bad, cfg)
            read.assert_not_called()
            with self.assertRaises(ValueError):
                forced.commands(bad)
        for stack in ("console", "keycloak", "customers", "estate"):
            wire = "tofu-plan-" + stack + " " + sha
            with patch.object(client, "trusted_file", side_effect=CredentialBoundary):
                with self.assertRaises(CredentialBoundary):
                    client.request(wire, cfg)
            for identity in ("prod-arc-maint-01", "unknown"):
                with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                    client.request(wire, dict(cfg, machine_identity=identity))
                read.assert_not_called()
            for account in ("arc-operator", "aegis-operator", "samuel"):
                with self.subTest(stack=stack, account=account), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire, "USER": "arc-operator"}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as run:
                    self.assertEqual(forced.main(), 7 if account == "arc-operator" else 2)
                    if account == "arc-operator":
                        self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-reviewed-plan", "tofu/" + stack, sha])
                        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
                        self.assertEqual(set(run.call_args.kwargs["env"]), {"PATH", "LANG"})
                    else:
                        run.assert_not_called()
        bad = ["tofu-plan-other " + sha, "tofu-apply-console " + sha, "tofu-plan-bootstrap " + sha, "tofu-plan-modules " + sha,
               "tofu-plan-console main", "tofu-plan-console " + "A" * 40,
               "tofu-plan-console " + sha[:-1], "tofu-plan-console " + sha + " -destroy",
               "tofu-plan-console " + sha + ";id", "tofu-plan-console " + sha + "\n",
               "tofu-plan-console " + sha + " tofu/keycloak", "tofu-plan-../console " + sha,
               "/usr/local/sbin/platform-reviewed-plan tofu/console " + sha,
               "1020 tofu-plan-console " + sha, " tofu-plan-console " + sha]
        for wire in bad:
            with self.subTest(wire=wire), patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(wire, cfg)
            read.assert_not_called()
            with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run") as run:
                self.assertEqual(forced.main(), 2)
                run.assert_not_called()

    def test_operator_transport_is_separate_and_haven_only(self):
        cfg = dict(gateway_host="gateway.example", openbao_addr="https://bao.example",
                   known_hosts="/unused-fixture", machine_token_file="/unused-token")
        wire = "operator-route-install b00001 " + "1"*40 + " " + "2"*40
        class Boundary(Exception):
            pass
        with patch.object(client, "trusted_file", side_effect=Boundary):
            for prefix in ("", "admit ", "job-start ", "sitting - - | "):
                with self.assertRaises(Boundary):
                    client.request(prefix + wire, cfg)
            for bad in (wire[:-1], wire + " extra", "sitting - - | " + wire + " | extra", wire.replace("b00001", "c00001")):
                with self.assertRaises(client.Refused):
                    client.request(bad, cfg)
            with self.assertRaises(client.Refused):
                client.request(wire, dict(cfg, machine_identity="prod-gw-c235hc-01"))

    def test_bounded_apply_is_haven_only_exact_stack_sha_and_counts(self):
        sha = "e" * 40
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        for stack in ("prod-forge-openbao", "grafana", "stripe", "console", "clawrouter-access", "clawrouter-router", "keycloak", "keycloak-host", "vultr-identities", "customers"):
            wire = "1118 tofu-apply-" + stack + " " + sha + " 6 0"
            with patch.object(client, "trusted_file", side_effect=CredentialBoundary):
                with self.assertRaises(CredentialBoundary):
                    client.request(wire, cfg)
            for identity in ("prod-arc-maint-01", "unknown"):
                with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                    client.request(wire, dict(cfg, machine_identity=identity))
                read.assert_not_called()
            for account in ("arc-operator", "aegis-operator", "samuel"):
                with self.subTest(stack=stack, account=account), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                    self.assertEqual(forced.main(), 0 if account == "arc-operator" else 2)
                    if account == "arc-operator":
                        self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-reviewed-apply", "tofu/" + stack, sha, "6", "0"])
                    else:
                        run.assert_not_called()
        bad = ["tofu-apply-grafana " + sha + " 6 0", "1118 tofu-apply-customers@box-c0test " + sha + " 6 0",
               "1118 tofu-apply-estate " + sha + " 6 0", "1118 tofu-apply-grafana main 6 0",
               "1118 tofu-apply-grafana " + sha + " 6", "1118 tofu-apply-grafana " + sha + " 6 0 0",
               "1118 tofu-apply-grafana " + sha + " 06 0", "1118 tofu-apply-grafana " + sha + " 1000 0",
               "1118 tofu-apply-grafana " + sha + " 6 0 -destroy", "1118 tofu-apply-grafana " + sha + " 6 0\n",
               "1118 tofu-apply-../grafana " + sha + " 6 0", "/usr/local/sbin/platform-reviewed-apply tofu/grafana " + sha + " 6 0"]
        for wire in bad:
            with self.subTest(wire=wire), patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(wire, cfg)
            read.assert_not_called()
            with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run") as run:
                self.assertEqual(forced.main(), 2)
                run.assert_not_called()

    def test_support_ssh_activation_is_fixed_haven_only_and_named_go(self):
        sha = "e" * 40
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        for mode in ("plan", "apply"):
            wire = f"1534 support-ssh-{mode}-{TEAM_BOX} {sha}"
            with patch.object(client, "trusted_file", side_effect=CredentialBoundary), self.assertRaises(CredentialBoundary):
                client.request(wire, cfg)
            with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(wire, dict(cfg, machine_identity="prod-arc-maint-01"))
            read.assert_not_called()
            rows = forced.route(wire)
            self.assertTrue(forced.needs_go(rows))
            expected = ["support-plan", f"tofu/customers@box-{TEAM_BOX}", sha] if mode == "plan" else [
                f"tofu/customers@box-{TEAM_BOX}", sha, "0", "1"]
            self.assertEqual(list(rows[0][1:]), expected)
            for changed in (wire.replace(TEAM_BOX, "c0test"), wire + " 0 1", wire.replace(sha, "main")):
                with self.assertRaises(ValueError):
                    forced.route(changed)
                with self.assertRaises(client.Refused):
                    client.request(changed, cfg)

    def test_retire_worker_is_haven_only_exact_target_and_sha(self):
        # #1047: one fixed job per retired Worker; no stack, address or option.
        sha = "b" * 40
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        for target in ("hooks", "connect"):
            wire = "1047 retire-worker-" + target + " " + sha
            with patch.object(client, "trusted_file", side_effect=CredentialBoundary):
                with self.assertRaises(CredentialBoundary):
                    client.request(wire, cfg)
            with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(wire, dict(cfg, machine_identity="prod-arc-maint-01"))
            read.assert_not_called()
            for account in ("arc-operator", "aegis-operator", "samuel"):
                with self.subTest(target=target, account=account), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                    self.assertEqual(forced.main(), 0 if account == "arc-operator" else 2)
                    if account == "arc-operator":
                        self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-retire-worker", target, sha])
                        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
                    else:
                        run.assert_not_called()
        bad = ["retire-worker-hooks " + sha, "1047 retire-worker-other " + sha,
               "1047 retire-worker-hooks main", "1047 retire-worker-hooks " + "B" * 40,
               "1047 retire-worker-hooks " + sha[:-1], "1047 retire-worker-hooks " + sha + " -destroy",
               "1047 retire-worker-hooks " + sha + ";id", "1047 retire-worker-hooks " + sha + "\n",
               "1047 retire-worker-hooks " + sha + " connect", " 1047 retire-worker-hooks " + sha,
               "/usr/local/sbin/platform-retire-worker hooks " + sha]
        for wire in bad:
            with self.subTest(wire=wire), patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(wire, cfg)
            read.assert_not_called()
            with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run") as run:
                self.assertEqual(forced.main(), 2)
                run.assert_not_called()

    def test_gandalf_widgets_are_fixed_and_arc_only_before_credentials_or_sudo(self):
        sha = "b" * 40
        for mode in ("state-key", "bootstrap-plan", "bootstrap", "mint", "setup", "finish-mint", "remint", "plan", "apply", "reconcile", "clear-bootstrap-marker"):
            wire = "1184 widgets-" + mode + " " + sha
            self.assertEqual(forced.commands(wire), [("/usr/local/sbin/platform-gateway-widgets", mode, sha)])
            for account, machine, allowed in (("arc-operator", "prod-arc-haven", True),
                    ("aegis-operator", "prod-arc-maint-01", False), ("samuel", "prod-arc-haven", False)):
                for request in (wire, "job-start " + wire):
                    with patch.object(client, "trusted_file", side_effect=RuntimeError("credentials reached")) as read:
                        with self.assertRaises(RuntimeError if machine == "prod-arc-haven" else client.Refused):
                            client.request(request, {"machine_identity": machine, "gateway_host": "gateway.example",
                                                    "openbao_addr": "https://bao.example", "known_hosts": "/pins"})
                        self.assertEqual(read.called, machine == "prod-arc-haven")
                with patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), \
                     patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), \
                     patch.object(forced.sys, "argv", ["selector"]), \
                     patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as sudo:
                    self.assertEqual(forced.main(), 0 if allowed else 2)
                    self.assertEqual(sudo.called, allowed)
        for tail in ("apply main", "apply " + sha + " 1 0", "apply " + sha + " --target=x",
                     "mint " + sha + " /tmp/key", "wit " + sha, "reconcile main", "reconcile " + sha + " clear", "clear-bootstrap-marker main",
                     "clear-bootstrap-marker " + sha + " --force", "clear-marker " + sha, "setup main", "setup " + sha + " --retry", "set-up " + sha, "clear-apply-marker " + sha, "../apply " + sha, "plan " + sha + "\n",
                     "box-check " + sha, "tunnel-cut " + sha, "openclaw-cut " + sha, "remint main", "remint " + sha + " --force"):
            wire = "1184 widgets-" + tail
            with self.subTest(wire=wire), self.assertRaises(ValueError):
                forced.commands(wire)
            with self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                client.request(wire, {})
            read.assert_not_called()

    def test_order_jobs_are_fixed_and_arc_only_before_credentials_or_sudo(self):
        # #1166: five console jobs and the set-up jobs; no stack, path, option or "main".
        sha = "a" * 40
        fixed = {"console-migrate": ("/usr/local/sbin/platform-console", "migrate"),
                 "console-stripe-values": ("/usr/local/sbin/platform-console", "stripe-values"),
                 "console-runner-token": ("/usr/local/sbin/platform-console", "runner-token"),
                 "console-account-values": ("/usr/local/sbin/platform-console", "account-values"),
                 "console-metronome-values": ("/usr/local/sbin/platform-console", "metronome-values"),
                 "console-box-status-values": ("/usr/local/sbin/platform-console", "box-status-values"),
                 "console-pg-setup": ("/usr/local/sbin/platform-console", "pg-setup"),
                 "console-pg-count": ("/usr/local/sbin/platform-console", "pg-count"),
                 "console-pg-copy": ("/usr/local/sbin/platform-console", "pg-copy"),
                 "console-pg-copy-back": ("/usr/local/sbin/platform-console", "pg-copy-back"),
                 # The nightly copy (#1918): list, restore test, restore, second key holder.
                 "console-pg-backups": ("/usr/local/sbin/platform-console", "pg-backups"),
                 "console-pg-restore-test": ("/usr/local/sbin/platform-console", "pg-restore-test"),
                 "console-pg-restore": ("/usr/local/sbin/platform-console", "pg-restore"),
                 "console-pg-backup-key": ("/usr/local/sbin/platform-console", "pg-backup-key"),
                 # One named copy: its stamp becomes its own argument.
                 "console-pg-restore-test-20261126T163000Z": ("/usr/local/sbin/platform-console", "pg-restore-test", "20261126T163000Z"),
                 "console-pg-restore-20261126T163000Z": ("/usr/local/sbin/platform-console", "pg-restore", "20261126T163000Z"),
                 "order-vultr-keys": ("/usr/local/sbin/platform-order-setup", "vultr-keys"),
                 # Citadel step 7: the two tofu/chatwoot-host Vultr keys.
                 "order-vultr-keys-chatwoot-host": ("/usr/local/sbin/platform-order-setup", "vultr-keys-chatwoot-host"),
                 "order-stripe-state-key": ("/usr/local/sbin/platform-order-setup", "stripe-state-key"),
                 "order-state-buckets": ("/usr/local/sbin/platform-order-setup", "state-buckets"),
                 "order-stripe-state-keys": ("/usr/local/sbin/platform-order-setup", "stripe-state-keys"),
                 # One device approval for the listed steps of the two jobs above.
                 "order-state-setup": ("/usr/local/sbin/platform-order-setup", "state-setup"),
                 # More permission groups for the two console tokens; the files are fixed in the job.
                 "order-console-key-scopes": ("/usr/local/sbin/platform-order-setup", "console-key-scopes"),
                 # #812: the standing backup minter's three checks; no caller value but the commit.
                 "order-minter-check": ("/usr/local/sbin/platform-order-setup", "minter-check"),
                 # Stage 7: the box ID is the only caller value; it becomes its own argument.
                 f"order-backup-key-{TEAM_BOX}": ("/usr/local/sbin/platform-order-setup", "backup-key", TEAM_BOX)}
        for name, (owner, *mode) in fixed.items():
            wire = "1166 " + name + " " + sha
            self.assertEqual(forced.commands(wire), [(owner, *mode, sha)])
            for account, machine, allowed in (("arc-operator", "prod-arc-haven", True),
                    ("aegis-operator", "prod-arc-maint-01", False), ("samuel", "prod-arc-haven", False)):
                for request in (wire, "job-start " + wire):
                    with patch.object(client, "trusted_file", side_effect=RuntimeError("credentials reached")) as read:
                        with self.assertRaises(RuntimeError if machine == "prod-arc-haven" else client.Refused):
                            client.request(request, {"machine_identity": machine, "gateway_host": "gateway.example",
                                                    "openbao_addr": "https://bao.example", "known_hosts": "/pins"})
                        self.assertEqual(read.called, machine == "prod-arc-haven")
                with self.subTest(wire=wire, account=account), \
                     patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), \
                     patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), \
                     patch.object(forced.sys, "argv", ["selector"]), \
                     patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as sudo:
                    self.assertEqual(forced.main(), 0 if allowed else 2)
                    self.assertEqual(sudo.called, allowed)
                    if allowed:
                        self.assertEqual(sudo.call_args.args[0], ["/usr/bin/sudo", "-n", owner, *mode, sha])
                        self.assertEqual(sudo.call_args.kwargs["stdin"], subprocess.DEVNULL)
        for tail in ("console-migrate main", "console-migrate " + sha + " --sql", "console-apply " + sha,
                     "console-state-key " + sha, "console-runner-token " + sha[:-1], "console-migrate " + "A" * 40,
                     "console-account-values main", "console-account-values " + sha + " apply/keycloak.env",
                     "console-metronome-values main", "console-metronome-values " + sha + " --rate 2","console-account-value " + sha,
                     "console-pg-watch " + sha, "console-pg-restore main", "console-pg-restore-test-20261126 " + sha,
                     "console-pg-restore-20261126T163000Z main", "console-pg-restore " + sha + " --write",
                     "console-pg-restore-test-../x " + sha, "console-pg-backups " + sha + " 7",
                     "order-vultr-keys main", "order-vultr-keys " + sha + " --only customers",
                     "order-vultr-keys " + sha + " --to apply/x.env", "order-place-key " + sha,
                     "order-enable " + sha, "order-vultr-keys " + sha + ";id", "order-vultr-keys " + sha + "\n",
                     "order-backup-key " + sha, f"order-backup-key-{TEAM_BOX} main", f"order-backup-key-{TEAM_BOX.upper()} " + sha,
                     "order-backup-key-c235h " + sha, "order-backup-key-../c0test " + sha,
                     f"order-backup-key-{TEAM_BOX} " + sha + " --any-ip", f"order-backup-key {TEAM_BOX} " + sha,
                     "order-state-buckets " + sha + " stripe", "order-state-buckets-console " + sha,
                     "order-stripe-state-key tofu/console " + sha, "order-bootstrap " + sha,
                     "order-state-setup main", "order-state-setup " + sha + " 4", "order-batch " + sha,
                     "order-console-key-scopes main", "order-console-key-scopes " + sha + " --only-file plan/stripe.env",
                     "order-console-key-scopes-apply " + sha, "order-console-key-scopes plan/console.env " + sha,
                     "order-rotate " + sha, "order-key-scopes " + sha,
                     "order-minter-check main", "order-minter-check " + sha + f" --bucket {TEAM_BOX}-gw-backups",
                     "order-minter-check " + sha + " --allow-ip 0.0.0.0/0"):
            wire = "1166 " + tail
            with self.subTest(wire=wire), self.assertRaises(ValueError):
                forced.commands(wire)
            with self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                client.request(wire, {})
            read.assert_not_called()
        for wire in ("console-migrate " + sha, "/usr/local/sbin/platform-console migrate " + sha,
                     "1118 console-migrate " + sha, "1166 tofu-apply-console " + sha + " 1 0"):
            with self.subTest(wire=wire), self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                client.request(wire, {})
            read.assert_not_called()

    def test_stack_setup_is_fixed_and_arc_only_and_tools_run_is_fixed_for_both(self):
        sha = "b" * 40
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example", "known_hosts": "/pins"}
        import re, tomllib
        sudoers = (ROOT / "ansible/roles/gateway-runner/templates/openclaw-operator-sudoers.j2").read_text()
        def sudo_admits(account, row):
            # A line for "arc-operator" is Arc's only; a line for the template account is for both.
            lines = [line for line in sudoers.splitlines() if "NOPASSWD:" in line
                     and (line.startswith("{{ platform_cert_operator.account }} ") or line.startswith(account + " "))]
            grants = [rule.strip().partition(" ")[::2] for line in lines for rule in line.split("NOPASSWD:", 1)[1].split(", ")]
            return any(owner == row[0] and re.fullmatch(rule.strip("^$"), " ".join(row[1:])) for owner, rule in grants)
        cases = [("1196 stack-" + mode + "-clawrouter-access " + sha, ("/usr/local/sbin/platform-stack-setup", mode, "clawrouter-access", sha), False)
                 for mode in ("state-key", "keys")]
        cases.append(("tools-run " + sha, ("/usr/local/sbin/platform-role-self", "tools", sha), True))
        # Role entrypoints bind the resolved full SHA, not a release tag.
        cases.append(("role-check " + sha, ("/usr/local/sbin/platform-role-self", "check", sha), True))
        cases.append(("role-status " + sha, ("/usr/local/sbin/platform-role-self", "status", sha), True))
        for tag in ("v2026.11.1", "v2026.12.3-beta.2"):
            for job in ("role-run", "role-check", "tools-run", "role-status"):
                with self.assertRaises(client.Refused):
                    client.request(job + " " + tag, {})
        # #1191: the customer Keycloak mail token into its two key files, Arc only.
        cases.append(("1191 keycloak-mail-delivery " + sha, ("/usr/local/sbin/platform-keycloak", "mail-delivery", sha), False))
        for step in ("bootstrap-delivery", "bootstrap-regrant", "management-handoff"):
            cases.append(("1191 keycloak-" + step + " " + sha, ("/usr/local/sbin/platform-keycloak", step, sha), False))
        cases.append(("1212 bootstrap-apply-revoke " + sha, ("/usr/local/sbin/platform-order-setup", "bootstrap-apply-revoke", sha), False))
        cases.append(("1212 keycloak-host-key-scopes " + sha, ("/usr/local/sbin/platform-order-setup", "keycloak-host-key-scopes", sha), False))
        cases.append(("1212 keycloak-console-handoff " + sha, ("/usr/local/sbin/platform-keycloak", "console-handoff", sha), False))
        cases.append(("1212 keycloak-sure-activate " + sha, ("/usr/local/sbin/platform-keycloak", "sure-activate", sha), False))
        cases.append(("keycloak-playbook " + sha, ("/usr/local/sbin/platform-keycloak", "playbook", sha), False))
        cases.append(("keycloak-tunnel-rotate " + sha,
                      ("/usr/local/sbin/platform-reviewed-apply", "keycloak-tunnel-rotate", sha), False))
        for step in ("connector-install", "connector-failover", "connector-token-check", "connector-token-sync"):
            cases.append(("keycloak-" + step + " " + sha, ("/usr/local/sbin/platform-keycloak", step, sha), False))
        cases.append(("keycloak-staff-status " + sha, ("/usr/local/sbin/platform-keycloak", "staff-status", sha), False))
        # The YubiKey gate (#1306 step 1): a sitting of key entries and YubiKey wires, Arc only.
        import base64
        enc = lambda wire: base64.urlsafe_b64encode(wire.encode()).decode().rstrip("=")
        wires = ["1287 clawrouter-rotate-admin-token", "1212 keycloak-host-key-scopes " + sha]
        cases.append(("sitting clawrouter-rotate-admin-token,keycloak-host-key-scopes " + "d" * 64 + " | " + " | ".join(wires),
                      ("/usr/local/sbin/platform-key-window", "clawrouter-rotate-admin-token,keycloak-host-key-scopes", "d" * 64,
                       *map(enc, wires)), False))
        cases.append(("sitting bootstrap-apply-revoke,keycloak-host-key-scopes - | 1212 bootstrap-apply-revoke " + sha + " | " + wires[1],
                      ("/usr/local/sbin/platform-key-window", "bootstrap-apply-revoke,keycloak-host-key-scopes", "-",
                       enc("1212 bootstrap-apply-revoke " + sha), enc(wires[1])), False))
        cases.append(("sitting - - | " + wires[1], ("/usr/local/sbin/platform-key-window", "-", "-", enc(wires[1])), False))
        for stack in ("keycloak", "keycloak-host", "grafana"):
            cases.append(("1191 tofu-count-" + stack + " " + sha, ("/usr/local/sbin/platform-reviewed-apply", "count", "tofu/" + stack, sha), False))
        # #1287: the ClawRouter snapshot and admin token rotation, Arc only, no commit.
        for mode in ("snapshot", "rotate-admin-token", "refresh-boxes"):
            cases.append(("1287 clawrouter-" + mode, ("/usr/local/libexec/platform-runner/platform-clawrouter", mode), False))
        # #1817: the router proof with c0test's own key; c0test only.
        cases.append(("1287 clawrouter-probe-c0test",
                      ("/usr/local/libexec/platform-runner/platform-clawrouter", "probe", "c0test"), False))
        for wire, row, both in cases:
            self.assertEqual(forced.commands(wire), [row])
            for account, machine in (("arc-operator", "prod-arc-haven"), ("aegis-operator", "prod-arc-maint-01")):
                allowed = both or account == "arc-operator"
                with self.subTest(wire=wire, account=account):
                    self.assertEqual(sudo_admits(account, row), allowed)
                    for request in (wire, "job-start " + wire, "admit " + wire):
                        with patch.object(client, "trusted_file", side_effect=RuntimeError("credentials reached")) as read:
                            with self.assertRaises(RuntimeError if allowed else client.Refused):
                                client.request(request, dict(cfg, machine_identity=machine))
                            self.assertEqual(read.called, allowed)
                    with patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), \
                         patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.sys, "argv", ["selector"]), \
                         patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as sudo:
                        foreground_allowed = allowed and row[1] not in forced.KEYCLOAK_TUNNEL_STEPS
                        self.assertEqual(forced.main(), 0 if foreground_allowed else 2)
                        self.assertEqual(sudo.called, foreground_allowed)
        for wire in ("1287 clawrouter-ensure-box-c0test", "1287 clawrouter-snapshot " + sha, "1287 clawrouter-meter", f"1287 clawrouter-ensure-box {TEAM_BOX}",
                     f"1287 clawrouter-ensure-box-{TEAM_BOX}", "1287 clawrouter-ensure-box-c0test " + sha, "1287 clawrouter-ensure-box-c0test team-server",
                     "clawrouter-rotate-admin-token", "1287 clawrouter-rotate-admin-token --force", "1287 clawrouter-snapshot\n",
                     f"1287 clawrouter-refresh-boxes {TEAM_BOX}", f"1287 clawrouter-probe-{TEAM_BOX}", "1287 clawrouter-probe c0test",
                     "1196 stack-keys-stripe " + sha, "1196 stack-keys-clawrouter-access main", "1196 stack-keys-clawrouter-access " + sha + " --any-ip",
                     "1196 stack-apply-clawrouter-access " + sha, "stack-keys-clawrouter-access " + sha, "1196 stack-keys-../clawrouter-access " + sha,
                     "tools-run main", "tools-run " + sha + " --check", "tools-run " + sha + "\n", "tools " + sha,
                     "role-status main", "role-status " + sha + " --activate", "role-status " + sha + "\n",
                     "role-check main", "role-check beta", "role-run stable", "role-run v2026.11", "role-run v2026.11.1-rc.1",
                     "role-check v2026.11.1-beta.0", "role-run 2026.11.1", "role-check " + sha + " --diff",
                     "1191 keycloak-mail-delivery main", "1191 keycloak-mail-delivery " + sha[:7], "1191 keycloak-mail-delivery " + sha + " --plan-only",
                     "1191 keycloak-realm " + sha, "keycloak-mail-delivery " + sha, "1191 keycloak-mail-delivery " + sha + " /etc/arcforge/secrets",
                     "1191 keycloak-mail-delivery-staff " + sha, "1191 tofu-count-stripe " + sha, "1191 tofu-count-keycloak main",
                     "1191 tofu-count-keycloak " + sha + " 0 0", "1212 keycloak-console-handoff main", "1212 keycloak-host-key-scopes main",
                     "1166 order-keycloak-host-key-scopes " + sha, "1212 keycloak-host-key-scopes " + sha + " --only-file plan/stripe.env",
                     "key-window", "key-window tofu-apply-console", "key-window keycloak-host-key-scopes " + sha,
                     "key-window keycloak-host-key-scopes;id", "key-window keycloak-host-key-scopes,", "key-window widgets-finish-mint,widgets-finish-mint", "key-window widgets-setup,keycloak-host-key-scopes,widgets-setup", "key-window " + ",".join(["widgets-setup"] * 9),
                     "key-window keycloak-host-key-scopes --minutes 600",
                     # The plain key window is gone: a window opens only as a sitting (#1306 step 1).
                     "key-window keycloak-host-key-scopes", "key-window keycloak-host-key-scopes,clawrouter-rotate-admin-token",
                     "key-window bootstrap-apply-revoke,keycloak-host-key-scopes",
                     "1191 keycloak-console-handoff " + sha, "keycloak-console-handoff " + sha, "1191 keycloak-migrate-management " + sha,
                     "1191 keycloak-bootstrap-delivery main", "1191 keycloak-management-handoff " + sha + " --force", "1212 keycloak-management-handoff " + sha, "1212 keycloak-console-handoff " + sha + " --rotate", "tofu-count-keycloak " + sha, "1191 tofu-count-../keycloak " + sha,
                     "keycloak-playbook main", "keycloak-playbook " + sha + " --check", "1333 keycloak-playbook " + sha, "keycloak-realm " + sha,
                     "keycloak-staff-status main", "keycloak-staff-invite " + sha, "keycloak-staff-status " + sha + " ops.person@arcforge.au"):
            with self.subTest(wire=wire), self.assertRaises(ValueError):
                forced.commands(wire)
            with self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                client.request(wire, {})
            read.assert_not_called()
        for row in (("/usr/local/libexec/platform-runner/platform-clawrouter", "ensure-box", "c0test", "c0test", "personal"),
                    ("/usr/local/sbin/platform-stack-setup", "keys", "stripe", sha), ("/usr/local/sbin/platform-stack-setup", "keys", "clawrouter-access", "main"),
                    ("/usr/local/sbin/platform-role-self", "tools", "main"), ("/usr/local/sbin/platform-role-self", "tools", sha, "--check"),
                    ("/usr/local/sbin/platform-role-self", "status", "main"), ("/usr/local/sbin/platform-role-self", "status", sha, "--activate"),
                    ("/usr/local/sbin/platform-role-self", "activate", sha),
                    ("/usr/local/sbin/platform-keycloak", "mail-delivery", "main"), ("/usr/local/sbin/platform-keycloak", "realm", sha),
                    ("/usr/local/sbin/platform-keycloak", "mail-delivery", sha, "--x"), ("/usr/local/sbin/platform-keycloak", "keys", sha),
                    ("/usr/local/sbin/platform-reviewed-apply", "count", "tofu/stripe", sha), ("/usr/local/sbin/platform-reviewed-apply", "count", "tofu/grafana", "main"), ("/usr/local/sbin/platform-reviewed-apply", "count", "tofu/keycloak", "main"),
                    ("/usr/local/sbin/platform-keycloak", "console-handoff", "main"), ("/usr/local/sbin/platform-keycloak", "migrate-management", sha),
                    ("/usr/local/sbin/platform-keycloak", "bootstrap-delivery", "main"), ("/usr/local/sbin/platform-keycloak", "management-handoff", sha, "--x"),
                    ("/usr/local/sbin/platform-order-setup", "keycloak-host-key-scopes", "main"), ("/usr/local/sbin/platform-keycloak", "console-handoff", sha, "--x")):
            self.assertFalse(sudo_admits("arc-operator", row))
        # The stack table of the owner, the wires and the lane list name the same stacks and job types.
        lanes = tomllib.loads((ROOT / "scripts/gateway/lanes.toml").read_text())["job"]
        self.assertEqual(lanes["stack-setup.state-key"]["lane"], "no-stop")
        self.assertEqual(lanes["stack-setup.keys"]["lane"], "one-sitting")
        self.assertEqual(lanes["reviewed-apply.apply-clawrouter-access"]["lane"], "yubikey")
        for stack in ("keycloak", "keycloak-host"):  # the customer sign-in never rides the no-stop default
            self.assertEqual(lanes["reviewed-apply.apply-" + stack]["lane"], "yubikey")
        self.assertEqual(lanes["role-self.tools"]["lane"], "yubikey")
        self.assertEqual(lanes["role-self.check"]["lane"], "yubikey")
        self.assertEqual(lanes["keycloak.mail-delivery"]["lane"], "one-sitting")  # it places a key copy
        # The wire's step is a step of the owner.
        owner = load("platform_keycloak", ROOT / "ansible/roles/gateway-runner/files/platform-keycloak")
        self.assertIn("mail-delivery", owner.STEPS)
        self.assertEqual(lanes["keycloak.playbook"]["lane"], "no-stop")
        self.assertIn("playbook", owner.STEPS)
        for step in ("connector-install", "connector-failover", "connector-token-check", "connector-token-sync"):
            self.assertEqual(owner.parse([step, "a" * 40]), (step, "a" * 40))
            with self.assertRaises(SystemExit):
                owner.parse([step, "main"])
            self.assertEqual(lanes["keycloak." + step]["lane"], "yubikey")
        self.assertEqual(lanes["keycloak.staff-status"]["lane"], "no-stop")
        self.assertIn("staff-status", owner.STEPS)
        self.assertEqual(lanes["reviewed-apply.count"]["lane"], "one-sitting")  # it reads apply keys
        self.assertEqual(lanes["keycloak.console-handoff"]["lane"], "yubikey")
        self.assertEqual(lanes["order-setup.keycloak-host-key-scopes"]["lane"], "yubikey")
        self.assertIn("console-handoff", owner.STEPS)
        for step in ("bootstrap-delivery", "bootstrap-regrant", "management-handoff"):
            self.assertIn(step, owner.STEPS)
            self.assertEqual(lanes["keycloak." + step]["lane"], "yubikey")
        self.assertEqual(lanes["clawrouter.snapshot"]["lane"], "no-stop")  # read only
        self.assertEqual(lanes["clawrouter.probe"]["lane"], "no-stop")  # c0test's own key, no admin write
        self.assertEqual(lanes["clawrouter.rotate-admin-token"]["lane"], "yubikey")  # changes the live Worker secret
        for row in (("/usr/local/libexec/platform-runner/platform-clawrouter", "meter"),
                    ("/usr/local/libexec/platform-runner/platform-clawrouter", "ensure-box", TEAM_BOX, TEAM_BOX, "team-server"),
                    ("/usr/local/libexec/platform-runner/platform-clawrouter", "snapshot", sha),
                    ("/usr/local/libexec/platform-runner/platform-clawrouter", "probe", TEAM_BOX),
                    ("/usr/local/libexec/platform-runner/platform-clawrouter", "probe", "c9v6zy")):
            self.assertFalse(sudo_admits("arc-operator", row))

    def test_key_input_job_is_one_fixed_slot_arc_only_and_never_a_detached_job(self):
        # #1166: a console-made key goes on the session's input for one fixed slot; no file, name or option.
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example", "known_hosts": "/pins"}
        key = b"rk_live_" + b"S" * 30  # synthetic
        owner = "/usr/local/sbin/platform-order-setup"
        self.assertEqual(sorted(client.KEY_SLOTS), ["baseten-boxes", "boat", "console-checkout", "local-pilot-apply", "local-pilot-plan", "meta-boxes", "metronome-console", "metronome-gateway", "openai-boxes", "runner-stripe", "stripe-apply", "stripe-plan", "vultr-owner", "website-sendgrid-apply", "website-sendgrid-plan"])
        for verb in ("place-key", "replace-key"):
            for slot in client.KEY_SLOTS:
                wire = "1166 order-" + verb + "-" + slot
                self.assertEqual(forced.commands(wire), [(owner, verb, slot)])
                self.assertTrue(forced.takes_input(forced.commands(wire)))
                for account, allowed in (("arc-operator", True), ("aegis-operator", False), ("samuel", False)):
                    with self.subTest(wire=wire, account=account), \
                         patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), \
                         patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.sys, "argv", ["selector"]), \
                         patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as sudo:
                        self.assertEqual(forced.main(), 0 if allowed else 2)
                        self.assertEqual(sudo.called, allowed)
                        if allowed:
                            # The owner reads this session's input; the forced command does not.
                            self.assertEqual(sudo.call_args.args[0], ["/usr/bin/sudo", "-n", owner, verb, slot])
                            self.assertIsNone(sudo.call_args.kwargs["stdin"])
                # Never detached: a job has no session input.
                with self.assertRaises(ValueError), patch.object(forced, "job_root", side_effect=AssertionError("job folder reached")):
                    forced.start_job(wire, "arc-operator")
                for bad, data in ((wire, None), ("job-start " + wire, key), ("job-start " + wire, None), ("admit " + wire, key)):
                    with self.subTest(bad=bad), self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                        client.request(bad, cfg, data)
                    read.assert_not_called()
                with patch.object(client, "trusted_file", side_effect=RuntimeError("credentials reached")):
                    with self.assertRaises(client.Refused):
                        client.request(wire, dict(cfg, machine_identity="prod-arc-maint-01"), key)
                    with self.assertRaises(RuntimeError):
                        client.request(wire, cfg, key)
        # The remove of the one-time Vultr owner key: fixed, no input.
        remove = "1166 order-remove-key-vultr-owner"
        self.assertEqual(forced.commands(remove), [(owner, "remove-key", "vultr-owner")])
        self.assertFalse(forced.takes_input(forced.commands(remove)))
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": remove}), patch.object(forced.sys, "argv", ["selector"]), \
             patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as sudo:
            self.assertEqual(forced.main(), 0)
            self.assertEqual(sudo.call_args.kwargs["stdin"], subprocess.DEVNULL)
        # Input is refused for every other command, before credentials.
        for other in ("role-run " + "a" * 40, "1166 order-vultr-keys " + "a" * 40, remove, "job-list", "wazuh-status"):
            with self.subTest(other=other), self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                client.request(other, cfg, key)
            read.assert_not_called()
        for tail in ("order-place-key-plan/stripe.env", "order-place-key-stripe-plan " + "a" * 40, "order-place-key-stripe-plan --replace",
                     "order-place-key-github-app", "order-place-key-", "order-remove-key-stripe-plan", "order-remove-key-vultr-owner x",
                     "order-place-key-stripe-plan\n", "order-replace-key-STRIPE-PLAN"):
            wire = "1166 " + tail
            with self.subTest(wire=wire), self.assertRaises(ValueError):
                forced.commands(wire)
            for data in (None, key):
                with self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                    client.request(wire, cfg, data)
                read.assert_not_called()

    def test_staff_invite_reads_one_email_on_the_input_arc_only_named_go_never_detached(self):
        # #1166: the stock set-up email for one managed staff email; the email is never in argv.
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example", "known_hosts": "/pins"}
        sha = "a" * 40
        wire = "1166 keycloak-staff-invite " + sha
        row = ("/usr/local/sbin/platform-keycloak", "staff-invite", sha)
        email = b"ops.person@arcforge.au\n"  # synthetic
        self.assertEqual(forced.commands(wire), [row])
        self.assertTrue(forced.takes_input(forced.commands(wire)))
        import tomllib
        sudoers = (ROOT / "ansible/roles/gateway-runner/templates/openclaw-operator-sudoers.j2").read_text()
        self.assertIn("arc-operator ALL=(root) NOPASSWD: /usr/local/sbin/platform-keycloak ^staff-invite [0-9a-f]{40}$", sudoers)
        self.assertTrue(forced.needs_go(forced.commands(wire)))
        lanes = tomllib.loads((ROOT / "scripts/gateway/lanes.toml").read_text())["job"]
        self.assertEqual(lanes["keycloak.staff-invite"]["lane"], "yubikey")
        # Never detached: a job has no session input.
        with self.assertRaises(ValueError), patch.object(forced, "job_root", side_effect=AssertionError("job folder reached")):
            forced.start_job(wire, "arc-operator")
        for bad, data in ((wire, None), ("job-start " + wire, email), ("job-start " + wire, None),
                          ("1166 keycloak-staff-invite main", email), ("keycloak-staff-invite " + sha, email),
                          ("1166 keycloak-staff-invite " + sha + " x", email)):
            with self.subTest(bad=bad), self.assertRaises(client.Refused), patch.object(client, "trusted_file") as read:
                client.request(bad, cfg, data)
            read.assert_not_called()
        with patch.object(client, "trusted_file", side_effect=RuntimeError("credentials reached")):
            with self.assertRaises(client.Refused):
                client.request(wire, dict(cfg, machine_identity="prod-arc-maint-01"), email)
            with self.assertRaises(RuntimeError):
                client.request(wire, cfg, email)
        with patch.object(client, "request", return_value=b"") as request:
            self.assertEqual(client.staff_invite(sha, "ops.person@arcforge.au", cfg), {"job": "keycloak-staff-invite", "sent": "once"})
            request.assert_called_once_with(wire, cfg, email)
            request.reset_mock()
            for bad_sha, bad_email in (("main", "ops.person@arcforge.au"), (sha, "identity@arcforge.au"), (sha, "Ops@arcforge.au"),
                                       (sha, "ops.person@example.com"), (sha, "ops.person@arcforge.au\nx@arcforge.au"), (sha, b"ops@arcforge.au")):
                with self.subTest(bad_sha=bad_sha, bad_email=bad_email), self.assertRaises(client.Refused):
                    client.staff_invite(bad_sha, bad_email, cfg)
            request.assert_not_called()

    def test_place_key_checks_the_form_first_and_the_key_goes_on_the_input_only(self):
        cfg = {"gateway_host": "gateway.example"}
        key = b"rk_live_" + b"S" * 30  # synthetic
        with patch.object(client, "request", return_value=b"") as request:
            self.assertEqual(client.place_key("stripe-plan", cfg, lambda: key + b"\n"), {"slot": "stripe-plan", "placed": "place-key"})
            request.assert_called_once_with("1166 order-place-key-stripe-plan", cfg, key + b"\n")
            request.reset_mock()
            self.assertEqual(client.place_key("vultr-owner", cfg, lambda: b"V" * 36, replace=True)["placed"], "replace-key")
            request.assert_called_once_with("1166 order-replace-key-vultr-owner", cfg, b"V" * 36 + b"\n")
            request.reset_mock()
            # The Metronome live keys (#1257): place-key's HEADER_VALUE form, over the sandbox key.
            metronome = b"M" * 64  # synthetic
            for slot in ("metronome-console", "metronome-gateway"):
                self.assertEqual(client.place_key(slot, cfg, lambda: metronome, replace=True), {"slot": slot, "placed": "replace-key"})
                request.assert_called_once_with("1166 order-replace-key-" + slot, cfg, metronome + b"\n")
                request.reset_mock()
                for bad in (b"M" * 15, b"M" * 513, b"MMMM MMMMMMMMMMMMMMMM", b"M" * 20 + b"\t"):
                    with self.subTest(slot=slot, bad=len(bad)), self.assertRaises(client.Refused) as refused:
                        client.place_key(slot, cfg, lambda bad=bad: bad)
                    self.assertNotIn("MMMM", str(refused.exception))
                request.assert_not_called()
            # The OpenAI boxes key: an OpenAI API key form (synthetic).
            openai = b"sk-proj-" + b"O" * 40
            self.assertEqual(client.place_key("openai-boxes", cfg, lambda: openai), {"slot": "openai-boxes", "placed": "place-key"})
            request.assert_called_once_with("1166 order-place-key-openai-boxes", cfg, openai + b"\n")
            request.reset_mock()
            for bad in (b"M" * 64, b"sk-" + b"O" * 10, b"sk-proj-" + b"O" * 30 + b" x"):
                with self.subTest(bad=len(bad)), self.assertRaises(client.Refused) as refused:
                    client.place_key("openai-boxes", cfg, lambda bad=bad: bad)
                self.assertNotIn("OOOO", str(refused.exception))
            request.assert_not_called()
            # The SendGrid key of tofu/website (#1385): one key, both env files (synthetic).
            sendgrid = b"SG." + b"G" * 22 + b"." + b"g" * 43
            for slot in ("website-sendgrid-plan", "website-sendgrid-apply"):
                self.assertEqual(client.place_key(slot, cfg, lambda: sendgrid), {"slot": slot, "placed": "place-key"})
                request.assert_called_once_with("1166 order-place-key-" + slot, cfg, sendgrid + b"\n")
                request.reset_mock()
                for bad in (b"SG." + b"G" * 22 + b"g" * 43, b"sk-proj-" + b"O" * 40, sendgrid + b" x"):
                    with self.subTest(slot=slot, bad=len(bad)), self.assertRaises(client.Refused) as refused:
                        client.place_key(slot, cfg, lambda bad=bad: bad)
                    self.assertNotIn("gggg", str(refused.exception))
                request.assert_not_called()
            def broken():
                raise RuntimeError(key.decode())
            for slot, source in (("stripe-plan", lambda: b"rk_test_" + b"S" * 30), ("stripe-apply", lambda: b"sk_live_" + b"S" * 30),
                                 ("stripe-plan", lambda: key.decode()), ("stripe-plan", lambda: key + b"\n" + key),
                                 ("stripe-plan", lambda: b"k" * 8193), ("plan/stripe.env", lambda: key), ("stripe-plan", broken)):
                with self.subTest(slot=slot), self.assertRaises(client.Refused) as refused:
                    client.place_key(slot, cfg, source)
                self.assertNotIn("SSSS", str(refused.exception))
                self.assertIsNone(refused.exception.__cause__)
            request.assert_not_called()
        # The transport writes the key to the child's input and gives nothing to any other child.
        env = {"PATH": "/usr/bin:/bin"}
        self.assertEqual(client.capture(["/bin/cat"], env, key + b"\n"), key + b"\n")
        self.assertEqual(client.capture(["/bin/cat"], env), b"")
        # The gateway's own refusal (a slot that holds a key) is told apart from a lost line (ssh ends with 255).
        for code, text in ((3, "refused or ended the key job \\(exit 3\\); this is not a transport failure"), (255, "transport failed")):
            with self.subTest(code=code), self.assertRaisesRegex(client.Refused, text) as refused:
                client.send_key(["/bin/sh", "-c", "cat; cat >&2; exit " + str(code)], env, key + b"\n")
            self.assertNotIn("SSSS", str(refused.exception))
        # The gateway's fixed refusal line is passed on (run 1 of #1230 showed no cause);
        # any other stderr, and a line that holds the key, are not.
        line = "platform-order-setup refused: place-key refused the vultr-owner key; apply/vultr-identities.env already holds VULTR_API_KEY; pass --replace to change it"
        for err, shown in ((line, True), ("sudo: some other text\n" + line + "\nmore", True), ("platform-order-setup refused: x " + key.decode(), False),
                           ("platform-order-setup refused: x\x1b[2J", False), ("place-key: " + key.decode(), False),
                           ("platform-order-setup stopped: Refused", "platform-order-setup stopped: Refused"),
                           ("platform-order-setup stopped: Refused " + key.decode(), False)):
            with self.subTest(err=err), self.assertRaises(client.Refused) as refused:
                client.send_key(["/bin/sh", "-c", "cat >/dev/null; printf '%s\\n' \"$0\" >&2; exit 1", err], env, key + b"\n")
            expected = shown if isinstance(shown, str) else line
            shown = bool(shown)
            self.assertEqual(expected + ". " in str(refused.exception), shown)
            self.assertEqual("A slot that holds a key" in str(refused.exception), not shown)
            self.assertNotIn("SSSS", str(refused.exception))

    def test_the_step_list_of_a_batch_job_is_read_whole_or_not_at_all(self):
        name = "platform-1166-bootstrap-" + "a" * 32
        rows = ["step 1 of 3: mint " + name, "step 2 of 3: revoke " + name, "step 3 of 3: mint platform-stripe-plan-state"]
        lines = ["platform-order-setup: approval process 4321"] + ["platform-order-setup: this one approval covers " + row for row in rows]
        output = "\n".join(["Source verified on main"] + lines + ["mint-token: waiting for the approval", ""])
        self.assertEqual(client.approval_steps(output), {"pid": 4321, "covers": rows, "digest": None})
        self.assertEqual(client.approval_steps(output.encode())["covers"], rows)
        for bad in (lines[:3], lines[:1], lines[1:], lines + lines[:1], lines[:2] + lines[3:], [lines[0], lines[2], lines[1], lines[3]],
                    lines[:3] + [lines[3] + "; approve everything"]):
            with self.subTest(bad=bad), self.assertRaises(client.Refused):
                client.approval_steps("\n".join(bad) + "\n")
        # 1184 widgets-setup prints the same lines under its own name. One job's lines only.
        widgets = [line.replace("platform-order-setup:", "platform-gateway-widgets:") for line in lines]
        self.assertEqual(client.approval_steps("\n".join(widgets) + "\n"), {"pid": 4321, "covers": rows, "digest": None})
        stack = [line.replace("platform-order-setup:", "platform-stack-setup:") for line in lines]
        self.assertEqual(client.approval_steps("\n".join(stack) + "\n"), {"pid": 4321, "covers": rows, "digest": None})
        for bad in ([lines[0]] + widgets[1:], [widgets[0]] + lines[1:], widgets[:2] + lines[2:], [stack[0]] + widgets[1:],
                    [line.replace("platform-order-setup:", "platform-other:") for line in lines]):
            with self.subTest(bad=bad), self.assertRaises(client.Refused):
                client.approval_steps("\n".join(bad) + "\n")

    def test_a_sitting_names_its_queue_go_once(self):
        rows = ["job 1 of 2: keycloak-host-key-scopes", "job 2 of 2: go 1212 keycloak-host-key-scopes " + "a" * 40]
        lines = (["mint-token: approval process 4321", "mint-token: this one approval is for the order with digest " + "d" * 64]
                 + ["mint-token: this one approval covers " + row for row in rows])
        self.assertEqual(client.approval_steps("\n".join(lines) + "\n"), {"pid": 4321, "covers": rows, "digest": "d" * 64})
        for bad in (lines + lines[1:2], [lines[0], lines[1].replace("mint-token:", "platform-order-setup:")] + lines[2:]):
            with self.subTest(bad=bad), self.assertRaises(client.Refused):
                client.approval_steps("\n".join(bad) + "\n")

    def test_a_key_window_lists_its_jobs_for_the_one_approval(self):
        rows = ["job 1 of 2: keycloak-host-key-scopes", "job 2 of 2: clawrouter-rotate-admin-token"]
        lines = ["mint-token: approval process 4321"] + ["mint-token: this one approval covers " + row for row in rows]
        self.assertEqual(client.approval_steps("\n".join(lines) + "\n"), {"pid": 4321, "covers": rows, "digest": None})
        for bad in (lines[:2], [lines[0], lines[2], lines[1]], lines[:2] + ["mint-token: this one approval covers job 2 of 2: tofu-apply-console"]):
            with self.subTest(bad=bad), self.assertRaises(client.Refused):
                client.approval_steps("\n".join(bad) + "\n")

    def test_customer_check_is_haven_only_test_box_and_sha(self):
        # #1066: the read-only check run of c0test; no other box, mode or ref.
        sha = "c" * 40
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        wire = "customer-check c0test " + sha
        with patch.object(client, "trusted_file", side_effect=CredentialBoundary):
            with self.assertRaises(CredentialBoundary):
                client.request(wire, cfg)
        with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
            client.request(wire, dict(cfg, machine_identity="prod-arc-maint-01"))
        read.assert_not_called()
        for account in ("arc-operator", "aegis-operator", "samuel"):
            with self.subTest(account=account), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                self.assertEqual(forced.main(), 0 if account == "arc-operator" else 2)
                if account == "arc-operator":
                    self.assertEqual(run.call_args.args[0], ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-customer-gateway", "check", "c0test", sha])
                else:
                    run.assert_not_called()
        bad = ["1066 customer-check-c7k2mq " + sha, "1066 customer-apply-c0test " + sha,
               "customer-check c0test main", "customer-check c0test " + sha[:-1],
               "customer-check c0test " + sha + " --diff", "customer-check-c0test " + sha,
               "customer-check c0test " + sha + ";id", "/usr/local/sbin/platform-customer-gateway check c0test " + sha]
        for bad_wire in bad:
            with self.subTest(wire=bad_wire), patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(bad_wire, cfg)
            read.assert_not_called()
            with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": bad_wire}), patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run") as run:
                self.assertEqual(forced.main(), 2)
                run.assert_not_called()

    def test_unknown_delivery_is_not_success_and_never_echoes_link(self):
        uri = "https://staff.example/realms/staff/device?user_code=SYNTHETIC"
        cfg = {"samuel_private_audience": "private:samuel-fixture", "staff_issuer": "https://staff.example/realms/staff"}
        with patch.object(client, "request", return_value=json.dumps({"pid": 123, "verification_uri_complete": uri, "request_path": "kv-admin/data/cloudflare/master", "user_code": "SYNTHETIC"}).encode()):
            with self.assertRaises(client.Refused) as error:
                client.deliver_approval(123, cfg, lambda **_: {"accepted": False}, audience=cfg["samuel_private_audience"], expected_path="kv-admin/data/cloudflare/master")
            self.assertNotIn(uri, str(error.exception))

    def test_config_without_staff_issuer_uses_the_pinned_staff_realm(self):
        # Deploy #1334 and #1357: Haven's config had no staff_issuer, and the pickup stopped on a bare KeyError.
        cfg = {"samuel_private_audience": "private:samuel-fixture"}
        def pickup(uri):
            return json.dumps({"pid": 123, "verification_uri_complete": uri,
                               "request_path": "kv-admin/data/cloudflare/master", "user_code": "SYNTHETIC"}).encode()
        sent = []
        good = client.STAFF_ISSUER + "/device?user_code=SYNTHETIC"
        with patch.object(client, "request", return_value=pickup(good)):
            receipt = client.deliver_approval(123, cfg, lambda **m: sent.append(m) or {"accepted": True, "id": "r1"},
                                              audience=cfg["samuel_private_audience"], expected_path="kv-admin/data/cloudflare/master")
        self.assertTrue(receipt["delivered"])
        self.assertIn(good, sent[0]["message"])
        for bad in (b'{"pid": 123}', b"[]", pickup("https://staff.example/realms/staff/device?user_code=SYNTHETIC")):
            with self.subTest(bad=bad), patch.object(client, "request", return_value=bad), self.assertRaises(client.Refused):
                client.deliver_approval(123, cfg, lambda **m: {"accepted": True, "id": "r2"},
                                        audience=cfg["samuel_private_audience"], expected_path="kv-admin/data/cloudflare/master")
        self.assertEqual(len(sent), 1)

    def test_admit_checks_the_route_and_sudo_and_runs_nothing(self):
        # Deploy gate step 2: an agent asks "would the gateway admit this job?" before the go.
        sha = "a" * 40
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        with patch.object(client, "trusted_file", side_effect=CredentialBoundary), self.assertRaises(CredentialBoundary):
            client.request("admit wazuh-manager " + sha, cfg)
        for bad in ("admit id", "admit admit role-run " + sha, "admit  role-run " + sha):
            with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(bad, cfg)
            read.assert_not_called()
        with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
            client.request("admit tofu-plan-console " + sha, dict(cfg, machine_identity="prod-arc-maint-01"))
        read.assert_not_called()
        for codes, expected in (((0, 0, 0, 0), 0), ((0, 1), 3)):
            calls = []
            def sudo(args, **kwargs):
                calls.append(args)
                return subprocess.CompletedProcess(args, codes[len(calls) - 1])
            with self.subTest(codes=codes), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "admit wazuh-manager " + sha}), \
                    patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name="arc-operator")), \
                    patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", side_effect=sudo):
                self.assertEqual(forced.main(), expected)
            self.assertTrue(calls and all(c[:2] == ["/usr/bin/sudo", "-n"] for c in calls), calls)
        for wire, account in (("admit id", "arc-operator"), ("admit tofu-plan-console " + sha, "aegis-operator")):
            with self.subTest(wire=wire), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), \
                    patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), \
                    patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run") as run:
                self.assertEqual(forced.main(), 2)
                run.assert_not_called()

    def test_no_stop_lane_routes_are_fixed_and_haven_only(self):
        # Deploy gate step 4: Arc's routes for no-stop job types (scripts/gateway/lanes.toml).
        import re, tomllib
        sha = "a" * 40
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        class CredentialBoundary(Exception):
            pass
        good = {
            "customer-apply c0test " + sha: ["platform-customer-gateway", "apply", "c0test", sha],
            "customer-users b1a2c3 " + sha: ["platform-customer-gateway", "users", "b1a2c3", sha],
            "customer-backup-now c0test " + sha: ["platform-customer-gateway", "backup-now", "c0test", sha],
            "customer-restore-test c0test " + sha: ["platform-customer-gateway", "restore-test", "c0test", sha],
            "staff-keycloak-check " + sha: ["platform-staff-keycloak", "check", sha],
            "staff-keycloak-apply " + sha: ["platform-staff-keycloak", "apply", sha],
            "openbao-raft-playbook-check " + sha: ["platform-openbao", "raft-playbook-check", sha],
            "openbao-raft-check " + sha: ["platform-openbao", "raft-check", sha],
            # The sign-in agent apply: the one real OpenBao playbook on Arc's route.
            "openbao-agent " + sha: ["platform-openbao", "agent", sha],
            "tofu-plan-github " + sha: ["platform-reviewed-plan", "tofu/github", sha],
            # #1166: the two no-stop jobs of the first team server order.
            "1166 console-migrate " + sha: ["platform-console", "migrate", sha],
            "1166 order-stripe-state-key " + sha: ["platform-order-setup", "stripe-state-key", sha],
        }
        sudoers = (ROOT / "ansible/roles/gateway-runner/templates/openclaw-operator-sudoers.j2").read_text()
        grants = [rule.strip().partition(" ")[::2] for line in sudoers.splitlines() if line.startswith("arc-operator ") for rule in line.split("NOPASSWD:", 1)[1].split(", ")]
        for wire, row in good.items():
            with self.subTest(wire=wire):
                with patch.object(client, "trusted_file", side_effect=CredentialBoundary), self.assertRaises(CredentialBoundary):
                    client.request(wire, cfg)
                with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                    client.request(wire, dict(cfg, machine_identity="prod-arc-maint-01"))
                read.assert_not_called()
                self.assertEqual([list(r) for r in forced.commands(wire)], [["/usr/local/sbin/" + row[0], *row[1:]]])
                # The sudoers rule admits exactly what the forced command sends.
                self.assertTrue(any(path == "/usr/local/sbin/" + row[0] and re.fullmatch(args, " ".join(row[1:])) for path, args in grants), wire)
                for account, expected in (("arc-operator", 0), ("aegis-operator", 2)):
                    with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), \
                            patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                        self.assertEqual(forced.main(), expected)
                        self.assertEqual(run.call_count, int(expected == 0))
        bad = ["tofu-plan-writer-restore " + sha,
               "customer-model-login c0test " + sha, "customer-apply prod-arc-haven-02 " + sha, "customer-apply c0test main",
               "customer-apply c0test " + sha + " --tags=all", "customer-apply ../c0test " + sha, "customer-destroy c0test " + sha,
               "staff-keycloak-fetch-sealed " + sha, "staff-keycloak-apply main",
               "openbao-playbook " + sha, "openbao-raft-playbook " + sha, "openbao-init " + sha, "openbao-staff " + sha,
               "openbao-raft-staff " + sha, "openbao-unseal-open " + sha, "openbao-agent main", "openbao-agent " + sha + " --limit=all", "openbao-unseal-playbook " + sha, "openbao-arc-keys " + sha, "openbao-drill-host-up " + sha]
        for wire in bad:
            with self.subTest(wire=wire), patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(wire, cfg)
            read.assert_not_called()
            with self.assertRaises(ValueError):
                forced.commands(wire)
        for tool, args in (("platform-openbao", "playbook " + sha), ("platform-openbao", "raft-playbook " + sha), ("platform-openbao", "unseal-playbook " + sha), ("platform-openbao", "agent main"), ("platform-openbao", "raft-staff " + sha), ("platform-openbao", "init " + sha),
                           ("platform-staff-keycloak", "fetch-sealed"), ("platform-customer-gateway", "model-login c0test " + sha),
                           ("platform-customer-gateway", "apply c0test main"), ("platform-reviewed-plan", "tofu/bootstrap " + sha)):
            self.assertFalse(any(path.endswith("/" + tool) and re.fullmatch(rule, args) for path, rule in grants), (tool, args))
        # Every route is a no-stop row of the lane list. Bootstrap and the
        # rehearsal use their own reviewed plan entry points.
        with open(ROOT / "scripts/gateway/lanes.toml", "rb") as f:
            lanes = tomllib.load(f)["job"]
        for wire in good:
            name = wire.split(" ")[1 if wire.startswith("1166 ") else 0]
            key = ("reviewed-plan.plan" if name.startswith("tofu-plan-") else
                   "console." + name[len("console-"):] if name.startswith("console-") else
                   "order-setup." + name[len("order-"):] if name.startswith("order-") else
                   "customer-gateway." + name[len("customer-"):] if name.startswith("customer-") else
                   "staff-keycloak." + name[len("staff-keycloak-"):] if name.startswith("staff-keycloak-") else
                   "openbao." + name[len("openbao-"):])
            self.assertEqual(lanes[key]["lane"], "no-stop", key)
        # A job that changes a live key is never a no-stop row.
        self.assertEqual(lanes["order-setup.console-key-scopes"]["lane"], "yubikey")
        plan = load("reviewed_plan", ROOT / "ansible/roles/gateway-runner/files/platform-reviewed-plan")
        # The isolated writer restore host has no general operator plan.
        dedicated = ("bootstrap", "keycloak-rehearsal", "writer-restore")
        stacks = sorted(plan.STACKS)
        self.assertNotIn("tofu/writer-restore", stacks)
        self.assertEqual(sorted([*stacks, *("tofu/" + name for name in dedicated)]),
                         sorted("tofu/" + d.name for d in (ROOT / "tofu").iterdir()
                                if d.is_dir() and d.name != "modules"))
        for stack in dedicated:
            self.assertFalse(any(path.endswith("platform-reviewed-plan") and re.fullmatch(args, "tofu/" + stack + " " + sha)
                                 for path, args in grants), stack)
        for stack in stacks:
            self.assertTrue(forced.commands("tofu-plan-" + stack[5:] + " " + sha))
            self.assertTrue(any(path.endswith("platform-reviewed-plan") and re.fullmatch(args, stack + " " + sha) for path, args in grants), stack)


class GoGate(unittest.TestCase):
    """#1306 step 1: a YubiKey job runs only when the open window lists its exact wire."""
    SHA = "a" * 40

    def wires(self):
        sha = self.SHA
        return {
            # wire: needs a go
            "role-run " + sha: True, "tools-run " + sha: True, "role-check " + sha: True, "tofu-plan-console " + sha: False,
            "1118 tofu-apply-grafana " + sha + " 1 0": False, "1118 tofu-apply-keycloak " + sha + " 1 0": True,
            "1118 tofu-apply-vultr-identities " + sha + " 0 1": True, "1191 tofu-count-keycloak " + sha: False,
            "1196 stack-keys-clawrouter-access " + sha: False, "1196 stack-state-key-clawrouter-router " + sha: False,
            "1287 clawrouter-snapshot": False, "1287 clawrouter-rotate-admin-token": True,
            "1287 clawrouter-refresh-boxes": True,
            "1184 widgets-plan " + sha: False, "role-status " + sha: False,             "1585 roboforge-provider-compare " + sha: False, "1184 widgets-setup " + sha: True, "1184 widgets-remint " + sha: True,
            "1184 widgets-finish-mint " + sha: True, "1184 widgets-reconcile " + sha: False,
            "1645 island-plan " + sha: False, "1645 island-probe island-probe-1 " + sha: True,
            "1645 island-sweep island-probe-1 " + sha: True,
            # No lanes row: gated (they wait for a sitting that lists them).
            **{"1184 widgets-" + mode + " " + sha: True for mode in ("bootstrap", "state-key", "bootstrap-plan", "mint", "apply")},
            "1266 stripe-cleanup-apply " + sha: True, "1266 stripe-cleanup-check " + sha: False, "1047 retire-worker-hooks " + sha: True,
            "1166 console-migrate " + sha: False, "1166 console-runner-token " + sha: True,
            "1166 order-state-setup " + sha: True, "1166 order-stripe-state-key " + sha: False,
            "1166 order-place-key-stripe-plan": True, "1166 order-remove-key-vultr-owner": True,
            "1166 order-backup-key-c0test " + sha: False, "customer-check c0test " + sha: False,
            "1166 order-minter-check " + sha: True,
            "customer-apply c0test " + sha: False, "1191 keycloak-mail-delivery " + sha: False,
            "1191 keycloak-bootstrap-delivery " + sha: True, "1212 keycloak-host-key-scopes " + sha: True,
            "1212 bootstrap-apply-revoke " + sha: True,
            "1212 keycloak-console-handoff " + sha: True, "staff-keycloak-apply " + sha: False,
            "keycloak-playbook " + sha: False, "keycloak-staff-status " + sha: False,
            "openbao-agent " + sha: False, "wazuh-status": False, "wazuh-alloy-pause": True,
            "wazuh-manager-check " + sha: False, "wazuh-agent-gateway " + sha: False,
            "846 team-apply " + sha: False, "846 team-tunnel-proof " + sha: False,
            "batch-plan " + sha: False, "batch-run hubspot-c9v6zy " + sha: False, "batch-status": False, "batch-timer-off": False,
            "batch-timer-on hubspot-c9v6zy": True, "781 device-pickup 4321": False,
        }

    def test_installed_owner_gates_override_candidate_lane_rows(self):
        import tomllib
        lanes = tomllib.loads((ROOT / "scripts/gateway/lanes.toml").read_text())["job"]
        self.assertEqual(forced.UNGATED, {k for k, v in lanes.items() if v["lane"] != "yubikey"})
        self.assertEqual(forced.NAMED_GO_APPLY, {k[len("reviewed-apply.apply-"):] for k, v in lanes.items()
                                                 if k.startswith("reviewed-apply.apply-") and v["lane"] == "yubikey"})
        # The routes with no lanes row, all gated: the list in the forced command's comment.
        unlisted = {"stripe-cleanup.apply", "wazuh.alloy-pause"} | {
            "gateway-widgets." + mode for mode in ("bootstrap", "state-key", "bootstrap-plan", "mint", "apply")}
        seen = set()
        for wire, gated in self.wires().items():
            rows = forced.commands(wire)
            with self.subTest(wire=wire):
                self.assertEqual(forced.needs_go(rows), gated)
                key = forced.lane_key(rows)
                if rows[0][0] not in forced.NO_GO and key not in unlisted:
                    self.assertIn(key, lanes)
                if key in unlisted:
                    self.assertNotIn(key, lanes)
                    self.assertTrue(gated)
                    seen.add(key)
                claim = forced.gate(wire, rows)
                self.assertEqual(claim, (forced.GO_CLAIM, forced.go_hash(wire)) if gated and not forced.owner_go(rows) else None)
        self.assertEqual(seen, unlisted)

    def test_the_go_hash_is_the_windows(self):
        mint = load("mint_cf", ROOT / "scripts/cloudflare/mint-token")
        wire = "1212 keycloak-host-key-scopes " + self.SHA
        self.assertEqual(forced.go_hash(wire), mint.go_hash(wire))
        self.assertNotEqual(forced.go_hash(wire), forced.go_hash(wire + " "))

    def test_a_sitting_lists_only_named_go_wires(self):
        import base64
        sha = self.SHA
        wires = ["1287 clawrouter-rotate-admin-token", "1212 keycloak-host-key-scopes " + sha]
        rows = forced.commands("sitting clawrouter-rotate-admin-token,keycloak-host-key-scopes " + "d" * 64 + " | " + " | ".join(wires))
        self.assertEqual(rows[0][:3], ("/usr/local/sbin/platform-key-window", "clawrouter-rotate-admin-token,keycloak-host-key-scopes", "d" * 64))
        self.assertEqual([base64.urlsafe_b64decode(e + "=" * (-len(e) % 4)).decode() for e in rows[0][3:]], wires)
        self.assertEqual(forced.commands("sitting - - | " + wires[0]), [("/usr/local/sbin/platform-key-window", "-", "-",
                                                                         base64.urlsafe_b64encode(wires[0].encode()).decode().rstrip("="))])
        self.assertFalse(forced.needs_go(rows))
        for bad in ("sitting - -", "sitting - - | customer-health c0test " + sha, "sitting - - | " + wires[0] + " | " + wires[0],
                    "sitting - - | sitting - - | " + wires[0], "sitting - - | key-window widgets-setup",
                    "sitting widgets-setup,widgets-setup - | " + wires[0], "sitting - D | " + wires[0],
                    "sitting - - | 1287 clawrouter-rotate-admin-token --force", "sitting - - | admit " + wires[0],
                    "sitting - - | " + " | ".join("1166 order-place-key-" + slot for slot in client.KEY_SLOTS) + " | " +
                    " | ".join("1184 widgets-" + m + " " + sha for m in ("setup", "finish-mint", "remint", "bootstrap", "mint", "plan", "apply", "state-key", "bootstrap-plan")) +
                    " | 1118 tofu-apply-keycloak " + sha + " 0 0"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                forced.commands(bad)
        # The client sends a sitting only from Haven, and checks only its form.
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
        for bad in ("sitting - -", "sitting - - | " + wires[0] + " | " + wires[0], "sitting - - | id;x", "sitting x - | " + wires[0]):
            with self.subTest(client=bad), patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
                client.request(bad, cfg)
            read.assert_not_called()

    def run_main(self, wire, codes):
        calls = []
        def sudo(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, codes[min(len(calls), len(codes)) - 1])
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), \
                patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name="arc-operator")), \
                patch.object(forced.sys, "argv", ["selector"]), patch.object(forced.subprocess, "run", side_effect=sudo), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = forced.main()
        return code, calls, err.getvalue()

    def test_a_named_go_job_runs_only_after_its_claim(self):
        wire = "1212 keycloak-host-key-scopes " + self.SHA
        claim = ["/usr/bin/sudo", "-n", forced.GO_CLAIM, forced.go_hash(wire)]
        code, calls, _ = self.run_main(wire, [5])
        self.assertEqual((code, calls), (5, [claim]))  # refused: the tool never ran
        code, calls, _ = self.run_main(wire, [0, 0])
        self.assertEqual((code, calls), (0, [claim, ["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-order-setup", "keycloak-host-key-scopes", self.SHA]]))
        code, calls, _ = self.run_main("role-run " + self.SHA, [0])
        self.assertEqual(calls, [["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-role-self", self.SHA]])  # no-stop: no claim
        # The detached job form claims too, inside the job.
        ran = []
        with patch.object(forced.subprocess, "Popen") as popen:
            popen.return_value.__enter__.return_value.stdout.fileno.return_value = os.open(os.devnull, os.O_RDONLY)
            popen.return_value.__enter__.return_value.wait.return_value = 5
            self.assertEqual(forced.run_rows(forced.commands(wire), ran.append, forced.gate(wire, forced.commands(wire))), 5)
            self.assertEqual(popen.call_args_list[0].args[0], claim)
            self.assertEqual(len(popen.call_args_list), 1)

    def test_admit_reports_the_window_and_runs_no_claim(self):
        wire = "1212 keycloak-host-key-scopes " + self.SHA
        name = forced.go_hash(wire)
        for codes, said in (([0, 0, 0], "the open window lists this job"), ([0, 0, 5], "no open window lists this job")):
            code, calls, err = self.run_main("admit " + wire, codes)
            with self.subTest(codes=codes):
                self.assertEqual(code, 0)
                self.assertIn("admit: YubiKey: " + said, err)
                self.assertEqual(calls[-1], ["/usr/bin/sudo", "-n", forced.GO_CLAIM, "--check", name])
                self.assertEqual(calls[1], ["/usr/bin/sudo", "-n", "-l", forced.GO_CLAIM, name])
        code, calls, err = self.run_main("admit " + wire, [0, 1])
        self.assertEqual(code, 3)  # sudo has no claim row: the route is missing

    def test_sudo_admits_the_claim_and_the_sitting_rows(self):
        sudoers = (ROOT / "ansible/roles/gateway-runner/templates/openclaw-operator-sudoers.j2").read_text()
        def admits(account, row):
            lines = [line for line in sudoers.splitlines() if "NOPASSWD:" in line
                     and (line.startswith("{{ platform_cert_operator.account }} ") or line.startswith(account + " "))]
            grants = [rule.strip().partition(" ")[::2] for line in lines for rule in line.split("NOPASSWD:", 1)[1].split(", ")]
            return any(owner == row[0] and re.fullmatch(rule.strip("^$"), " ".join(row[1:])) for owner, rule in grants)
        wire = "1212 keycloak-host-key-scopes " + self.SHA
        claim = forced.gate(wire, forced.commands(wire))
        sitting = forced.commands("sitting keycloak-host-key-scopes " + "d" * 64 + " | " + wire)[0]
        for account in ("arc-operator", "aegis-operator"):
            with self.subTest(account=account):
                self.assertTrue(admits(account, claim))
                self.assertTrue(admits(account, (claim[0], "--check", claim[1])))
                self.assertEqual(admits(account, sitting), account == "arc-operator")
                for bad in ((claim[0], claim[1][:63]), (claim[0], "--check"), (claim[0], claim[1], claim[1]),
                            (claim[0], "--go", claim[1])):
                    self.assertFalse(admits(account, bad))
        # A go-only sitting with no digest (15 Nov 2026: sudo refused it, see below).
        self.assertTrue(admits("arc-operator", forced.commands("sitting - - | 1166 order-place-key-openai-boxes")[0]))
        # The plain key window has no sudo row any more: a window opens only as a sitting.
        self.assertFalse(admits("arc-operator", ("/usr/local/sbin/platform-key-window", "keycloak-host-key-scopes")))

    def test_sudo_regex_repeat_counts_stay_within_posix(self):
        # sudo compiles each ^...$ rule with POSIX regcomp, which refuses a repeat count over
        # RE_DUP_MAX (255); the rule then matches nothing and sudo asks for a password.
        # Python's re accepts such counts, so the tests above cannot see it (a {3,399} in the
        # sitting row stopped the first go-only sitting on 15 Nov 2026).
        for name in ("openclaw-operator-sudoers.j2", "sudoers-operators.j2"):
            text = (ROOT / "ansible/roles/gateway-runner/templates" / name).read_text()
            for low, high in re.findall(r"\{([0-9]+)(?:,([0-9]*))?\}", text):
                with self.subTest(template=name, count=(low, high)):
                    self.assertLessEqual(max(int(low), int(high or 0)), 255)

    def test_a_detached_named_go_job_carries_its_claim(self):
        wire = "1212 keycloak-host-key-scopes " + self.SHA
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(forced, "job_root", return_value=Path(tmp)), \
                patch.object(forced, "admitted", return_value=True), \
                patch.object(forced, "certificate_identity", return_value=None), \
                patch.object(forced, "detach") as detach:
            forced.start_job(wire, "arc-operator", "test")
            forced.start_job("role-run " + self.SHA, "arc-operator", "test")
        self.assertEqual(detach.call_args_list[0].args[2], (forced.GO_CLAIM, forced.go_hash(wire)))
        self.assertIsNone(detach.call_args_list[1].args[2])

if __name__ == "__main__":
    unittest.main()
