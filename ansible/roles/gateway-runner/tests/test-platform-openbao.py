#!/usr/bin/env python3
"""Offline tests for platform-openbao: python3 ansible/roles/gateway-runner/tests/test-platform-openbao.py"""
import contextlib
import importlib.machinery
import importlib.util
import json
import os
import stat
import subprocess
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "..", "files")
LIB = os.path.join(HERE, "..", "..", "..", "..", "scripts", "openbao", "lib.sh")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


po = load("platform_openbao", os.path.join(FILES, "platform-openbao"))
SHA = "a" * 40

# The bootstrap step as a fake script: writes one SOPS-shaped file to the
# folder that platform-openbao gives it, and leaves one file in the tree.
FAKE_BOOTSTRAP = """#!/bin/sh
set -e
umask 077
mkdir -p "$PLATFORM_OPENBAO_OUT/secrets/openbao"
printf 'seal_key_b64: ENC[x]\\nsops:\\n  age: []\\n' > "$PLATFORM_OPENBAO_OUT/secrets/openbao/seal-key.sops.yaml"
pwd > ran-in
"""


class PlatformOpenbaoTests(unittest.TestCase):
    def test_denied_source_owner_never_reaches_locks_or_candidate(self):
        rs, work = self.fake_role_self()
        rs.operation_requires_go.return_value = True
        rs.require_owner_go.side_effect = rs.Refused("exact source key denied")
        with self.patched(rs, work), mock.patch.object(po.subprocess, "run") as run:
            self.assertEqual(po.main(["bootstrap", SHA]), 1)
        self.assertEqual(rs.locks, [])
        run.assert_not_called()

    def test_step_table_is_fixed(self):
        self.assertEqual(sorted(po.STEPS), ["agent", "agent-check", "arc-keys", "bootstrap", "drill", "drill-playbook", "drill-token-mint", "drill-token-revoke", "gate", "handoff-clear", "init", "playbook", "playbook-check", "raft-check", "raft-playbook", "raft-playbook-check", "raft-recover", "raft-staff", "revoke-stray-root", "seal-migrate", "snapshot-check", "staff", "transit-check",
                          "unseal-init", "unseal-open", "unseal-playbook", "unseal-playbook-check", "unseal-reset"])
        self.assertEqual(po.STEPS["drill-playbook"],
                         ("ansible", ["ansible-playbook", "-i", "inventory/drill.yml", "playbooks/openbao.yml"]))
        self.assertEqual(po.STEPS["raft-playbook"], ("ansible", ["ansible-playbook", "playbooks/openbao-raft.yml"]))
        self.assertEqual(po.STEPS["raft-check"], ("", ["scripts/openbao/raft-check.sh"]))
        self.assertEqual(po.STEPS["raft-staff"], ("", ["scripts/openbao/staff-setup.sh"]))
        self.assertNotIn("raft-rejoin-main", po.STEPS)  # retired after #1216: its step-down caused the outage
        self.assertEqual(po.STEPS["raft-recover"], ("", ["scripts/openbao/raft-recover.sh"]))
        self.assertEqual(po.STEPS["revoke-stray-root"], ("", ["scripts/openbao/staff-setup.sh", "--revoke-stray-root"]))
        self.assertNotIn("publish", po.STEPS)
        self.assertEqual(po.STEPS["playbook"], ("ansible", ["ansible-playbook", "playbooks/openbao.yml"]))
        self.assertEqual(po.STEPS["init"], ("", ["scripts/openbao/init.sh"]))
        self.assertEqual(po.STEPS["staff"], ("", ["scripts/openbao/staff-setup.sh"]))
        self.assertEqual(po.STEPS["agent"], ("ansible", ["ansible-playbook", "playbooks/openbao-agent.yml"]))
        self.assertEqual(po.STEPS["arc-keys"], ("", ["scripts/openbao/put-arc-keys.sh"]))
        self.assertEqual(po.STEPS["handoff-clear"], ("", ["scripts/openbao/clear-handoff.sh"]))
        self.assertEqual(po.STEPS["unseal-playbook"], ("ansible", ["ansible-playbook", "playbooks/openbao-unseal.yml"]))
        self.assertEqual(po.STEPS["unseal-init"], ("", ["scripts/openbao/unseal-init.sh"]))
        self.assertEqual(po.STEPS["unseal-open"], ("", ["scripts/openbao/unseal-open.sh"]))
        self.assertEqual(po.STEPS["unseal-reset"], ("", ["scripts/openbao/unseal-reset.sh"]))
        self.assertEqual(po.STEPS["seal-migrate"], ("", ["scripts/openbao/seal-migrate.sh"]))
        # Deploy gate step 2: a dry run for each playbook step, the same playbook in check mode.
        for step in ("playbook", "raft-playbook", "unseal-playbook", "agent"):
            self.assertEqual(po.STEPS[step + "-check"], (po.STEPS[step][0], [*po.STEPS[step][1], "--check", "--diff"]))

    def test_argv_takes_one_known_step_and_one_commit(self):
        with mock.patch.object(po.os, "geteuid", return_value=0):
            for argv in ([], ["init"], [SHA], ["shell", SHA], ["init", SHA[:39]], ["init", SHA, "-e"],
                         ["publish", "main"], ["../init", SHA], ["init", SHA.upper()]):
                with self.assertRaises(SystemExit, msg=argv):
                    po.main(argv)

    def test_root_only(self):
        with mock.patch.object(po.os, "geteuid", return_value=1000):
            with self.assertRaises(SystemExit):
                po.main(["init", SHA])

    def test_refused_when_the_commit_is_not_on_main(self):
        rs, work = self.fake_role_self(on_main_status="behind")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 1)
        self.assertFalse(os.path.exists(os.path.join(work, "out")))

    def test_staff_rejects_old_revision_and_missing_post_withdrawal_declaration(self):
        installed = load("fixture_role_self", os.path.join(FILES, "platform-role-self"))
        for step in ("staff", "raft-staff"):
            with tempfile.TemporaryDirectory() as folder:
                rs, work = self.fake_role_self()
                rs.Refused = installed.Refused
                rs.not_older = mock.Mock(side_effect=installed.Refused("older than installed"))
                rs.require_roboforge_staff_source = installed.require_roboforge_staff_source
                with (
                    self.patched(rs, work),
                    mock.patch.object(po.subprocess, "run") as run,
                    mock.patch.object(installed, "ROBOFORGE_WITHDRAWN", os.path.join(folder, "withdrawn")),
                ):
                    self.assertEqual(po.main([step, SHA]), 1)
                    rs.not_older.side_effect = None
                    withdrawal_source = os.path.join(folder, "scripts/openbao")
                    os.makedirs(withdrawal_source)
                    with open(os.path.join(withdrawal_source, "roboforge-withdrawn"), "w") as f:
                        f.write("prod-gw-c235hc-01\n")
                    installed.require_roboforge_staff_source(folder)
                    self.assertEqual(po.main([step, "b" * 40]), 1)
                    run.assert_not_called()

    def drill_host_calls(self, step, workspace, changes=None):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd[3:])
            out = workspace + "\n" if cmd[3:] == ["workspace", "show"] else json.dumps({"resource_changes": changes or []}) if cmd[3:4] == ["show"] else ""
            return subprocess.CompletedProcess(cmd, 0, stdout=out)
        with mock.patch.object(po.subprocess, "run", side_effect=run):
            rc = po.drill_host(step, "/tree", {})
        return rc, calls

    def test_the_drill_host_is_made_and_deleted_only_in_the_drill_workspace(self):
        rc, calls = self.drill_host_calls("drill-host-up", "drill")
        self.assertEqual(rc, 0)
        self.assertEqual(calls[1], ["workspace", "select", "-or-create", "drill"])
        self.assertEqual(calls[-1], ["apply", "-input=false", "drill.tfplan"])
        rc, calls = self.drill_host_calls("drill-host-down", "drill")
        self.assertEqual((rc, calls[1], calls[-1][0]), (0, ["workspace", "select", "drill"], "apply"))

    def test_drill_plan_refuses_other_hosts_and_replacements_before_apply(self):
        for address, actions in (("linode_instance.raft_node[\"prod-forge-openbao-2\"]", ["create"]),
                                 ("linode_instance.openbao", ["delete", "create"]),
                                 ("linode_firewall.unseal", ["create"])):
            with self.subTest(address=address), self.assertRaisesRegex(ValueError, "other than the drill host"):
                self.drill_host_calls("drill-host-up", "drill", [{"address":address,"change":{"actions":actions}}])

    def test_the_drill_host_step_never_changes_the_default_workspace(self):
        for step in po.DRILL_HOST:
            rc, calls = self.drill_host_calls(step, "default")
            self.assertEqual(rc, 1)
            self.assertNotIn(calls[-1][0], ("apply", "destroy"))

    def test_runs_the_fixed_step_in_the_tree_and_lists_the_files(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 0)
        # A role run alone; one OpenBao step at a time.
        self.assertEqual(rs.locks, [("openbao", False), ("gateway-role", True)])
        tree = os.path.join(work, "src", SHA)
        with open(os.path.join(tree, "ran-in")) as f:
            self.assertEqual(f.read().strip(), os.path.realpath(tree))
        out = os.path.join(work, "out", f"{SHA}-bootstrap")
        made = os.path.join(out, "secrets", "openbao", "seal-key.sops.yaml")
        self.assertTrue(os.path.isfile(made))
        # The source tree stays root-only; the encrypted output is readable.
        self.assertEqual(stat.S_IMODE(os.stat(tree).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o755)
        # The step runs under umask 077 (lib.sh); the operator must still
        # read the SOPS file and every folder above it.
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(made)).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(made).st_mode), 0o644)

    def test_the_step_gets_the_gateways_sops_key(self):
        # The playbook reads the seal key id with sops on the gateway
        # (Deploy #407): without SOPS_AGE_KEY_FILE, sops exits 128.
        rs, work = self.fake_role_self(extra="printf '%s' \"${SOPS_AGE_KEY_FILE:-}\" > key-env\n")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 0)
        with open(os.path.join(work, "src", SHA, "key-env")) as f:
            self.assertEqual(f.read(), "/etc/arcforge/secrets/sops/platform.agekey")

    def test_a_file_without_sops_metadata_stays_root_only_and_fails_the_step(self):
        rs, work = self.fake_role_self(extra="printf 'seal_key_b64: plain\\n' > \"$PLATFORM_OPENBAO_OUT/plain.yaml\"\n")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 1)
        plain = os.path.join(work, "out", f"{SHA}-bootstrap", "plain.yaml")
        self.assertEqual(stat.S_IMODE(os.stat(plain).st_mode), 0o600)

    def test_publish_opens_an_earlier_output_without_fetching(self):
        work = tempfile.mkdtemp()
        sops = os.path.join(work, "out", f"{SHA}-bootstrap", "secrets", "openbao")
        os.makedirs(sops, 0o700)
        os.chmod(os.path.join(work, "out", f"{SHA}-bootstrap", "secrets"), 0o700)
        made = os.path.join(sops, "seal-key.sops.yaml")
        with open(made, "w") as f:
            f.write("seal_key_b64: ENC[x]\nsops:\n  age: []\n")
        os.chmod(made, 0o600)
        os.symlink("/etc/shadow", os.path.join(sops, "link.sops.yaml"))
        with mock.patch.object(po, "load_role_self", side_effect=AssertionError("fetched")), \
                mock.patch.object(po, "WORK", work), \
                mock.patch.object(po.os, "geteuid", return_value=0):
            # The symlink is refused, never followed.
            self.assertEqual(po.main(["publish", SHA]), 1)
            os.unlink(os.path.join(sops, "link.sops.yaml"))
            self.assertEqual(po.main(["publish", SHA]), 0)
            self.assertEqual(po.main(["publish", "b" * 40]), 1)
        self.assertEqual(stat.S_IMODE(os.stat(sops).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(sops)).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(made).st_mode), 0o644)

    def test_open_pr_leaves_folders_the_operator_can_open(self):
        # lib.sh sets umask 077; install -D made the new folders 0700.
        out = tempfile.mkdtemp()
        sops = "secrets/tofu-state/prod-forge-openbao.sops.yaml"
        subprocess.run(["bash", "-c", '. "$1"; open_pr b t body "$2"', "_", LIB, sops], check=True,
                       env={**os.environ, "PLATFORM_OPENBAO_OUT": out}, stdout=subprocess.DEVNULL)
        for folder in ("secrets", "secrets/tofu-state"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(out, folder)).st_mode), 0o755, folder)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(out, sops)).st_mode), 0o644)

    def test_pending_drill_ciphertext_is_preserved_before_execution(self):
        rs, work = self.fake_role_self()
        credential = os.path.join(work, "out", f"{SHA}-drill-token-mint", "secrets", "openbao", "drill-transit-token.sops.yaml")
        os.makedirs(os.path.dirname(credential))
        with open(credential, "w") as handle:
            handle.write("pending ciphertext")
        with self.patched(rs, work), mock.patch.object(po.subprocess, "run", side_effect=AssertionError("operation executed")):
            self.assertEqual(po.main(["drill-token-mint", SHA]), 1)
        with open(credential) as handle:
            self.assertEqual(handle.read(), "pending ciphertext")

    # Helpers

    def fake_role_self(self, on_main_status="identical", extra=""):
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
            os.makedirs(os.path.join(dest, "scripts", "openbao"), exist_ok=True)
            path = os.path.join(dest, "scripts", "openbao", "gateway-bootstrap.sh")
            with open(path, "w") as f:
                f.write(FAKE_BOOTSTRAP + extra)
            os.chmod(path, 0o755)

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            load=lambda name, path: tools, on_main=on_main,
            resolve=lambda github, repo, token, ref: on_main(github, repo, token, ref) or ref, unpack=unpack,
            ROLE_LOCK="gateway-role", locks=[], require_owner_go=mock.Mock(),
        )
        rs.operation_requires_go = mock.Mock(return_value=False)
        rs.installed_source = lambda: types.SimpleNamespace(
            checkout=lambda sha, dest: rs.unpack(None, dest, ("fixture-" + sha,)))
        rs.host_lock = lambda name, shared=False: rs.locks.append((name, shared))
        return rs, work

    @contextlib.contextmanager
    def patched(self, rs, work):
        with mock.patch.object(po, "load_role_self", return_value=rs), \
                mock.patch.object(po, "WORK", work), \
                mock.patch.object(po.os, "geteuid", return_value=0):
            yield


if __name__ == "__main__":
    unittest.main()
