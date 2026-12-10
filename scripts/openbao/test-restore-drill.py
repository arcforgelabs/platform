#!/usr/bin/env python3
"""Exercise the fixed drill command with synthetic tool and service responses."""

from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parent
DRILL = "prod-forge-openbao-drill"
ADDRESS = f"{DRILL}.example.invalid"
UNSEAL_IP = "100.64.23.7"
DEVICE_ID = "ndSyntheticDrill"
IDENTITY = {
    "Self": {"HostName": DRILL, "ID": DEVICE_ID, "DNSName": f"{ADDRESS}.", "Tags": ["tag:openbao-drill"]},
    "Peer": {"node": {"DNSName": "prod-forge-openbao-unseal.example.invalid.",
                      "Tags": ["tag:openbao-unseal"], "TailscaleIPs": [UNSEAL_IP]}},
}
PEER = {"node_id": DRILL, "address": f"{ADDRESS}:8201", "leader": True, "voter": True}
CHAIN = {"family": "inet", "table": "openbao_guard", "name": "drill_egress",
         "type": "filter", "hook": "output", "prio": 0, "policy": "accept"}
DRILL_ONLY = {"family": "inet", "table": "openbao_guard", "name": "drill_only"}
RULE = {"family": "inet", "table": "openbao_guard", "chain": "drill_only"}
TABLE = {"family": "inet", "name": "openbao_guard"}


def match(op, left, right):
    return {"match": {"op": op, "left": left, "right": right}}


def interface(name):
    return match("==", {"meta": {"key": "oifname"}}, name)


RETURN = {"return": None}
GUARD = {"nftables": [
    {"table": TABLE},
    {"chain": CHAIN},
    {"chain": DRILL_ONLY},
    {"rule": {**RULE, "chain": "drill_egress",
              "expr": [match("==", {"meta": {"key": "skuid"}}, 123), {"jump": {"target": "drill_only"}}]}},
    {"rule": {**RULE, "expr": [interface("lo"), RETURN]}},
    {"rule": {**RULE, "expr": [interface("tailscale0"), match("==", {"ct": {"key": "direction"}}, 1), RETURN]}},
    {"rule": {**RULE, "expr": [interface("tailscale0"), match("==", {"payload": {
        "protocol": "ip", "field": "daddr"}}, UNSEAL_IP),
        match("==", {"payload": {"protocol": "tcp", "field": "dport"}}, 8200), RETURN]}},
    {"rule": {**RULE, "expr": [{"reject": {"type": "icmpx", "expr": 1}}]}},
]}

COMMAND_FIXTURE = '''#!/usr/bin/env python3
import json, os, pathlib, shutil, sys

root = pathlib.Path(os.environ["FIXTURE"])
case = json.loads((root / "case.json").read_text())
tool = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]

def effect(name):
    with (root / "effects").open("a") as stream:
        print(name, file=stream)

if tool == "id":
    print(0)
elif tool == "tailscale":
    print(json.dumps({"MagicDNSSuffix": "example.invalid", "Peer": case["gateway_peers"]}))
elif tool == "ssh":
    assert "StrictHostKeyChecking=yes" in args and "root@prod-forge-openbao-drill" in args
    assert "ControlPath=none" in args and "ControlMaster=no" in args
    assert ("UserKnownHostsFile=" + str(root / "drill.known_hosts")) in args
    assert (root / "drill.known_hosts").exists()
    if args[-1] == "--json":
        print(json.dumps(case["identity"]))
        sys.exit(case["ssh_rc"])
    if args[-1].startswith("test ! -e /etc/openbao/restore-drill.consumed"):
        assert "install -m 0600 /dev/null /etc/openbao/restore-drill.consumed" in args[-1]
        sys.exit(0)
    if args[-1].startswith("systemctl disable --now openbao.service"):
        assert "is-enabled openbao.service" in args[-1] and "is-active openbao.service" in args[-1]
        effect("stop-drill")
        sys.exit(case["stop_rc"])
    assert "nft -jnn list table inet openbao_guard" in args[-1]
    print(case["uid"])
    print(json.dumps(case["guard"]))
elif tool == "mktemp":
    target = root / "scratch"
    target.mkdir(mode=0o700)
    print(target)
elif tool == "sleep":
    pass
elif tool == "curl":
    if "-K" in args:
        assert args[0] == "-q"
        assert args[-1].startswith("https://synthetic-account.r2.cloudflarestorage.com/arcforge-openbao-snapshots")
        if "?list-type=2" in args[-1]:
            effect("list-backups")
            print(case["objects"])
            sys.exit(case["list_rc"])
        else:
            assert args[-1].endswith("/" + case["key"])
            effect("fetch-backup")
            shutil.copyfile(root / "synthetic.snap", args[args.index("-o") + 1])
    else:
        assert args[0] == "-q"
        assert args[-1] == "https://prod-forge-openbao-drill.example.invalid:8200/v1/sys/health"
        print("200", end="")
elif tool == "bao":
    assert os.environ["BAO_ADDR"] == "https://prod-forge-openbao-drill.example.invalid:8200"
    assert os.environ["BAO_DISABLE_REDIRECTS"] == "true"
    assert pathlib.Path.home() == root / "scratch"
    assert pathlib.Path(os.environ["BAO_CONFIG_PATH"]).read_text() == ""
    assert not (pathlib.Path.home() / ".vault-token").exists()
    assert "VAULT_TOKEN" not in os.environ
    assert "BAO_AGENT_ADDR" not in os.environ
    if args[0] == "status":
        assert "BAO_TOKEN" not in os.environ
        print(json.dumps(case["status"]))
        sys.exit(case["status_rc"])
    if args[:2] == ["operator", "init"]:
        effect("init")
        print('{"root_token":"synthetic-root-token"}')
    elif args[:4] == ["operator", "raft", "snapshot", "restore"]:
        assert "-force" not in args and os.environ["BAO_MAX_RETRIES"] == "0"
        assert os.environ["BAO_TOKEN"] == "synthetic-root-token"
        assert (root / "scratch" / "raft.snap").exists()
        effect("restore")
        sys.exit(case["restore_rc"])
    elif args[0] == "login":
        assert "BAO_TOKEN" not in os.environ and "-token-only" in args
        assert os.environ["BAO_CLIENT_TIMEOUT"] == "3s" and os.environ["BAO_MAX_RETRIES"] == "0"
        effect("cert-login")
        if (root / "effects").read_text().splitlines().count("cert-login") <= case["late_logins"]:
            sys.exit(2)
        print("synthetic-session-token")
    elif args[:3] == ["operator", "raft", "list-peers"]:
        effect("list-peers")
        print(json.dumps({"data": {"config": {"servers": case["peers"]}}}))
    elif args[:2] == ["kv", "list"]:
        assert args[-1] == "gate/"
        effect("list-markers")
        print('["audit-20261210T100000Z","unrelated-test-marker"]')
    elif args[:2] == ["kv", "get"]:
        assert args[-2:] == ["-field=result", "gate/audit-20261210T100000Z"]
        effect("read-marker")
        print(case["marker"])
    elif args[:3] == ["token", "revoke", "-self"]:
        assert os.environ["BAO_TOKEN"] in ("synthetic-root-token", "synthetic-session-token")
        effect("revoke")
        sys.exit(case["revoke_rc"])
    else:
        raise AssertionError(args)
else:
    raise AssertionError(tool)
'''


class RestoreDrillTest(unittest.TestCase):
    def run_drill(self, *, age_mins=5, args=(), **overrides):
        with tempfile.TemporaryDirectory(prefix="openbao-restore-proof-") as temp:
            root = Path(temp)
            backup_time = datetime.now(timezone.utc) - timedelta(minutes=age_mins)
            key = f"prod-forge-openbao/{backup_time:%Y/%m/%d}/{backup_time:%Y%m%dT%H%M%SZ}.snap"
            case = {
                "identity": IDENTITY, "gateway_peers": {"device": IDENTITY["Self"]},
                "ssh_rc": 0, "uid": 123, "guard": GUARD,
                "status": {"type": "transit", "initialized": False, "sealed": True},
                "status_rc": 2, "key": key,
                "objects": f"<ListBucketResult><Key>{key}</Key></ListBucketResult>", "list_rc": 0,
                "restore_rc": 0, "peers": [PEER], "marker": "ok", "revoke_rc": 0, "late_logins": 0,
                "stop_rc": 0,
                **overrides,
            }
            (root / "case.json").write_text(json.dumps(case))
            script = root / "restore-drill.sh"
            script.write_text((SOURCE / script.name).read_text().replace(
                "R2_ENV=/etc/arcforge/secrets/openbao/r2-reader.env", 'R2_ENV="$FIXTURE/r2-reader.env"').replace(
                'DRILL_KNOWN_HOSTS="$REPO/ansible/inventory/openbao-drill.known_hosts"',
                'DRILL_KNOWN_HOSTS="$FIXTURE/drill.known_hosts"'))
            pin = root / "drill.known_hosts"
            if case.get("has_pin", True):
                pin.write_text(f"{DRILL} ssh-ed25519 synthetic {DEVICE_ID}\n")
            (root / "lib.sh").write_text((SOURCE / "lib.sh").read_text())
            (root / "r2-reader.env").write_text(
                "R2_ACCOUNT_ID=synthetic-account\nR2_ACCESS_KEY_ID=synthetic-access-id\n"
                "R2_SECRET_ACCESS_KEY=synthetic-r2-secret\n")
            (root / ".vault-token").write_text("synthetic-cached-login")
            with tarfile.open(root / "synthetic.snap", "w:gz") as archive:
                for name in ("meta.json", "state.bin", "SHA256SUMS"):
                    data = b"synthetic content"
                    item = tarfile.TarInfo(name)
                    item.size = len(data)
                    archive.addfile(item, io.BytesIO(data))
            fixture = root / "fixture"
            fixture.write_text(COMMAND_FIXTURE)
            fixture.chmod(0o755)
            for tool in ("id", "tailscale", "ssh", "mktemp", "sleep", "curl", "bao"):
                (root / tool).symlink_to(fixture)
            result = subprocess.run(
                ["bash", str(script), *args],
                env={"PATH": f"{root}:{os.environ['PATH']}", "FIXTURE": temp,
                     "HOME": temp, "BAO_TOKEN": "synthetic-caller-token",
                     "VAULT_TOKEN": "synthetic-legacy-token", "BAO_CONFIG_PATH": str(root / ".vault"),
                     "BAO_AGENT_ADDR": "https://synthetic-wrong-endpoint.invalid"},
                text=True, capture_output=True, timeout=15,
            )
            effects = root / "effects"
            self.assertFalse((root / "scratch").exists(), "gateway scratch survives the drill")
            saved_effects = effects.read_text().splitlines() if effects.exists() else []
            self.assertEqual(pin.exists(), case.get("has_pin", True))
            for secret in ("synthetic-root-token", "synthetic-session-token", "synthetic-r2-secret", "audit-20261210T100000Z"):
                self.assertNotIn(secret, result.stdout + result.stderr)
            return result, saved_effects

    def test_unsafe_targets_never_read_the_backup(self):
        for args in (
            {"has_pin": False},
            {"gateway_peers": {}},
            {"gateway_peers": {"device": {**IDENTITY["Self"], "ID": "ndNewDevice"}}},
            {"identity": {"Self": {**IDENTITY["Self"], "Tags": ["tag:openbao"]}}},
            {"identity": {"Self": {**IDENTITY["Self"], "Tags": ["tag:openbao-drill", "tag:openbao"]}}},
            {"identity": {"Self": {**IDENTITY["Self"], "DNSName": "prod-forge-openbao.example.invalid."}}},
            {"identity": {**IDENTITY, "Peer": {}}},
            {"identity": {**IDENTITY, "Peer": {
                "node": {**IDENTITY["Peer"]["node"], "TailscaleIPs": ["100.64.23.8"]}}}},
            {"ssh_rc": 255}, {"guard": {"nftables": []}}, {"uid": 124},
            {"guard": {"nftables": [{"table": {**TABLE, "flags": ["dormant"]}}, *GUARD["nftables"][1:]]}},
            {"guard": {"nftables": GUARD["nftables"][:-1]}},
            {"status": {"type": "static", "initialized": False, "sealed": True}},
            {"status": {"type": "transit", "initialized": True, "sealed": False}},
            {"status_rc": 1}, {"args": ("--live",)},
        ):
            with self.subTest(args=args):
                result, effects = self.run_drill(**args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(effects, [])

    def test_rejects_stale_future_or_foreign_objects_before_init(self):
        for args in ({"age_mins": 150}, {"age_mins": -15}, {"list_rc": 22},
                     {"objects": "<IsTruncated>true</IsTruncated>"},
                     {"objects": "<Key>prod-forge-openbao-unseal/foreign.snap</Key>"}):
            with self.subTest(args=args):
                result, effects = self.run_drill(**args)
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(effects and set(effects) == {"list-backups"})

    def test_restore_checks_local_one_voter_then_reads_the_marker(self):
        result, effects = self.run_drill()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(effects, ["list-backups"] * effects.count("list-backups") + ["fetch-backup", "init", "restore", "cert-login",
                                   "list-peers", "list-markers", "read-marker", "revoke", "stop-drill"])
        self.assertIn("restore check passed", result.stdout)

    def test_extra_or_foreign_voters_fail_before_marker_and_revoke_session(self):
        foreign = {**PEER, "node_id": "prod-forge-openbao"}
        for peers in ([PEER, foreign], [foreign], [{**PEER, "voter": False}]):
            with self.subTest(peers=peers):
                result, effects = self.run_drill(peers=peers)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("list-markers", effects)
                self.assertEqual(effects[-3:], ["list-peers", "revoke", "stop-drill"])

    def test_waits_for_restored_sign_in_without_replaying_restore(self):
        result, effects = self.run_drill(late_logins=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(effects.count("restore"), 1)
        self.assertEqual(effects.count("cert-login"), 3)
        self.assertEqual(effects[-2:], ["revoke", "stop-drill"])

    def test_failures_revoke_owned_token_and_never_print_success(self):
        for args in ({"restore_rc": 72}, {"marker": "wrong"}, {"revoke_rc": 73}, {"stop_rc": 74}):
            with self.subTest(args=args):
                result, effects = self.run_drill(**args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(effects[-2:], ["revoke", "stop-drill"])
                self.assertNotIn("restore check passed", result.stdout)

    def test_drill_ceremony_opens_the_kit_before_starting_pinned_ssh(self):
        with tempfile.TemporaryDirectory(prefix="openbao-drill-key-proof-") as temp:
            root = Path(temp)
            scripts = root / "scripts/openbao"
            scripts.mkdir(parents=True)
            kit = root / "secrets/recovery/openbao-unseal-init-fixture.sops.json"
            kit.parent.mkdir(parents=True)
            kit.touch()
            ceremony = scripts / "drill-token-ceremony.sh"
            ceremony.write_text((SOURCE / ceremony.name).read_text())
            sops = root / "sops"
            sops.write_text('''#!/bin/sh
test "$FAIL_KIT" = no || exit 42
printf '%s\n' synthetic-share
touch "$FIXTURE/kit-closed"
''')
            ssh = root / "ssh"
            ssh.write_text('''#!/bin/sh
set -eu
test -f "$FIXTURE/kit-closed"
test "$1 $2 $3 $4 $5 $6 $7 $8" = "-o StrictHostKeyChecking=yes -T gateway-samuel sudo -n platform-openbao $OPERATION"
read -r share
test "$share" = synthetic-share
touch "$FIXTURE/signed-in"
''')
            for path in (sops, ssh):
                path.chmod(0o755)
            for mode, fail_kit in (("mint", "no"), ("revoke", "no"), ("mint", "yes")):
                for artifact in ("kit-closed", "signed-in"):
                    (root / artifact).unlink(missing_ok=True)
                result = subprocess.run(["bash", str(ceremony), mode, "a" * 40], capture_output=True,
                    text=True, timeout=5, env={"PATH": f"{root}:{os.environ['PATH']}", "FIXTURE": temp,
                    "OPENBAO_GATEWAY": "gateway-samuel", "FAIL_KIT": fail_kit, "OPERATION": f"drill-token-{mode}"})
                self.assertEqual(result.returncode, 0 if fail_kit == "no" else 42, result.stderr)
                self.assertEqual((root / "signed-in").exists(), fail_kit == "no")
                self.assertNotIn("synthetic-share", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
