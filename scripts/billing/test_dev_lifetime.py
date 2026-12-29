"""Private local wallet and synthetic provider boundary."""
import unittest
from decimal import Decimal
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import test_dev_credit_host as fixtures
from dev_lifetime import Lifetime
from dev_resources import Resources
from router_runtime import Held


class TestLifetime(unittest.TestCase):
    def setUp(self):
        host = fixtures.Host("test_host_and_combined_rounding")
        self.addCleanup(host.doCleanups)
        host.setUp()
        self.host = host
        self.p = host.order
        self.ops = Mock()
        runner = Path(__file__).resolve().parents[2] / "ansible/roles/gateway-runner/files/platform-order-runner"
        self.ops.runner = SimpleNamespace(**runpy.run_path(str(runner)))
        self.sku = self.ops.runner.BUILDS["team-cloud"]["plans"][0]
        self.ops.saved_plan.side_effect = lambda *args: (self.plan(*args), "b"*64)
        self.ops.approved_terms.side_effect = lambda *args: (self.sku, self.ops.runner.grant_digest(self.plan(*args)), "b"*64)
        self.now = fixtures.funding.NOW
        self.ops.now_ms.side_effect = lambda: self.now
        self.instance = str(uuid4())
        self.resources = Resources(self.instance, str(uuid4()), str(uuid4()))
        self.ops.applied_resources.return_value = self.resources
        self.gone = False
        self.ops.read_vultr.side_effect = self.read
        self.ops.destroy_once.side_effect = self.destroy
        for k in ("authoritative_time", "timer_verified", "fresh_plan_verified",
                  "absence_verified", "billing_stopped"):
            getattr(self.ops, k).return_value = True
        self.life = self.restart()
        host.a.arm.side_effect = self.life.arm
        host.a.armed.side_effect = self.life.armed
        host.a.launch_once.side_effect = self.life.launch_once
        host.provider.credit.update(balance=50)
        self.h = host.host()
        self.h.offer()

    def plan(self, pin, key, phase):
        create = phase == "create"
        label = "prod-gw-" + pin.box_id + "-01"
        ids = self.resources
        records = {
            "vultr_instance.gateway": dict(label=label, hostname=label, region="syd", plan=self.sku,
                backups="disabled", tags=["customer", "env:prod", "role:gw", "client:" + pin.account_id,
                                           "box:" + pin.box_id]),
            "vultr_block_storage.worktrees": dict(label=label + "-worktrees", size_gb=40, region="syd",
                                                  block_type="high_perf"),
            "vultr_firewall_group.gateway": dict(description=label + ": no inbound rule (tofu/customers)")}
        if not create:
            records["vultr_instance.gateway"].update(id=ids.instance, firewall_group_id=ids.firewall)
            records["vultr_block_storage.worktrees"].update(id=ids.disk, attached_to_instance=ids.instance)
            records["vultr_firewall_group.gateway"].update(id=ids.firewall)
        links = {"vultr_instance.gateway": ("firewall_group_id", "vultr_firewall_group.gateway"),
                 "vultr_block_storage.worktrees": ("attached_to_instance", "vultr_instance.gateway")}
        module = dict(resources=[dict(address=k, expressions={field: dict(references=[target+".id", target])})
                                 for k, (field, target) in links.items()])
        config = dict(root_module=dict(module_calls=dict(team_cloud=dict(module=module))))
        return dict(configuration=config, resource_changes=[dict(mode="managed", type=k.split(".")[0],
                     address='module.team_cloud["' + pin.box_id + '"].' + k,
                     change=dict(actions=[phase], after=v if create else None, before=None if create else v,
                                 after_unknown={links[k][0]: True} if create and k in links else {}))
                     for k, v in records.items()])

    def read(self, path):
        endpoint = path.split("/")[2].split("?")[0]
        group = "firewall_groups" if endpoint == "firewalls" else endpoint
        label = "prod-gw-" + self.p.box_id + "-01"
        ids = self.resources
        row = dict(instances=dict(id=ids.instance, label=label, firewall_group_id=ids.firewall, region="syd"),
                   blocks=dict(id=ids.disk, label=label + "-worktrees", region="syd", size_gb=40,
                               attached_to_instance=ids.instance, block_type="high_perf"),
                   firewalls=dict(id=ids.firewall, description=label + ": no inbound rule (tofu/customers)"))[endpoint]
        if path == "/v2/" + endpoint + "?per_page=500":
            rows = [] if self.gone else [row]
            return 200, {group: rows, "meta": dict(links=dict(next=None), total=len(rows))}
        self.assertEqual(path, "/v2/" + endpoint + "/" + row["id"])
        return (404, {"error": "Not found"}) if self.gone else (200, {group[:-1]: row})

    def destroy(self, pin, key, resources, stack, digest):
        self.assertEqual(stack, "tofu/customers@box-" + pin.box_id)
        self.assertEqual(digest, self.ops.approved_terms(pin, key, "delete")[2])
        self.assertEqual((pin, key, resources), (self.p, self.life.key, self.resources))
        self.gone = True

    def restart(self):
        return Lifetime(self.host.w, self.p, self.ops)

    def test_create_rejects_existing_or_unproven_links(self):
        from dev_resources import check_plan
        for i, field in enumerate(("firewall_group_id", "attached_to_instance")):
            for cause in ("existing", "unproven", "foreign"):
                with self.subTest(field=field, cause=cause):
                    plan = self.plan(self.p, self.life.key, "create")
                    change = plan["resource_changes"][i]["change"]
                    if cause == "existing":
                        change["after"][field] = str(uuid4())
                    elif cause == "unproven":
                        change["after_unknown"].clear()
                    else:
                        mod = plan["configuration"]["root_module"]["module_calls"]["team_cloud"]["module"]
                        mod["resources"][i]["expressions"][field]["references"] = ["var.other"]
                    self.assertRaises(Held, check_plan, self.ops.runner, self.p, plan, sku=self.sku,
                                      expected_digest=self.ops.runner.grant_digest(plan))

    def test_only_generated_tunnel_input_may_be_deferred(self):
        from dev_resources import check_plan
        plan = self.plan(self.p, self.life.key, "create")
        prefix = 'module.team_cloud["' + self.p.box_id + '"].'
        full = prefix + "module.edge"
        path = "module.team_cloud.module.edge"
        instance = dict(status="unknown", address=dict(module=full, to_display=full + ".var.tunnel_secret"))
        check = dict(status="unknown", instances=[instance], address=dict(
            kind="var", module=path, name="tunnel_secret", to_display=path + ".var.tunnel_secret"))
        plan["checks"] = [check]
        args = dict(token_from_secret=dict(constant_value=True), tunnel_secret=dict(
            references=["random_bytes.tunnel_secret.base64", "random_bytes.tunnel_secret"]))
        mod = plan["configuration"]["root_module"]["module_calls"]["team_cloud"]["module"]
        mod["module_calls"] = dict(edge=dict(expressions=args))
        source = dict(actions=["create"], after=dict(length=32), after_unknown=dict(base64=True))
        plan["resource_changes"].append(dict(mode="managed", type="random_bytes",
            address=prefix + "random_bytes.tunnel_secret", change=source))

        def verify():
            return check_plan(self.ops.runner, self.p, plan, sku=self.sku,
                              expected_digest=self.ops.runner.grant_digest(plan))
        self.assertEqual(verify(), self.ops.runner.box_state(self.p.box_id))
        for target, key, value in [(check, "status", "fail"), (instance, "status", "fail"),
                                   (check["address"], "name", "other"), (instance["address"], "module", "other"),
                                   (source["after"], "length", 8), (source["after_unknown"], "base64", False),
                                   (args, "tunnel_secret", dict(references=["var.other"])),
                                   (plan, "checks", [check, check])]:
            with patch.dict(target, {key: value}):
                self.assertRaises(Held, verify)

    def test_changed_saved_file(self):
        self.ops.saved_plan.side_effect = lambda *args: (self.plan(*args), "d"*64)
        self.assertRaises(Held, self.h.poll)
        self.ops.apply_once.assert_not_called()

    def test_changed_quote_before_launch(self):
        self.ops.approved_terms.side_effect = None
        self.ops.approved_terms.return_value = self.sku, "a"*64, "b"*64
        self.assertRaises(Held, self.h.poll)
        self.ops.apply_once.assert_not_called()

    def test_wrong_disk_in_approved_delete_plan(self):
        self.h.poll()
        self.now += 1800000
        plan = self.plan(self.p, self.life.key, "delete")
        plan["resource_changes"][1]["change"]["before"]["id"] = str(uuid4())
        self.ops.saved_plan.side_effect = None
        self.ops.saved_plan.return_value = plan, "b"*64
        self.ops.approved_terms.side_effect = None
        self.ops.approved_terms.return_value = self.sku, self.ops.runner.grant_digest(plan), "b"*64
        self.assertRaises(Held, self.life.sweep)
        self.ops.destroy_once.assert_not_called()

    def test_timer_required(self):
        self.ops.timer_verified.return_value = False
        self.assertRaises(Held, self.h.poll)
        self.ops.apply_once.assert_not_called()
        self.assertFalse(self.life.sweep())

    def test_expiry_after_uncertain_create(self):
        self.ops.apply_once.side_effect = TimeoutError
        self.assertRaises(TimeoutError, self.h.poll)
        self.assertIsNone(self.h.poll())
        self.assertRaises(Held, self.life.launch_once, *self.host.a.launch_once.call_args.args)
        self.ops.apply_once.assert_called_once()
        self.assertFalse(self.restart().sweep())
        self.now += 1800000
        self.assertTrue(self.restart().sweep())
        self.ops.destroy_once.assert_called_once()

    def test_no_instance_after_timeout(self):
        self.ops.apply_once.side_effect = TimeoutError
        self.assertRaises(TimeoutError, self.h.poll)
        self.ops.applied_resources.side_effect = Held("no exact match")
        self.now += 1800000
        self.assertRaises(Held, self.restart().sweep)
        self.ops.destroy_once.assert_not_called()
        self.assertIsNone(self.h.poll())
        self.ops.apply_once.assert_called_once()

    def test_crash_before_delete_requires_reconciliation(self):
        self.h.poll()
        self.now += 1800000
        self.ops.destroy_once.side_effect = SystemExit
        self.assertRaises(SystemExit, self.life.sweep)
        self.gone = True
        self.ops.absence_verified.return_value = False
        self.assertRaises(Held, self.restart().sweep)
        self.assertRaises(Held, self.restart().settle, {})
        self.ops.destroy_once.assert_called_once()

    def test_wrong_instance_or_early_stop(self):
        self.assertEqual(self.h.poll(), self.instance)
        self.assertRaises(Held, self.life.remove)
        self.ops.applied_resources.return_value = Resources(str(uuid4()), self.resources.disk, self.resources.firewall)
        self.now += 1800000
        self.assertRaises(Held, self.restart().sweep)
        self.ops.destroy_once.assert_not_called()

    def test_remaining_disk_or_firewall_blocks_settlement(self):
        self.h.poll()
        self.now += 1800000
        def partial(path):
            self.gone = self.ops.destroy_once.called and "/blocks" not in path
            return self.read(path)
        self.ops.read_vultr.side_effect = partial
        self.assertRaises(Held, self.life.sweep)
        self.assertRaises(Held, self.life.settle, {})
        def incomplete(path):
            self.gone = True
            status, response = self.read(path)
            if path == "/v2/firewalls?per_page=500":
                response["meta"]["links"]["next"] = "another"
            return status, response
        self.ops.read_vultr.side_effect = incomplete
        self.assertRaises(Held, self.restart().sweep)
        self.ops.destroy_once.assert_called_once()
        self.ops.billing_stopped.assert_not_called()

    def test_replaced_disk_and_ambiguous_ownership(self):
        self.h.poll()
        self.now += 1800000
        self.resources = Resources(self.instance, str(uuid4()), self.resources.firewall)
        self.ops.applied_resources.return_value = self.resources
        self.assertRaises(Held, self.restart().sweep)
        self.ops.destroy_once.assert_not_called()

    def test_lost_delete_and_independent_billing(self):
        self.h.poll()
        row = self.host.w.db.execute("SELECT reservation, body FROM dev_compute_outbox").fetchone()
        self.assertEqual(tuple(row), (self.life.key, None))
        self.ops.early_removal_verified.return_value = True
        self.ops.destroy_once.side_effect = TimeoutError
        self.assertRaises(TimeoutError, self.life.remove)
        self.gone = True
        self.ops.absence_verified.return_value = False
        self.assertRaises(Held, self.restart().remove)
        self.assertRaises(Held, self.life.settle, {})
        self.ops.absence_verified.return_value = True
        self.assertTrue(self.restart().remove())
        self.ops.destroy_once.assert_called_once()
        self.ops.billing_stopped.return_value = False
        self.assertRaises(Held, self.life.settle, {})
        self.ops.billing_stopped.return_value = True
        receipt = dict(reservationId=self.life.key, sourceId="meter1", evidence="verified",
                       amountE8=15, micros=0)
        self.host.a.authenticate.return_value = receipt
        self.host.a.final_verified.return_value = True
        self.assertTrue(self.life.settle(receipt))
        self.assertFalse(self.restart().settle(receipt))
        self.assertEqual(self.host.w.db.execute("SELECT outstanding FROM holds").fetchone()[0], 15)

        self.host.a.now_ms.return_value += 1
        self.h.publish_wallet()
        self.assertEqual(self.host.snapshot["settledNotPostedE8"], 15)
        self.assertEqual(self.host.snapshot["heldE8"], 0)
        self.host.a.now_ms.return_value += 1
        self.host.provider.credit.update(balance=Decimal("49.99999985"))
        self.host.a.confirmed_ids.return_value = (self.life.key,)
        self.h.publish_wallet()
        self.assertEqual(self.host.snapshot["settledNotPostedE8"], 0)
        self.assertEqual(self.host.snapshot["postedE8"], 15)
        self.assertEqual(self.host.snapshot["prepaidE8"], 4999999985)
