#!/usr/bin/env python3
"""Run the fixed checker with synthetic command-line peers; no root/network."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent


class RaftCheckTest(unittest.TestCase):
    def test_reviewed_rollout_package_pair(self):
        # The previous pin also selects the standby-first upgrade branch.
        ansible = HERE.parents[1] / "ansible"
        for source, prefix, version, digest in (
            ("playbooks/openbao-raft.yml", "openbao_previous", "2.7.3",
             "0800c71469c1d7a5d5c9fb37ce0e441cad97d9fe122dab70391c8371e290b935"),
            ("roles/openbao/defaults/main.yml", "openbao", "2.7.4",
             "7798f67147dbde874f3169ded29fa1fb9978034a5eda2f03c190e2f8e4361816"),
        ):
            lines = (ansible / source).read_text().splitlines()
            for field, value in (("version", version), ("deb_sha256", digest)):
                key = f"{prefix}_{field}:"
                self.assertEqual([line.strip() for line in lines if line.strip().startswith(key)],
                                 [f'{key} "{value}"'])

    def test_voters_and_secret_free_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = {
                "id": '#!/bin/sh\necho 0\n',
                "tailscale": '#!/bin/sh\necho \'{"MagicDNSSuffix":"example.ts.net"}\'\n',
                "curl": '''#!/bin/bash
case "${*: -1}" in
  https://prod-forge-openbao-2.example.ts.net:8200/v1/sys/health) printf 200 ;;
  *) printf 000 ;;
esac
''',
                "bao": '''#!/bin/sh
case "$1" in
 login) echo synthetic-sensitive-token ;;
 operator) printf '%s' "$BAO_ADDR" > "$PEERS.address"; cat "$PEERS" ;;
esac
''',
            }
            for name, source in tools.items():
                path = root / name
                path.write_text(source.replace("\\n", "\n"))
                path.chmod(0o755)
            names = ["prod-forge-openbao"] + [f"prod-forge-openbao-{i}" for i in range(2, 6)]
            servers = [{"node_id": n, "address": n + ".example.ts.net:8201", "voter": True, "leader": i == 0}
                       for i, n in enumerate(names)]
            for nodes, success in ((servers, True), (servers[:3], False), (servers[:4], False),
                                   ([{**n, "voter": False} for n in servers], False),
                                   ([{**n, "leader": False} for n in servers], False),
                                   # #1168: main still at its first-init loopback address.
                                   ([{**servers[0], "address": "127.0.0.1:8201"}, *servers[1:]], False),
                                   ([{**servers[0], "address": "prod-forge-openbao.other.ts.net:8201"}, *servers[1:]], False),
                                   ([{**servers[1], "address": servers[2]["address"]}, servers[0], servers[2]], False)):
                peers = root / "peers.json"
                peers.write_text(json.dumps({"data": {"config": {"servers": nodes}}}))
                result = subprocess.run(["bash", str(HERE / "raft-check.sh")], text=True, capture_output=True,
                                        env={**os.environ, "PATH": str(root) + ":" + os.environ["PATH"], "PEERS": str(peers)})
                self.assertEqual(result.returncode == 0, success, result.stderr)
                self.assertNotIn("synthetic-sensitive-token", result.stdout + result.stderr)
                if nodes[0]["address"] == "127.0.0.1:8201":
                    self.assertIn("#1168", result.stderr)
                if success:
                    self.assertEqual(len(result.stdout.splitlines()), 6)
            # --addresses (the Raft playbook guard): any voter count, but every
            # listed voter at its own tailnet name.
            for nodes, reason in ((servers, None), (servers[:1], None),
                                  ([{**n, "leader": False} for n in servers], None),
                                  ([], "no Raft voter listed"),
                                  ([{**servers[0], "address": "127.0.0.1:8201"}, *servers[1:]], "#1168"),
                                  ([{**servers[0], "address": "127.0.0.1:8201"}], "#1168")):
                peers = root / "peers.json"
                peers.write_text(json.dumps({"data": {"config": {"servers": nodes}}}))
                result = subprocess.run(["bash", str(HERE / "raft-check.sh"), "--addresses"], text=True,
                                        capture_output=True,
                                        env={**os.environ, "PATH": str(root) + ":" + os.environ["PATH"], "PEERS": str(peers)})
                self.assertEqual(result.returncode == 0, reason is None, (nodes, result.stderr))
                if reason:
                    self.assertIn(reason, result.stderr)
                self.assertNotIn("synthetic-sensitive-token", result.stdout + result.stderr)
            env = {**os.environ, "PATH": str(root) + ":" + os.environ["PATH"], "PEERS": str(peers)}
            for group, declared in ((servers[:3], names[:3]), (servers, names), ([], None),
                                    ([{**servers[0], "address": "127.0.0.1:8201"}], None)):
                peers.write_text(json.dumps({"data": {"config": {"servers": group}}}))
                result = subprocess.run(["bash", str(HERE / "raft-check.sh"), "--members"],
                                        text=True, capture_output=True, env=env)
                self.assertNotIn("synthetic-sensitive-token", result.stdout + result.stderr)
                self.assertEqual(result.returncode == 0, declared is not None, result.stderr)
                self.assertEqual(result.stdout.splitlines(), declared or [])
                self.assertEqual((root / "peers.json.address").read_text(), "https://prod-forge-openbao-2.example.ts.net:8200")
            result = subprocess.run(["bash", str(HERE / "raft-check.sh"), "--other"],
                                    text=True, capture_output=True, env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("raft-check takes no arguments, --addresses, or --members", result.stderr)


class RaftHealthTest(unittest.TestCase):
    def test_requires_current_heartbeats_and_bounded_log_lag_from_the_leader(self):
        spec = importlib.util.spec_from_file_location("raft_health", HERE / "raft-health.py")
        health = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(health)
        voters = {name: f"https://{name}.example.ts.net:8200" for name in ("main", "second", "third")}
        healthy = (
            'vault_raft_storage_follower_last_heartbeat_ms{peer_id="second"} 300\n'
            'vault_raft_storage_follower_applied_index_delta{peer_id="second"} 3\n'
            'vault_raft_storage_follower_last_heartbeat_ms{peer_id="third"} 1400\n'
            'vault_raft_storage_follower_applied_index_delta{peer_id="third"} 0\n'
        )

        fresh = healthy.replace("300", "200").replace("1400", "400")
        aging = healthy.replace("300", "1300").replace("1400", "2400")
        leader, standby = (json.dumps({"standby": state}) for state in (False, True))
        for after, expected in ((fresh, True), (healthy, False), (aging, False), (fresh.replace('"} 400', '"} 10000'), False),
                                (fresh.replace(" 3\n", " 1001\n"), False), ("", False)):
            samples = [leader, standby, standby, healthy, leader] + [after, leader] * 10
            with self.subTest(after=after), patch.object(health, "read", side_effect=samples), patch.object(health.time, "sleep"):
                if expected:
                    health.check(voters)
                else:
                    with self.assertRaisesRegex(ValueError, "no fresh, healthy Raft heartbeat"):
                        health.check(voters)
        with patch.object(health, "read", side_effect=[leader, standby, standby, healthy, standby]):
            with self.assertRaisesRegex(ValueError, "leadership changed"):
                health.check(voters)


class CeremonyTest(unittest.TestCase):
    def test_fixed_main_forwarding_and_rejected_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "scripts/openbao/staff-ceremony.sh"
            script.parent.mkdir(parents=True)
            shutil.copyfile(HERE / "staff-ceremony.sh", script)
            kit = root / "secrets/recovery/openbao-init-synthetic.sops.json"
            kit.parent.mkdir(parents=True)
            kit.write_text("{}")
            tools = root / "bin"
            tools.mkdir()
            (tools / "sops").write_text("#!/bin/sh\necho synthetic-recovery-input\n")
            (tools / "ssh").write_text("#!/bin/sh\ncat >/dev/null\nprintf '%s\\n' \"$@\"\n")
            for tool in tools.iterdir():
                tool.chmod(0o755)
            for argv, step, ref in ((["--raft", "main"], "raft-staff", "main"),
                                    (["main"], "staff", "main"),
                                    (["--raft", "a" * 40], "raft-staff", "a" * 40),
                                    (["--revoke-stray-root", "main"], "revoke-stray-root", "main")):
                result = subprocess.run(["bash", str(script), *argv], text=True, capture_output=True,
                                        env={**os.environ, "PATH": str(tools) + ":" + os.environ["PATH"]})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), ["-T", "prod-forge-gateway", "sudo", "-n", "platform-openbao", step, ref])
                self.assertNotIn("synthetic-recovery-input", result.stdout + result.stderr)
            result = subprocess.run(["bash", str(script), "--gateway-role-only", "a" * 40],
                                    text=True, capture_output=True,
                                    env={**os.environ, "PATH": str(tools) + ":" + os.environ["PATH"]})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(),
                             ["-T", "-o", "StrictHostKeyChecking=yes", "--", "gateway-samuel",
                              "sudo", "-n", "platform-openbao", "gateway-role", "a" * 40])
            self.assertNotIn("synthetic-recovery-input", result.stdout + result.stderr)
            for argv in (["--gateway-role-only", "main"], ["--raft", "branch"], ["--raft", "main", "extra"],
                         ["--bad", "main"], ["--raft", "-e"],
                         ["--revoke-stray-root"], ["--revoke-stray-root", "--raft", "main"],
                         ["--raft-rejoin", "main"]):
                result = subprocess.run(["bash", str(script), *argv], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)


    def test_decrypt_ends_before_the_gateway_sign_in(self):
        """27 Nov 2026: in a pipe, sops and ssh asked for their YubiKey PINs
        at the same time, and ssh read the kit PIN. ssh must start only after
        sops has ended, and never when sops fails."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "scripts/openbao/staff-ceremony.sh"
            script.parent.mkdir(parents=True)
            shutil.copyfile(HERE / "staff-ceremony.sh", script)
            kit = root / "secrets/recovery/openbao-init-synthetic.sops.json"
            kit.parent.mkdir(parents=True)
            kit.write_text("{}")
            tools = root / "bin"
            tools.mkdir()
            done = root / "sops-done"
            (tools / "ssh").write_text(f"#!/bin/sh\n[ -e {done} ] || {{ echo ssh-before-sops-ended >&2; exit 9; }}\n"
                                       "read -r key; [ \"$key\" = synthetic-recovery-input ] || exit 8\necho ssh-ran\n")
            for sops, code, ran in (("sleep 1; echo synthetic-recovery-input; touch %s" % done, 0, True),
                                    ("echo 'A PIN is required' >&2; exit 1", 1, False),
                                    ("touch %s; true" % done, 1, False)):
                done.unlink(missing_ok=True)
                (tools / "sops").write_text("#!/bin/sh\n" + sops + "\n")
                for tool in tools.iterdir():
                    tool.chmod(0o755)
                result = subprocess.run(["bash", str(script), "main"], text=True, capture_output=True,
                                        env={**os.environ, "PATH": str(tools) + ":" + os.environ["PATH"]})
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual("ssh-ran" in result.stdout, ran, result.stdout + result.stderr)
                self.assertNotIn("ssh-before-sops-ended", result.stderr)
                self.assertNotIn("synthetic-recovery-input", result.stdout + result.stderr)


class NoLeaderMoveTest(unittest.TestCase):
    """#1216: a step-down while a voter is listed at a loopback address left
    no active node. No script or role may move OpenBao leadership; a future
    step that needs it must first check each voter's address, and change
    this test in the same reviewed PR."""

    def test_no_step_down_in_code(self):
        repo = HERE.parents[1]
        found = []
        for top in ("scripts", "ansible", "tofu", ".github"):
            for path in (repo / top).rglob("*"):
                if not path.is_file() or path.suffix in (".md", ".pyc") or path == Path(__file__).resolve():
                    continue
                # The Wazuh rule only watches for the request; it makes none.
                if path.name == "arcforge_hosts.xml":
                    continue
                try:
                    text = path.read_text()
                except (UnicodeDecodeError, OSError):
                    continue
                if "operator step-down" in text or "sys/step-down" in text:
                    found.append(str(path.relative_to(repo)))
        self.assertEqual(found, [], "OpenBao leadership must not move from code (#1216)")


class SnapshotCheckTest(unittest.TestCase):
    """Only the leader uploads, so any voter's upload passes."""

    def run_check(self, journals):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for host, text in journals.items():
                (root / host).write_text(text)
            tools = {
                "id": "#!/bin/sh\necho 0\n",
                # ssh [-o x] root@host journalctl ...: print that host's journal, or fail.
                "ssh": '#!/bin/sh\nshift 2\nh="${1#root@}"\n[ -f "$J/$h" ] || exit 255\ncat "$J/$h"\n',
            }
            for name, source in tools.items():
                path = root / name
                path.write_text(source.replace("\\n", "\n"))
                path.chmod(0o755)
            return subprocess.run(["bash", str(HERE / "snapshot-check.sh"), "main"], text=True, capture_output=True,
                                  env={**os.environ, "PATH": str(root) + ":" + os.environ["PATH"], "J": str(root)})

    def test_an_upload_on_any_voter_passes(self):
        standby = "standby: no snapshot upload\n"
        up = "login ok\nuploaded prod-forge-openbao/2026/11/12/x.snap 123\n"
        result = self.run_check({"prod-forge-openbao": standby, "prod-forge-openbao-2": up, "prod-forge-openbao-3": standby})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("prod-forge-openbao-2", result.stdout.splitlines()[-1])

    def test_main_alone_before_the_new_voters_exist(self):
        result = self.run_check({"prod-forge-openbao": "login ok\nuploaded a.snap 1\n"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("cannot read the snapshot journal on prod-forge-openbao-2", result.stdout)

    def test_no_upload_anywhere_fails(self):
        standby = "standby: no snapshot upload\n"
        result = self.run_check({"prod-forge-openbao": standby, "prod-forge-openbao-2": standby})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no snapshot upload on any voter", result.stderr)


if __name__ == "__main__":
    unittest.main()
