"""Exercise the operation boundary without any live provider or access grants."""
from dataclasses import replace
from pathlib import Path
import runpy
import tempfile
import time
import unittest
from unittest.mock import Mock
from uuid import uuid4

module = runpy.run_path(str(Path(__file__).with_name("retirement.py")))
Ledger, Target, Snapshot, preview, Refused = (
    module[name] for name in ("Ledger", "Target", "Snapshot", "preview", "Refused"))


def fixture():
    target = Target("account", "box", "provider", uuid4(), uuid4(), 2)
    return Snapshot(target, "old", "syd", "small", (uuid4(),), lifecycle="retired",
                    inventory_complete=True, registry_exclusive=True, source_fenced=True,
                    replacement_active=True, replacement_healthy=True, routes_switched=True,
                    monitoring_switched=True, backups_switched=True, storage_verified=True,
                    disks_detached=True, active_instance=target.replacement, source_present=True)


class Retirement(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "operations.db"
        self.ledger = self.open()
        self.current = fixture()
        self.approve = Mock(side_effect=lambda plan: str(plan.operation))
        self.destroy = Mock(side_effect=self.absent)

    def open(self):
        ledger = Ledger(self.path)
        self.addCleanup(ledger.db.close)
        return ledger

    def absent(self, account, instance):
        self.assertEqual((account, instance), ("provider", self.current.target.instance))
        self.assertEqual(self.open().db.execute(
            "SELECT phase FROM retirements WHERE instance=?", (str(instance),)).fetchone(), ("pending",))
        self.current = replace(self.current, source_present=False)

    def observe(self, target):
        return self.current

    def plan(self):
        return preview(self.current.target, "operator", "installed", self.observe)

    def run_plan(self, plan):
        return self.ledger.execute(plan, self.observe, self.approve, self.destroy)

    def test_two_targets_one_version(self):
        for _ in range(2):
            self.current = fixture()
            plan = self.plan()
            self.assertEqual(self.run_plan(plan), "verified")
            self.assertEqual(self.approve.call_args.args, (plan,))
            self.assertEqual(self.current, replace(plan.snapshot, source_present=False))
        self.assertEqual((self.approve.call_count, self.destroy.call_count), (2, 2))

    def test_no_write_if_absent(self):
        self.current = replace(self.current, source_present=False)
        plan = self.plan()
        self.assertEqual(plan.action, "record-absence")
        self.assertEqual(self.run_plan(plan), "verified")
        self.destroy.assert_not_called()

    def test_refuse_unsafe_or_unknown_evidence(self):
        original = self.current
        for key, value in vars(original).items():
            if value is True and key != "source_present":
                for invalid in (False, None, 1):
                    self.current = replace(original, **{key: invalid})
                    with self.subTest(key=key, invalid=invalid), self.assertRaisesRegex(Refused, key):
                        self.plan()
        for change in (dict(active_instance=original.target.instance), dict(lifecycle="active"),
                       dict(source_present=None), dict(retained_disks=(original.target.instance,)),
                       dict(target=replace(original.target, instance=original.target.replacement))):
            self.current = replace(original, **change)
            with self.assertRaises(Refused):
                self.plan()

    def test_stale_or_changed_target(self):
        plan = self.plan()
        for change in (dict(plan="private-value"), dict(retained_disks=()), dict(source_present=False),
                       dict(target=replace(self.current.target, revision=3))):
            self.current = replace(plan.snapshot, **change)
            with self.assertRaises(Refused) as error:
                self.run_plan(plan)
            self.assertNotIn("private-value", str(error.exception))
        self.approve.assert_not_called()
        self.destroy.assert_not_called()

    def test_invalid_approval_or_action(self):
        plan = self.plan()
        self.approve.side_effect = lambda _: None
        for candidate in (plan, replace(plan, action="record-absence")):
            with self.assertRaises(Refused):
                self.run_plan(candidate)
        self.destroy.assert_not_called()

    def test_lost_response_restarts_read_only(self):
        plan = self.plan()
        self.destroy.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.run_plan(plan)
        self.ledger.db.close()
        self.ledger = self.open()
        for duplicate in (plan, self.plan()):
            with self.assertRaises(Refused):
                self.run_plan(duplicate)
        self.assertEqual(self.ledger.reconcile(plan, self.observe), "pending")
        self.current = replace(self.current, source_present=False)
        self.assertEqual(self.ledger.reconcile(plan, self.observe), "verified")
        self.assertEqual(self.destroy.call_count, 1)

    def test_acknowledgement_is_not_completion(self):
        plan = self.plan()
        self.destroy.side_effect = None
        self.assertEqual(self.run_plan(plan), "pending")
        for change in (dict(replacement_healthy=False), dict(retained_disks=()),
                       dict(inventory_complete=False)):
            self.current = replace(plan.snapshot, source_present=False, **change)
            with self.assertRaises(Refused):
                self.ledger.reconcile(plan, self.observe)
        self.assertEqual(self.destroy.call_count, 1)

    def test_registered_retirement_with_detached_volume(self):
        db = self.ledger.db
        module["inventory"](db)
        self.current = replace(self.current, replacement_label="live", firewall=str(uuid4()),
                               ongoing_cost="Keep replacement and disk charges")
        state = self.current
        old, peer = str(state.target.instance), str(state.target.replacement)
        members = {uid: dict(label=label, plan=state.plan, region=state.region,
                             firewall_group_id=state.firewall) for uid, label in [(old, "old"), (peer, "live")]}
        module["register"](db, state, dict(members=members, description="group", rule={}))
        selector, = db.execute("SELECT selector FROM eligible").fetchone()
        machines = [dict(values, id=uid, status="active", power_status="running",
                         server_status="ok", features=[]) for uid, values in members.items()]
        machines.append(dict(id=str(uuid4()), firewall_group_id="unrelated"))
        blocks = [dict(id=str(state.retained_disks[0]), attached_to_instance="")]

        def read(snapshot, evidence):
            return module["vultr_snapshot"](snapshot, evidence, lambda path: None,
                                            lambda _, kind: machines if kind == "instances" else blocks,
                                            lambda *args, **kwargs: None)

        def delete(path):
            self.assertEqual(path, "instances/" + old)
            machines.pop(0)

        approve = Mock(return_value="receipt")
        def run():
            return module["retire"](self.ledger, selector, read, delete, approve,
                                    "operator", "installed", time.monotonic(), lambda: None)

        disk = blocks.pop()
        with self.assertRaisesRegex(Refused, "missing disk"):
            run()
        approve.assert_not_called()
        blocks.append(disk)
        self.assertEqual(run(), "verified")
        self.assertIn(disk["id"], approve.call_args.args[0])
        self.assertEqual(machines[0]["id"], peer)
        self.assertEqual(blocks, [disk])
        with self.assertRaisesRegex(Refused, "existing intent"):
            run()
        approve.assert_called_once()

    def test_duplicate_approval_reference(self):
        self.approve.side_effect = lambda _: "same-receipt"
        self.run_plan(self.plan())
        self.current = fixture()
        with self.assertRaises(Refused):
            self.run_plan(self.plan())
        self.assertEqual(self.destroy.call_count, 1)


if __name__ == "__main__":
    unittest.main()
