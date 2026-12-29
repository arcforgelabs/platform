#!/usr/bin/env python3
"""Checks on policy.hujson that Tailscale's own "tests" cannot express.

    python3 tofu/tailscale/test-policy.py

First moved from arcforgelabs/infrastructure
scripts/test-operator-agent-rotation.py. The check-shard job in
.github/workflows/ci.yml runs it on every pull request.
"""
import datetime
import json
import re
import unittest
from pathlib import Path

POLICY = Path(__file__).resolve().parent / "policy.hujson"
REPO = POLICY.parents[2]
EXCEPTIONS = REPO / "docs" / "ssh-exceptions.md"
TAG_EXCEPTIONS = REPO / "docs" / "tag-exceptions.md"
# Tags that an OAuth client holds, not a box (tofu/tailscale/README.md).
CLIENT_TAGS = {"tag:tailscale-apply"}
DEVICES = POLICY.parent / "devices.yaml"
# The one add-on tag a box may carry beside its role tag.
ADD_ON = "tag:remote-desktop"
# A line that turns on Tailscale SSH: `tailscale up/set ... --ssh`, not
# `--ssh=false` and not a comment.
TAILSCALE_SSH = re.compile(r"(?<![\w-])--ssh(?!=false)(?![\w-])")


def policy() -> dict:
    text = POLICY.read_text()
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


class PolicyTests(unittest.TestCase):
    def test_production_keycloak_cache_ports_are_peer_only(self) -> None:
        tag = "tag:keycloak"
        cluster = {"tcp:7800", "tcp:57800"}
        grants = [grant for grant in policy()["grants"]
                  if set(grant["dst"]) & {tag, "*"} and set(grant["ip"]) & (cluster | {"*", "tcp:*"})]
        self.assertEqual(grants, [{"src": [tag], "dst": [tag], "ip": ["tcp:7800", "tcp:57800"]}])

    def test_keycloak_rehearsal_is_only_reachable_from_gateway_ssh(self) -> None:
        grants = policy()["grants"]
        tag = "tag:keycloak-rehearsal"
        self.assertEqual([grant for grant in grants if tag in grant["dst"] or "*" in grant["dst"]],
                         [{"src": ["tag:gateway"], "dst": [tag], "ip": ["tcp:2222"]}])
        self.assertEqual([grant for grant in grants if tag in grant["src"] or "*" in grant["src"]], [])

    def test_human_openbao_ssh_is_exact_main_only(self) -> None:
        p = policy()
        main = "openbao-recovery2059-main"
        self.assertEqual(p["hosts"][main], "100.120.55.81/32")
        grants = [g for g in p["grants"] if main in g["dst"]]
        self.assertEqual(grants, [{"src": ["group:operators", "tag:workstation"],
                                  "dst": [main], "ip": ["tcp:22"]}])
        # No operator/workstation SSH grant may widen this to the voter tag,
        # the unseal/drill tags, a wildcard or another OpenBao host alias.
        for g in p["grants"]:
            if not set(g["src"]) & {"group:operators", "tag:workstation", "*"}:
                continue
            if not set(g["ip"]) & {"*", "tcp:*", "tcp:22"}:
                continue
            for dst in g["dst"]:
                if "openbao" in dst or dst == "*":
                    self.assertEqual(dst, main)
        for src in ("group:operators", "tag:workstation"):
            checks = [t for t in p["tests"] if t["src"] == src]
            self.assertTrue(any(main + ":22" in t.get("accept", []) for t in checks))
            for target in ("tag:openbao-unseal:22", "tag:openbao-drill:22", "tag:openbao:8201"):
                self.assertTrue(any(target in t.get("deny", []) for t in checks))

    def test_raft_is_only_between_openbao_nodes(self) -> None:
        # The provider runs the native policy tests only at apply. Guard the
        # cluster-port grant before that too (#742).
        grants = policy()["grants"]
        raft = [g for g in grants if "tag:openbao" in g["dst"]
                and any(p in ("*", "tcp:*", "tcp:8201") for p in g["ip"])]
        self.assertEqual(len(raft), 1)
        self.assertEqual(raft[0]["src"], ["tag:openbao"])
        self.assertEqual(raft[0]["dst"], ["tag:openbao"])
        self.assertEqual(set(raft[0]["ip"]), {"tcp:8200", "tcp:8201"})
        incoming = [g for g in grants if "tag:openbao-drill" in g["dst"] or "*" in g["dst"]]
        outgoing = [g for g in grants if "tag:openbao-drill" in g["src"] or "*" in g["src"]]
        self.assertEqual(incoming, [{"src": ["tag:gateway"], "dst": ["tag:openbao-drill"], "ip": ["tcp:22", "tcp:8200"]}])
        self.assertEqual(outgoing, [{"src": ["tag:openbao-drill"], "dst": ["tag:openbao-unseal"], "ip": ["tcp:8200"]}])

    def test_maintenance_egress_is_only_machine_api_and_operator_ssh(self) -> None:
        # #848: Agent admission and distinct operator consumers are merged.
        # Check the complete outbound grant set, not selected sample denials:
        # a wildcard, extra destination or port must fail this source guard.
        outbound = {
            (dst, port)
            for grant in policy()["grants"]
            if "tag:maint-gateway" in grant["src"] or "*" in grant["src"]
            for dst in grant["dst"]
            for port in grant.get("ip", [])
        }
        self.assertEqual(outbound, {
            ("tag:openbao", "tcp:8200"),
            ("tag:gateway", "tcp:2222"),
        })

    def test_haven_egress_is_only_machine_api_lease_ssh_and_operator_ssh(self) -> None:
        # #781 Stage A: Arc on Haven reaches the gateway only on OpenSSH 2222,
        # where sshd admits it only as the certificate-only arc-operator.
        outbound = {
            (dst, port)
            for grant in policy()["grants"]
            if "tag:openclaw-gateway" in grant["src"] or "*" in grant["src"]
            for dst in grant["dst"]
            for port in grant.get("ip", [])
        }
        self.assertEqual(outbound, {
            ("tag:openbao", "tcp:8200"),
            ("tag:workstation", "tcp:2222"),
            ("tag:gateway", "tcp:2222"),
        })

    def test_deploy_lane_egress_is_only_machine_api_and_operator_ssh(self) -> None:
        # Samuel, 26 Nov 2026: the deploy-lane box reaches exactly these two.
        outbound = {
            (dst, port)
            for grant in policy()["grants"]
            if "tag:deploy-lane" in grant["src"] or "*" in grant["src"]
            for dst in grant["dst"]
            for port in grant.get("ip", [])
        }
        self.assertEqual(outbound, {("tag:openbao", "tcp:8200"), ("tag:gateway", "tcp:2222")})

    def test_nothing_reaches_the_deploy_lane(self) -> None:
        inbound = [grant for grant in policy()["grants"]
                   if "tag:deploy-lane" in grant["dst"] or "*" in grant["dst"]]
        self.assertEqual(inbound, [])

    def test_recovery_witness_has_staff_and_five_exact_voters(self) -> None:
        rules = policy()
        tag = "tag:recovery-2059-witness"
        staff = "tag:staff-keycloak"
        route = {"src": [tag], "dst": [staff], "ip": ["tcp:9446"]}
        self.assertEqual(rules["tagOwners"][tag], ["autogroup:owner"])
        self.assertFalse(any(tag in owners for owners in rules["tagOwners"].values()))
        grants = rules["grants"]
        voters = ["100.120.55.81", "100.99.119.40", "100.111.32.94", "100.76.221.89", "100.92.93.109"]
        delivery = {"src": [tag], "dst": voters, "ip": ["tcp:9447"]}
        self.assertEqual([g for g in grants if {tag, "*"}.intersection(g["src"])], [route, delivery])
        checks = [t for t in rules["tests"] if t["src"] == tag]
        self.assertEqual(len(checks), 1)
        self.assertEqual(set(checks[0]["accept"]), {staff + ":9446", *(ip + ":9447" for ip in voters)})
        for blocked in ("tag:openbao:22", "tag:openbao:8200", "tag:openbao:8201",
                        "tag:openbao-unseal:9447", "tag:openbao-drill:9447"):
            self.assertIn(blocked, checks[0]["deny"])
        self.assertFalse(any({tag, "*"}.intersection(g["dst"]) for g in grants))
        # Reject broader ranges as well as a duplicate grant to the proof port.
        for grant in grants:
            if staff in grant["dst"] and grant != route:
                for rule in grant["ip"]:
                    if rule.startswith(("udp:", "icmp:")):
                        continue
                    self.assertRegex(rule, r"^tcp:[0-9]+(-[0-9]+)?$")
                    ports = [int(p) for p in rule[4:].split("-")]
                    self.assertFalse(ports[0] <= 9446 <= ports[-1])

    def test_writer_signers_only_reach_openbao_and_the_private_job_exchange(self) -> None:
        rules = policy()
        tag = "tag:writer-signers"
        self.assertEqual(rules["tagOwners"][tag], ["autogroup:owner"])
        self.assertFalse(any(tag in owners for owners in rules["tagOwners"].values()))
        self.assertFalse(any(tag in g["dst"] or "*" in g["dst"] for g in rules["grants"]))
        outbound = [g for g in rules["grants"] if tag in g["src"] or "*" in g["src"]]
        exchange = {"src": [tag], "dst": ["tag:writer-restore"], "ip": ["tcp:9443"]}
        self.assertEqual(outbound, [{"src": [tag], "dst": ["tag:openbao"], "ip": ["tcp:8200"]}, exchange])
        inbound = [g for g in rules["grants"] if "tag:writer-restore" in g["dst"] or "*" in g["dst"]]
        proof = {"src": ["tag:writer-proof"], "dst": ["tag:writer-restore"], "ip": ["tcp:9444"]}
        xforge = {"src": ["100.110.10.90"], "dst": ["tag:writer-restore"], "ip": ["tcp:9445"]}
        self.assertEqual(inbound, [exchange, proof, xforge])

    def test_only_xforge_windows_has_the_private_writer_route(self) -> None:
        rules = policy()
        address = "100.110.10.90"
        route = {"src": [address], "dst": ["tag:writer-restore"], "ip": ["tcp:9445"]}
        self.assertEqual([g for g in rules["grants"] if address in g["src"]], [route])
        self.assertEqual([g for g in rules["grants"] if "tcp:9445" in g.get("ip", [])], [route])
        target = "tag:writer-restore:9445"
        self.assertEqual([t["src"] for t in rules["tests"] if target in t.get("accept", [])], [address])
        for other in ("tag:gateway", "tag:writer-signers", "tag:writer-proof", "tag:runner-canary-plan",
                      "tag:console-delivery-2059"):
            self.assertTrue(any(t["src"] == other and target in t.get("deny", []) for t in rules["tests"]))

    def test_proof_and_plan_tags_have_separate_routes(self) -> None:
        rules = policy()
        for tag, target, port in (("tag:writer-proof", "tag:writer-restore", "tcp:9444"),
                                  ("tag:runner-canary-plan", "tag:openbao", "tcp:8200"),
                                  ("tag:console-delivery-2059", "tag:openbao", "tcp:8200")):
            self.assertEqual(rules["tagOwners"][tag], ["autogroup:owner"])
            self.assertFalse(any(tag in owners for owners in rules["tagOwners"].values()))
            self.assertFalse(any(tag in g["dst"] or "*" in g["dst"] for g in rules["grants"]))
            outbound = [g for g in rules["grants"] if tag in g["src"] or "*" in g["src"]]
            self.assertEqual(outbound, [{"src": [tag], "dst": [target], "ip": [port]}])

    def test_no_agent_tag_joins_the_tailnet(self) -> None:
        # Agents work through pull requests and the support jump host; they
        # do not join the tailnet. operator-agent-1 was removed
        # on 27 Oct 2026, so its tag must not come back.
        self.assertNotIn("tag:operator-agent", json.dumps(policy()))


def table_rows(path: Path, first: str, ends_at: int) -> list[dict]:
    """Rows of the Exceptions table in an exceptions file."""
    rows = []
    text = path.read_text().split("## Exceptions", 1)[1]
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or cells[0] in (first, "") or set(cells[0]) <= set("-"):
            continue
        rows.append({"where": cells[0].strip("`"), "ends": cells[ends_at]})
    return rows


def ssh_exceptions() -> list[dict]:
    """Rows of the Exceptions table in docs/ssh-exceptions.md."""
    return table_rows(EXCEPTIONS, "Where", 3)


def tag_exceptions() -> list[dict]:
    """Rows of the Exceptions table in docs/tag-exceptions.md."""
    return table_rows(TAG_EXCEPTIONS, "Item", 3)


def devices() -> dict:
    """Tags of each device in devices.yaml, read without a YAML library."""
    found, name, in_tags = {}, None, False
    for line in DEVICES.read_text().splitlines():
        code = line.split("#", 1)[0].rstrip()
        m = re.match(r"^  ([a-z0-9-]+):$", code)
        if m:
            name, in_tags = m.group(1), False
            found[name] = []
        elif name and re.match(r"^    tags:$", code):
            in_tags = True
        elif name and in_tags and re.match(r"^      - (tag:[a-z0-9-]+)$", code):
            found[name].append(code.split("- ", 1)[1])
        elif re.match(r"^    \S", code):
            in_tags = False
    return found


def join_lines() -> dict:
    """The tags on each --advertise-tags line in a cloud-init template."""
    found = {}
    for path in (REPO / "tofu").rglob("*.tftpl"):
        for line in path.read_text(errors="replace").splitlines():
            m = re.search(r"--advertise-tags=(\S+)", line.split("#", 1)[0])
            if m:
                found.setdefault(str(path.relative_to(REPO)), []).append(m.group(1).split(","))
    return found


def tags_in_code() -> set:
    """Every tag a box in code joins with."""
    tags = {t for runs in join_lines().values() for run in runs for t in run}
    for path in (REPO / "tofu").rglob("*.tf"):
        if POLICY.parent in path.parents:
            continue
        for m in re.finditer(r"tags\s*=\s*\[([^\]]*)\]", path.read_text(errors="replace")):
            tags |= set(re.findall(r'"(tag:[a-z0-9-]+)"', m.group(1)))
        # Shared host modules accept one scalar join tag from each caller.
        tags |= set(re.findall(r'\btailnet_tag\s*=\s*"(tag:[a-z0-9-]+)"', path.read_text(errors="replace")))
    for d in devices().values():
        tags |= set(d)
    return tags


class OneSshDoorTests(unittest.TestCase):
    """One SSH door per box (Samuel, 26 Oct 2026)."""

    def test_every_exception_has_a_date_that_has_not_passed(self) -> None:
        today = datetime.date.today()
        for row in ssh_exceptions():
            ends = datetime.date.fromisoformat(row["ends"])
            self.assertGreaterEqual(ends, today, f"SSH exception {row['where']} ended on {ends}")

    def test_every_tailscale_ssh_rule_is_an_exception(self) -> None:
        listed = {row["where"] for row in ssh_exceptions()}
        for rule in policy()["ssh"]:
            for dst in rule["dst"]:
                self.assertIn(dst, listed, f"ssh rule to {dst} has no row in docs/ssh-exceptions.md")

    def test_no_code_turns_on_tailscale_ssh_outside_an_exception(self) -> None:
        listed = {row["where"] for row in ssh_exceptions()}
        found = []
        for top in ("tofu", "ansible"):
            for path in (REPO / top).rglob("*"):
                if path.suffix not in (".tftpl", ".yaml", ".yml", ".sh", ".j2", ".tf"):
                    continue
                for line in path.read_text(errors="replace").splitlines():
                    code = line.split("#", 1)[0]
                    if TAILSCALE_SSH.search(code):
                        found.append(str(path.relative_to(REPO)))
        for f in found:
            self.assertTrue(any(f.startswith(w.rstrip("/") + "/") for w in listed), f"{f} turns on Tailscale SSH and is not in docs/ssh-exceptions.md")


class OneTagPerBoxTests(unittest.TestCase):
    """One role tag per box, plus the remote desktop add-on."""

    def test_every_exception_has_a_date_that_has_not_passed(self) -> None:
        today = datetime.date.today()
        for row in tag_exceptions():
            ends = datetime.date.fromisoformat(row["ends"])
            self.assertGreaterEqual(ends, today, f"tag exception {row['where']} ended on {ends}")

    def test_each_box_stack_joins_with_one_tag(self) -> None:
        for path, runs in join_lines().items():
            for run in runs:
                self.assertEqual(len(run), 1, f"{path} joins with {run}: one role tag per box")

    def test_each_device_has_one_role_tag_or_an_exception(self) -> None:
        listed = {row["where"] for row in tag_exceptions()}
        for name, tags in devices().items():
            roles = [t for t in tags if t != ADD_ON]
            if name in listed:
                continue
            self.assertLessEqual(len(roles), 1, f"{name} in devices.yaml has role tags {roles}")

    def test_each_tag_owner_has_a_box_in_code_or_an_exception(self) -> None:
        listed = {row["where"] for row in tag_exceptions()}
        in_code = tags_in_code() | CLIENT_TAGS
        for tag in policy()["tagOwners"]:
            self.assertTrue(tag in in_code or tag in listed, f"{tag} has no box in code and no row in docs/tag-exceptions.md")


if __name__ == "__main__":
    unittest.main(verbosity=2)
