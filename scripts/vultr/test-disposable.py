"""Test the actual wire, gate and SQLite owner against an isolated provider."""
import contextlib
import io
from pathlib import Path
import runpy
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

HERE = Path(__file__).resolve().parent
FILES = HERE.parents[1] / "ansible/roles/gateway-runner/files"
gateway = SimpleNamespace(**runpy.run_path(str(HERE / "gateway.py")))
trial = SimpleNamespace(**runpy.run_path(str(HERE / "disposable.py")))
core = SimpleNamespace(**runpy.run_path(str(HERE / "retirement.py")))
direct = SimpleNamespace(**runpy.run_path(str(FILES / "platform-role-direct")))
SHA = "a" * 40
BATCH = "0123456789ab"


class Provider:
    def __init__(self):
        self.instances = {}
        self.blocks = []
        self.group = None
        self.writes = []
        self.lost = False

    def request(self, key, method, path, body=None):
        assert key == "fixture"
        if method != "GET":
            self.writes.append((method, path))
        if method == "POST":
            row = dict(body, id=str(uuid4()))
            if path == "firewalls":
                self.group = dict(row, rule_count=0)
                return {"firewall_group": row}
            if path.endswith("/rules"):
                self.rule = body
                self.group["rule_count"] = 1
                return {"firewall_rule": body}
            assert self.rule == trial.RULE
            assert path == "instances" and body["firewall_group_id"] == self.group["id"]
            self.instances[row["id"]] = dict(row, status="active", power_status="running",
                                              server_status="ok", features=[], block_devices=[])
            return {"instance": row}
        if method == "DELETE":
            if path == "firewalls/" + self.group["id"]:
                assert not self.instances
                self.group = None
            else:
                del self.instances[path.removeprefix("instances/")]
                if self.lost:
                    raise TimeoutError()
            return
        assert method == "GET"
        if path.startswith("firewalls/"):
            if not self.group:
                return None
            if "/rules?" in path:
                return dict(firewall_rules=[self.rule], meta=dict(total=1, links={"next": ""}))
            assert path.endswith(self.group["id"])
            return {"firewall_group": dict(self.group, instance_count=len(self.instances))}
        if path.startswith("instances/"):
            return self.instances.get(path.split("/")[1])
        if path == "regions/syd/availability":
            return {"available_plans": [trial.PLAN]}
        kind = path.split("?")[0]
        rows = {"firewalls": [self.group] if self.group else [], "instances": list(self.instances.values()), "blocks": self.blocks,
                "plans": [dict(id=trial.PLAN, locations=["syd"], monthly_cost=5)]}[kind]
        return {"firewall_groups" if kind == "firewalls" else kind: rows, "meta": dict(total=len(rows), links={"next": ""})}


class Disposable(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.client = Provider()
        self.receipts = []
        self.change = lambda: None
        self.account = gateway.ROOT.name
        self.session = "fixture"
        self.retry_of = None
        self.trial_failed = False
        self.shelf = Path(self.tmp.name) / self.account
        self.shelf.mkdir()
        self.sha = SHA
        self.capture = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.capture))
        self.enterContext(patch.dict(gateway.execute.__globals__, ROOT=self.shelf,
                                     provider_key=lambda _: "fixture", request=self.client.request))
        self.invoke("setup")
        self.a, self.b, self.peer = self.client.instances
        import sqlite3
        with contextlib.closing(sqlite3.connect(self.shelf / "trials.sqlite")) as db:
            self.keys = dict(db.execute("SELECT slot,selector FROM resources JOIN eligible ON instance=id"))

    def load(self, *_):
        return None

    def admitted_session(self, *_):
        return self.session

    def authorize(self, host, sha):
        self.assertEqual((host, sha), (direct.TARGET, self.sha))
        self.assertIsNone(self.approved)
        self.receipts.append(self.trial_digest)
        self.change()
        self.approved = None, {"job": str(uuid4()), "preview_sha256": self.trial_digest}
        self.trial_deadline = time.monotonic() + 60

    def invoke(self, step):
        self.approved = None
        self.journal = "trial-" + BATCH + "-" + getattr(self, "keys", {}).get(step, step)
        self.assertEqual(direct.parse_request(["vultr-retire", SHA, self.journal]),
                         (SHA, self.journal, None))
        return gateway.execute(core, trial, self, time.monotonic())

    def firewall_only(self):
        import sqlite3
        with contextlib.closing(sqlite3.connect(self.shelf / "trials.sqlite")) as db:
            db.execute("DELETE FROM resources WHERE slot!='fw'")
            db.execute("DELETE FROM eligible")
            db.commit()
        self.client.instances.clear()
        self.client.writes.clear()
        self.sha = "b" * 40

    def test_firewall_only_cleanup_after_interrupted_setup(self):
        self.firewall_only()
        fw = self.client.group["id"]
        def request(key, method, path, body=None):
            if "/rules?" in path:
                return dict(firewall_rules=[self.client.rule])
            return self.client.request(key, method, path, body)
        with patch.dict(gateway.execute.__globals__, request=request):
            self.invoke("check")
            self.assertIn("No VM allocation attempted", self.capture.getvalue())
            self.assertEqual(self.invoke("abort"), 0)
        self.assertEqual(self.client.writes, [("DELETE", "firewalls/" + fw)])
        self.assertIsNone(self.client.group)

    def test_no_vm_recovery_uses_complete_membership_when_counts_omitted(self):
        self.firewall_only()
        del self.client.group["rule_count"]
        real = self.client.request
        def request(key, method, path, body=None):
            response = real(key, method, path, body)
            if response and "firewall_group" in response:
                del response["firewall_group"]["instance_count"]
            return response
        with patch.dict(gateway.execute.__globals__, request=request):
            self.assertEqual(self.invoke("check"), 0)
            self.assertEqual(self.invoke("abort"), 0)
        self.assertIsNone(self.client.group)

    def test_no_vm_recovery_rejects_conflicting_membership(self):
        self.firewall_only()
        for count in (1, "1", None, False):
            with patch.dict(self.client.group, instance_count=count), self.assertRaisesRegex(
                    trial.Hold, "instance_count"):
                self.invoke("abort")
        self.client.instances[self.peer] = dict(id=self.peer, firewall_group_id=self.client.group["id"])
        with self.assertRaisesRegex(trial.Hold, "attached"):
            self.invoke("abort")
        self.assertFalse(self.client.writes)

    def test_firewall_only_drift_blocks_removal(self):
        self.firewall_only()
        self.change = lambda: self.client.rule.update(subnet_size=0)
        with self.assertRaisesRegex(trial.Hold, "rules"):
            self.invoke("abort")
        self.assertFalse(self.client.writes)

    def test_firewall_only_equivalent_wire_fields(self):
        self.firewall_only()
        self.client.rule.pop("ip_type")
        self.client.rule.update(type="v4", protocol="ICMP", subnet_size="32", action="ACCEPT")
        self.assertEqual(self.invoke("check"), 0)
        self.assertEqual(self.invoke("abort"), 0)
        self.assertIsNone(self.client.group)

    def test_isolated_source_must_repeat_the_verified_host(self):
        self.firewall_only()
        for source in ("192.0.2.1", "192.0.2.1/32"):
            with patch.dict(self.client.rule, source=source):
                self.assertEqual(self.invoke("check"), 0)
        for source in ("192.0.2.1/24", "192.0.2.2", "cloudflare", False):
            with patch.dict(self.client.rule, source=source), self.assertRaisesRegex(
                    trial.Hold, "source nonempty"):
                self.invoke("abort")
        self.client.rule["source"] = "192.0.2.1/32"
        self.change = lambda: self.client.rule.update(subnet_size=24)
        with self.assertRaisesRegex(trial.Hold, "subnet_size changed"):
            self.invoke("abort")
        self.assertFalse(self.client.writes)

    def test_rule_diagnostics_redact_provider_data_and_block_approval(self):
        self.firewall_only()
        self.client.rule.update(subnet="private", source="private", type="v6",
                                subnet_size=False, action="drop", notes="private")
        del self.client.rule["protocol"]
        with self.assertRaises(trial.Hold) as error:
            self.invoke("abort")
        for field in ("protocol missing", "subnet changed", "source nonempty", "type changed",
                      "subnet_size wrong type", "action changed", "notes nonempty"):
            self.assertIn(field, str(error.exception))
        self.assertNotIn("private", str(error.exception))
        self.assertEqual(len(self.receipts), 1)
        self.assertFalse(self.client.writes)

    def test_replacing_equivalent_rule_invalidates_cleanup_approval(self):
        self.firewall_only()
        self.client.rule.update(id=1, source="192.0.2.1/32")
        self.change = lambda: self.client.rule.update(id=2)
        with self.assertRaisesRegex(trial.Hold, "changed during approval"):
            self.invoke("abort")
        self.assertFalse(self.client.writes)

    def test_firewall_only_already_absent(self):
        self.firewall_only()
        self.client.group = None
        self.assertEqual(self.invoke("abort"), 0)
        self.assertFalse(self.client.writes)

    def test_same_install_two_deletes_and_cleanup(self):
        for slot, uid in (("a", self.a), ("b", self.b)):
            self.invoke("check")
            before = len(self.receipts)
            self.assertEqual(self.invoke(slot), 0)
            self.assertEqual(len(self.receipts), before + 1)
            self.assertEqual(self.client.writes[-1], ("DELETE", "instances/" + uid))
            self.assertIn(self.peer, self.client.instances)
            with self.assertRaises(core.Refused):
                self.invoke(slot)
        self.assertEqual(self.invoke("close"), 0)
        self.assertEqual(len(self.receipts), 4)
        self.assertFalse(self.client.instances)
        self.assertIsNone(self.client.group)
        self.assertNotIn(self.peer, self.capture.getvalue())

    def test_refuse_foreign_targets_and_early_cleanup(self):
        for slot in ("p", self.peer, "a extra", "A", "../../a", "single"):
            with self.assertRaises(ValueError):
                self.invoke(slot)
        for step in ("setup", "close", "abort"):
            with self.assertRaises(trial.Hold):
                self.invoke(step)
        self.assertEqual(len(self.client.writes), 5)

    def test_after_approval_changes_block_dispatch(self):
        self.change = lambda: self.client.blocks.append(dict(id=str(uuid4()), attached_to_instance=self.a))
        with self.assertRaisesRegex(core.Refused, "attached"):
            self.invoke("a")
        self.assertEqual(len(self.client.writes), 5)

    def test_refuse_drift_and_unhealthy_peer(self):
        for uid, field in ((self.a, "plan"), (self.peer, "power_status"),
                           (self.a, "hostname"), (self.b, "firewall_group_id")):
            with patch.dict(self.client.instances[uid], {field: "other"}), self.assertRaises(core.Refused):
                self.invoke("a")
        with patch.dict(self.client.group, rule_count=2), self.assertRaises(trial.Hold):
            self.invoke("b")
        self.assertEqual(len(self.receipts), 1)

    def test_version_change_and_rule_drift(self):
        self.sha = "b" * 40
        with self.assertRaisesRegex(trial.Hold, "version"):
            self.invoke("a")
        self.sha = SHA
        self.client.rule["subnet_size"] = 0
        with self.assertRaisesRegex(trial.Hold, "rules"):
            self.invoke("a")
        self.assertEqual(len(self.receipts), 1)

    def test_partial_abort_preserves_unknown_allocation(self):
        import sqlite3
        db = sqlite3.connect(self.shelf / "trials.sqlite")
        with db:
            db.execute("UPDATE resources SET id=NULL WHERE slot='p'")
        db.close()
        with self.assertRaisesRegex(trial.Hold, "unexpected trial member"):
            self.invoke("abort")
        self.assertEqual(len(self.client.writes), 5)
        del self.client.instances[self.peer]
        with self.assertRaisesRegex(trial.Hold, "registered resources removed"):
            self.invoke("abort")
        self.assertFalse(self.client.instances)
        self.assertIsNone(self.client.group)

    def test_late_absence_does_not_rewrite_timing(self):
        real = self.client.request
        def uncertain(key, method, path, body=None):
            if method == "DELETE":
                raise TimeoutError()
            return real(key, method, path, body)
        with patch.dict(gateway.execute.__globals__, request=uncertain):
            self.journal = "trial-" + BATCH + "-" + self.keys["a"]
            self.approved = None
            self.assertEqual(gateway.execute(core, trial, self, time.monotonic() - 32), 1)
        self.assertIn("peer=unconfirmed", self.capture.getvalue())
        del self.client.instances[self.a]
        self.invoke("check")
        self.assertIn("verified timed pending", self.capture.getvalue())

    def qualify_cleanup(self, entries):
        argv = ["vultr-retire", self.sha, "trial-" + BATCH + "-abort"]
        gate = direct.Approval(None, None, self.shelf, argv)
        gate.journal_owner = lambda: SimpleNamespace(journal_entries=lambda *a, **kw: entries)
        gate.qualify(None, None, None)
        self.retry_of = gate.retry_of
        self.trial_failed = gate.trial_failed

    def test_upgrade_allows_cleanup_only(self):
        self.sha = "b" * 40
        self.qualify_cleanup([])
        with self.assertRaisesRegex(trial.Hold, "version"):
            self.invoke("b")
        self.assertEqual(self.invoke("abort"), 0)
        self.assertFalse(self.client.instances)
        self.assertIsNone(self.client.group)

    def test_interrupted_start_can_remove_remaining_members(self):
        self.invoke("a")
        self.qualify_cleanup([dict(event="start", journal=self.journal, operation=direct.TRIAL,
                                   target=direct.TARGET, job="first", source=SHA)])
        self.assertEqual(self.retry_of, self.journal)
        self.assertEqual(self.invoke("abort"), 0)
        self.assertFalse(self.client.instances)
        self.assertEqual(self.client.writes.count(("DELETE", "instances/" + self.a)), 1)

    def test_interrupted_start_cannot_repeat_uncertain_delete(self):
        self.journal = "trial-" + BATCH + "-" + self.keys["a"]
        self.approved = None
        with patch.dict(gateway.execute.__globals__, request=lambda k,m,p,b=None:
                        self.client.request(k,m,p,b) if m == "GET" else None):
            self.assertEqual(gateway.execute(core, trial, self, time.monotonic() - 32), 1)
        self.qualify_cleanup([dict(event="start", journal=self.journal, operation=direct.TRIAL,
                                   target=direct.TARGET, job="first", source=SHA)])
        with self.assertRaisesRegex(trial.Hold, "unresolved"):
            self.invoke("abort")
        self.assertEqual(len(self.client.writes), 5)

    def test_unknown_selection_or_changed_owner_never_dispatches(self):
        import sqlite3
        with self.assertRaisesRegex(core.Refused, "unknown selection"):
            self.invoke(uuid4().hex)
        with contextlib.closing(sqlite3.connect(self.shelf / "trials.sqlite")) as db:
            db.execute("UPDATE resources SET id=? WHERE slot='a'", (str(uuid4()),))
            db.commit()
        with self.assertRaisesRegex(trial.Hold, "exclusive"):
            self.invoke("a")
        self.assertEqual(len(self.receipts), 1)
        self.assertEqual(len(self.client.writes), 5)

    def test_changed_selection_after_approval(self):
        import sqlite3
        def revoke():
            with contextlib.closing(sqlite3.connect(self.shelf / "trials.sqlite")) as db:
                db.execute("DELETE FROM eligible WHERE selector=?", (self.keys["a"],))
                db.commit()
        self.change = revoke
        with self.assertRaisesRegex(core.Refused, "stale"):
            self.invoke("a")
        self.assertEqual(len(self.client.writes), 5)

    def test_expired_session_does_not_delete(self):
        sessions = iter([self.session, "expired"])
        self.admitted_session = lambda *_: next(sessions)
        self.journal = "trial-" + BATCH + "-" + self.keys["a"]
        self.approved = None
        with self.assertRaises(core.NotSent):
            gateway.execute(core, trial, self, time.monotonic())
        self.assertEqual(len(self.client.writes), 5)
        del self.admitted_session
        self.trial_failed = True
        self.assertEqual(self.invoke("abort"), 0)
        self.assertFalse(self.client.instances)

    def test_unhealthy_peer_allows_separate_cleanup(self):
        self.client.instances[self.peer]["power_status"] = "stopped"
        self.assertEqual(self.invoke("abort"), 0)
        self.assertFalse(self.client.instances)

    def test_absent_peer_allows_separate_cleanup(self):
        del self.client.instances[self.peer]
        self.assertEqual(self.invoke("abort"), 0)
        self.assertFalse(self.client.instances)

    def test_unsent_close_can_be_cleaned_up(self):
        self.invoke("a")
        self.invoke("b")
        self.admitted_session = lambda *_: "expired"
        with self.assertRaises(core.NotSent):
            self.invoke("close")
        del self.admitted_session
        self.trial_failed = True
        self.assertEqual(self.invoke("abort"), 0)
        self.assertEqual(self.client.writes.count(("DELETE", "instances/" + self.peer)), 1)

    def test_shared_firewall_blocks_delete(self):
        self.client.instances[str(uuid4())] = dict(self.client.instances[self.peer], id=str(uuid4()))
        with self.assertRaisesRegex(core.Refused, "shared firewall"):
            self.invoke("a")
        self.assertEqual(len(self.client.writes), 5)

    def test_missing_instance_never_dispatches(self):
        del self.client.instances[self.a]
        self.assertEqual(self.invoke("a"), 0)
        self.assertEqual(len(self.client.writes), 5)
        self.assertIn("record-absence", self.capture.getvalue())

    def test_lost_reply_only_one_dispatch(self):
        self.client.lost = True
        self.assertEqual(self.invoke("a"), 0)
        self.assertEqual(len(self.client.writes), 6)
        self.assertIn("verified", self.capture.getvalue())


if __name__ == "__main__":
    unittest.main()
