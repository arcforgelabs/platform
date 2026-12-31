#!/usr/bin/env python3
"""Offline tests for platform-order-runner (account model 3.6). No credentials or provider.

Gate: an order builds at most one box, the runner writes and reads only its
own canonical file, a plan that changes anything but the new box is refused,
and the runner does not run while any gate is missing.
"""
import base64
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
REPO = Path(__file__).resolve().parents[4]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


r = load("order_runner", FILES / "platform-order-runner")
Refused = r.Refused

# A separate installed reader tree: candidate scripts cannot select code.
INSTALLED_SHA = "e" * 40
_installed = tempfile.TemporaryDirectory(prefix="order-installed-source-")
INSTALLED_ROOT = Path(_installed.name)
(INSTALLED_ROOT / "scripts/customers").mkdir(parents=True)
shutil.copyfile(REPO / r.FORMS, INSTALLED_ROOT / r.FORMS)


def installed_form(root):
    if Path(root, ".platform-approved-source").read_text().strip() != INSTALLED_SHA:
        raise ValueError("fixture source is not installed")
    return str(INSTALLED_ROOT / r.FORMS)


def setUpModule():
    global installed_reader_patch
    installed_reader_patch = mock.patch.object(r, "approved_form_path", side_effect=installed_form)
    installed_reader_patch.start()


def tearDownModule():
    installed_reader_patch.stop()
    _installed.cleanup()


def mark_installed(root):
    Path(root, ".platform-approved-source").write_text(INSTALLED_SHA + "\n")


def valid_customer():
    return ("form: 1\nid: c7k2mq\nlogin: arcforge\n"
            "support_email: support@arcforge.example\nboxes:\n"
            "  c7k2mq:\n    agent_name: Acme\n")

ORDER_A = "11111111-1111-4111-8111-111111111111"
ORDER_B = "22222222-2222-4222-8222-222222222222"
BUYER = "33333333-3333-4333-8333-333333333333"
CATALOGUE = {"personal": {"price_state": "locked"}, "team-server": {"build": "team-server", "price_state": "locked"}}
TEAM = "team-server"


def order(**kw):
    base = {
        "order_id": ORDER_A, "account_id": "c7k2mq", "buyer_uid": BUYER, "sku": "personal",
        "agent_name": "Acme", "paid": True, "livemode": True, "free": False,
    }
    base.update(kw)
    return base


def change(address, actions, type_=None, before=None, after=None):
    body = {"actions": actions}
    if before is not None:
        body["before"], body["after"] = before, after
    return {"address": address, "type": type_ or address.split(".")[-2], "change": body}


def team_plan(box, extra=(), module="team_server"):
    p = f'module.{module}["{box}"].'
    return {"resource_changes": [
        change(p + "vultr_bare_metal_server.gateway", ["create"], "vultr_bare_metal_server"),
        change(p + "random_bytes.tunnel_secret", ["create"], "random_bytes"),
        change(p + 'module.edge.cloudflare_r2_bucket.backups', ["create"], "cloudflare_r2_bucket"),
        *extra,
    ]}


def cloud_plan(box, extra=()):
    p = f'module.team_cloud["{box}"].'
    return {"resource_changes": [
        change(p + "vultr_instance.gateway", ["create"], "vultr_instance"),
        change(p + "vultr_firewall_group.gateway", ["create"], "vultr_firewall_group"),
        change(p + "vultr_block_storage.worktrees", ["create"], "vultr_block_storage"),
        change(p + "random_bytes.tunnel_secret", ["create"], "random_bytes"),
        change(p + 'module.edge.cloudflare_r2_bucket.backups', ["create"], "cloudflare_r2_bucket"),
        *extra,
    ]}


def box_plan(box, extra=()):
    p = f'module.gateway["{box}"].'
    return {"resource_changes": [
        change(p + "module.host.linode_instance.gateway", ["create"], "linode_instance"),
        change(p + "module.host.linode_firewall.gateway", ["create"], "linode_firewall"),
        change(p + "random_bytes.tunnel_secret", ["create"], "random_bytes"),
        change(p + 'module.edge.cloudflare_r2_bucket.backups', ["create"], "cloudflare_r2_bucket"),
        change('module.gateway["c0test"].module.host.linode_instance.gateway', ["no-op"], "linode_instance"),
        *extra,
    ]}


class OrderChecks(unittest.TestCase):
    def test_a_paid_live_order_passes(self):
        self.assertEqual(r.check_order(order(), CATALOGUE, set())["account_id"], "c7k2mq")

    def test_bad_orders_are_refused(self):
        cases = [
            order(paid=False),
            order(sku="power"),
            order(account_id="C7K2MQ"),
            order(account_id="b4x9tz"),
            order(order_id="not-a-uuid"),
            order(buyer_uid=""), order(buyer_uid=7),
            order(agent_name="Acme\nlogin: email_code"),
            order(agent_name='Acme"'),
            order(agent_name="$(reboot)"),
            order(agent_name=""),
            order(agent_name="x" * 41),
            {**order(), "extra": 1},
            order(livemode=1),
            order(livemode="true"),
        ]
        for bad in cases:
            with self.subTest(bad=bad), self.assertRaises(Refused):
                r.check_order(bad, CATALOGUE, set())

    def test_the_build_type_comes_only_from_the_catalogue(self):
        self.assertEqual(r.build_of("personal", CATALOGUE), "standard")
        self.assertEqual(r.build_of(TEAM, CATALOGUE), TEAM)
        for entry in ({"build": "metal"}, {"build": None}, {"build": ["team-server"]}, "team-server", None):
            with self.subTest(entry=entry), self.assertRaises(Refused):
                r.check_order(order(sku="odd"), {"odd": entry}, set())

    def test_a_draft_price_is_never_sold_live(self):
        draft = {"personal": {"price_state": "draft"}}
        with self.assertRaises(Refused):
            r.check_order(order(), draft, set())
        r.check_order(order(livemode=False), draft, {"c7k2mq"})

    def test_a_live_order_at_a_draft_price_builds_only_when_our_coupon_made_it_free(self):
        # Samuel, 13 Nov 2026: go-live drips in through staff grants.
        draft = {"personal": {"price_state": "draft"}}
        r.check_order(order(free=True), draft, set())
        with self.assertRaises(Refused):
            r.check_order(order(free=False), draft, set())
        with self.assertRaises(Refused):
            r.check_order(order(free="yes"), CATALOGUE, set())

    def test_stripe_decides_free_from_the_invoice_and_our_coupon(self):
        draft = {"personal": {"price_state": "draft"}}
        promos = {"ours": {"percent_off": 100, "products": ["personal"]},
                  "half": {"percent_off": 50, "products": ["personal"]},
                  "team": {"percent_off": 100, "products": ["team-server"]}}
        zero = {"status": "paid", "livemode": True, "total": 0, "amount_paid": 0}
        ours = {"id": "co_1", "percent_off": 100, "livemode": True,
                "metadata": {"promotion": "ours", "catalogue": "promotions"}}

        def verify(invoice=zero, discounts=({"coupon": {"id": "co_1"}},), coupon=ours, promotions=promos):
            seen = []

            def get(path):
                seen.append(path)
                if path.startswith("/v1/coupons/"):
                    return coupon
                return subscription(latest_invoice=invoice, discounts=list(discounts))
            return r.verify_order(row(), get, OWNER, draft, set(), promotions), seen

        got, seen = verify()
        self.assertIs(got["free"], True)
        self.assertEqual(seen[1], "/v1/coupons/co_1")
        # Both Stripe shapes of a discount's coupon, object or ID.
        for discount in ({"coupon": "co_1"}, {"source": {"coupon": "co_1"}}, {"source": {"coupon": {"id": "co_1"}}}):
            self.assertIs(verify(discounts=(discount,))[0]["free"], True)
        bad = [
            dict(invoice={"status": "paid", "livemode": True, "total": 4500, "amount_paid": 4500}),
            dict(invoice={"status": "paid", "livemode": True, "total": 0, "amount_paid": 1}),
            dict(invoice={"status": "paid", "livemode": True, "total": 0.0, "amount_paid": 0}),
            dict(invoice={"status": "paid", "livemode": True}),
            dict(discounts=()),
            dict(discounts=({"coupon": "co_1"}, {"coupon": "co_1"})),
            dict(discounts=({"coupon": "co_1/../../customers"},)),
            dict(discounts=("di_1",)),
            dict(coupon={**ours, "percent_off": 99}),
            dict(coupon={**ours, "livemode": False}),
            dict(coupon={**ours, "id": "co_2"}),
            dict(coupon={**ours, "metadata": {"promotion": "ours"}}),
            dict(coupon={**ours, "metadata": {"promotion": "gone", "catalogue": "promotions"}}),
            dict(coupon={**ours, "metadata": {"promotion": "half", "catalogue": "promotions"}}),
            dict(coupon={**ours, "metadata": {"promotion": "team", "catalogue": "promotions"}}),
            dict(coupon={**ours, "metadata": {"promotion": ["ours"], "catalogue": "promotions"}}),
            dict(promotions=None),
        ]
        for case in bad:
            with self.subTest(case=case), self.assertRaises(Refused):
                verify(**case)

    def test_a_paid_order_asks_stripe_for_no_coupon(self):
        seen = []
        got = r.verify_order(row(), lambda path: seen.append(path) or subscription(), OWNER, CATALOGUE, set(), {})
        self.assertIs(got["free"], False)
        self.assertEqual(len(seen), 1)

    def test_the_repository_catalogue_loads(self):
        catalogue, accounts, promotions = r.load_catalogue(str(REPO))
        self.assertIn("c0test", accounts)
        self.assertEqual(promotions["arcforge-team-server"]["products"], ["team-server"])
        for sku in catalogue:
            r.build_of(sku, catalogue)

    def test_a_bad_catalogue_is_refused(self):
        cases = [
            ({"personal": {"build": "standard"}}, []),
            ({"personal": {"price_state": "final"}}, []),
            ({"personal": {"price_state": []}}, []),
            ({"personal": {"price_state": "draft", "price": 1}}, []),
            ({"Bad Name": {"price_state": "draft"}}, []),
            ({}, []),
            ({"personal": {"price_state": "draft"}}, ["not-an-id"]),
        ]
        for catalogue, accounts in cases + [({"personal": {"price_state": "draft"}}, "bad-promotion")]:
            with self.subTest(catalogue=catalogue, accounts=accounts), tempfile.TemporaryDirectory() as root:
                os.makedirs(os.path.join(root, "catalogue"))
                Path(root, r.CATALOGUE).write_text(json.dumps(catalogue))
                promotions = {"deal": {"products": ["not-in-catalogue"]}} if accounts == "bad-promotion" else {}
                Path(root, r.TEST_ACCOUNTS).write_text(json.dumps([] if accounts == "bad-promotion" else accounts))
                Path(root, r.PROMOTIONS).write_text(json.dumps(promotions))
                with self.assertRaises(Refused):
                    r.load_catalogue(root)

    def test_a_test_mode_order_needs_the_test_list(self):
        with self.assertRaises(Refused):
            r.check_order(order(livemode=False), CATALOGUE, set())
        r.check_order(order(livemode=False), CATALOGUE, {"c7k2mq"})


class CustomerFile(unittest.TestCase):
    def test_first_order_makes_the_account_file_with_its_first_box(self):
        box, text, new = r.render_file(order(), None, {"c0test"}, lambda: "aaaaa")
        self.assertEqual((box, new), ("c7k2mq", True))
        self.assertEqual(r.parse(text, "c7k2mq"), {"c7k2mq": {"agent_name": "Acme", "order": ORDER_A}})
        self.assertIn("login: arcforge\n", text)
        self.assertNotIn("staff", text)

    def test_second_order_adds_a_b_box_with_a_free_id(self):
        _, first, _ = r.render_file(order(), None, set(), lambda: "aaaaa")
        picks = iter(["4x9tz", "4x9tz", "5y0v1"])
        box, text, new = r.render_file(order(order_id=ORDER_B, agent_name="Sales"), first, {"c7k2mq", "b4x9tz"}, lambda: next(picks))
        self.assertEqual((box, new), ("b5y0v1", True))
        self.assertEqual(sorted(r.parse(text, "c7k2mq")), ["b5y0v1", "c7k2mq"])

    def test_a_replayed_order_is_the_same_box_and_the_same_bytes(self):
        _, first, _ = r.render_file(order(), None, set(), lambda: "aaaaa")
        box, text, new = r.render_file(order(), first, {"c7k2mq"}, lambda: "bbbbb")
        self.assertEqual((box, text, new), ("c7k2mq", first, False))

    def test_a_standard_box_file_has_no_build_line(self):
        _, text, _ = r.render_file(order(), None, set(), lambda: "aaaaa")
        self.assertNotIn("build", text)
        self.assertEqual(text, r.render_file(order(), None, set(), lambda: "aaaaa", "standard")[1])

    def test_a_team_server_order_writes_its_build_type_once(self):
        box, first, new = r.render_file(order(sku=TEAM), None, set(), lambda: "aaaaa", TEAM)
        self.assertEqual((box, new), ("c7k2mq", True))
        self.assertEqual(r.parse(first, "c7k2mq"), {"c7k2mq": {"agent_name": "Acme", "order": ORDER_A, "build": TEAM}})
        # A replay is the same box and bytes, whatever the catalogue says now.
        self.assertEqual(r.render_file(order(sku=TEAM), first, {"c7k2mq"}, lambda: "bbbbb"), ("c7k2mq", first, False))
        # A later standard order leaves the team server's line as it is.
        box, text, _ = r.render_file(order(order_id=ORDER_B), first, {"c7k2mq"}, lambda: "4x9tz")
        self.assertEqual(r.parse(text, "c7k2mq")[box], {"agent_name": "Acme", "order": ORDER_B})
        self.assertEqual(r.parse(text, "c7k2mq")["c7k2mq"]["build"], TEAM)

    def test_the_plan_list_of_a_box_comes_from_its_file(self):
        _, first, _ = r.render_file(order(sku=TEAM), None, set(), lambda: "aaaaa", TEAM)
        # A replay after the catalogue changed: the file still decides.
        box, text, _ = r.render_file(order(sku=TEAM), first, {"c7k2mq"}, lambda: "bbbbb", "standard")
        self.assertEqual(r.box_build(text, "c7k2mq", box), TEAM)
        box, text, _ = r.render_file(order(order_id=ORDER_B), first, {"c7k2mq"}, lambda: "4x9tz")
        self.assertEqual(r.box_build(text, "c7k2mq", box), "standard")
        with self.assertRaises(Refused):
            r.box_build(text, "c7k2mq", "b5y0v1")

    def test_a_build_line_the_runner_would_not_write_is_refused(self):
        _, text, _ = r.render_file(order(sku=TEAM), None, set(), lambda: "aaaaa", TEAM)
        bad = [
            text.replace('"team-server"', '"standard"'),
            text.replace('"team-server"', '"metal"'),
            text.replace('    build: "team-server"\n', '    build: "team-server"\n    build: "team-server"\n'),
            text.replace('    build: "team-server"\n', '    instance_type: "g6-dedicated-56"\n'),
        ]
        for changed in bad:
            with self.subTest(changed=changed[-60:]), self.assertRaises(Refused):
                r.parse(changed, "c7k2mq")
        with self.assertRaises(Refused):
            r.render_file(order(), None, set(), lambda: "aaaaa", "metal")

    def test_a_new_account_whose_id_is_used_is_refused(self):
        with self.assertRaises(Refused):
            r.render_file(order(), None, {"c7k2mq"}, lambda: "aaaaa")

    def test_a_file_a_person_wrote_is_never_edited(self):
        # A person-owned file is synthetic, not an active provisioning input.
        own = ("form: 1\nid: c7k2mq\ndisplay_name: Acme\n"
               "login: arcforge\nsupport_email: support@example.com\nagent_name: Acme\n")
        _, runner, _ = r.render_file(order(), None, set(), lambda: "aaaaa")
        changed = [
            own,
            runner.replace("login: arcforge", "login: email_code"),
            runner.replace("boxes:\n", "staff:\n  emails: [a@b.c]\nboxes:\n"),
            runner + "# note\n",
            runner.replace('"Acme"', "Acme"),
            runner.replace(r.MARKER + "\n", ""),
        ]
        for text in changed:
            with self.subTest(text=text[:60]), self.assertRaises(Refused):
                r.render_file(order(order_id=ORDER_B), text, set(), lambda: "ccccc")

    def test_the_runner_writes_its_form_line_and_reads_the_old_form(self):
        _, text, _ = r.render_file(order(), None, set(), lambda: "aaaaa")
        self.assertTrue(text.startswith(f"{r.MARKER}\nform: {r.FORM}\nid: c7k2mq\n"))
        # A file the runner wrote before the form line (form 0) is read back
        # byte for byte, and a replay leaves it as it is.
        old = text.replace(f"form: {r.FORM}\n", "")
        self.assertEqual(r.parse(old, "c7k2mq"), r.parse(text, "c7k2mq"))
        self.assertEqual(r.render_file(order(), old, {"c7k2mq"}, lambda: "bbbbb"), ("c7k2mq", old, False))
        # A new box in such a file writes it at the runner's form.
        box, added, _ = r.render_file(order(order_id=ORDER_B), old, {"c7k2mq"}, lambda: "4x9tz")
        self.assertIn(f"\nform: {r.FORM}\n", added)
        self.assertEqual(sorted(r.parse(added, "c7k2mq")), ["b4x9tz", "c7k2mq"])
        for bad in (text.replace(f"form: {r.FORM}", "form: 01"), text.replace(f"form: {r.FORM}", "form:1"),
                    text.replace("id: c7k2mq\n", f"id: c7k2mq\nform: {r.FORM}\n")):
            with self.subTest(bad=bad[:140]), self.assertRaises(Refused):
                r.parse(bad, "c7k2mq")

    def test_used_ids_include_files_and_boxes(self):
        with tempfile.TemporaryDirectory() as d:
            _, text, _ = r.render_file(order(), None, set(), lambda: "aaaaa")
            _, text, _ = r.render_file(order(order_id=ORDER_B), text, set(), lambda: "4x9tz")
            Path(d, "c7k2mq.yaml").write_text(text)
            Path(d, "c0test.yaml").write_text("id: c0test\n")
            self.assertEqual(r.used_box_ids(d), {"c7k2mq", "b4x9tz", "c0test"})

    def test_the_merge_must_be_exactly_the_rendered_file(self):
        _, text, _ = r.render_file(order(), None, set(), lambda: "aaaaa")
        r.check_merge(["customers/c7k2mq.yaml"], "customers/c7k2mq.yaml", text.encode(), text)
        with self.assertRaises(Refused):
            r.check_merge(["customers/c7k2mq.yaml", ".github/workflows/ci.yml"], "customers/c7k2mq.yaml", text.encode(), text)
        with self.assertRaises(Refused):
            r.check_merge(["customers/c7k2mq.yaml"], "customers/c7k2mq.yaml", text.encode() + b"x", text)


class Plans(unittest.TestCase):
    def test_a_one_box_plan_passes(self):
        made = r.check_customers_plan(box_plan("b4x9tz"), "b4x9tz")
        self.assertEqual(len(made), 4)

    def test_any_other_change_is_refused(self):
        extras = [
            change("cloudflare_zero_trust_access_group.support", ["update"], "cloudflare_zero_trust_access_group"),
            change('module.gateway["c0test"].module.host.linode_instance.gateway', ["delete", "create"], "linode_instance"),
            change('module.gateway["b4x9tz"].module.host.linode_instance.gateway', ["update"], "linode_instance"),
            change('module.gateway["b4x9tz"].terraform_data.x', ["create"], "terraform_data"),
            change("cloudflare_zero_trust_access_service_token.build", ["delete"], "cloudflare_zero_trust_access_service_token"),
        ]
        for extra in extras:
            with self.subTest(extra=extra["address"]), self.assertRaises(Refused):
                r.check_customers_plan(box_plan("b4x9tz", [extra]), "b4x9tz")

    def test_a_plan_without_the_host_or_for_another_box_is_refused(self):
        with self.assertRaises(Refused):
            r.check_customers_plan({"resource_changes": []}, "b4x9tz")
        with self.assertRaises(Refused):
            r.check_customers_plan(box_plan("b5y0v1"), "b4x9tz")

    def test_each_build_type_has_its_own_exact_plan_list(self):
        self.assertEqual(len(r.check_customers_plan(team_plan("b4x9tz"), "b4x9tz", TEAM)), 3)
        # Plan Team: one Vultr instance, its firewall group and its worktree volume.
        self.assertEqual(len(r.check_customers_plan(cloud_plan("b4x9tz"), "b4x9tz", "team-cloud")), 5)
        refused = [
            (team_plan("b4x9tz"), "standard"),
            (box_plan("b4x9tz"), TEAM),
            (team_plan("b4x9tz", module="gateway"), TEAM),
            (team_plan("b4x9tz", [change('module.team_server["b4x9tz"].module.host.linode_instance.gateway', ["create"], "linode_instance")]), TEAM),
            (box_plan("b4x9tz", [change('module.gateway["b4x9tz"].vultr_bare_metal_server.gateway', ["create"], "vultr_bare_metal_server")]), "standard"),
            (team_plan("b4x9tz", [change('module.team_server["b4x9tz"].vultr_instance.x', ["create"], "vultr_instance")]), TEAM),
            (team_plan("b4x9tz"), "metal"),
            (cloud_plan("b4x9tz"), TEAM),
            (cloud_plan("b4x9tz"), "standard"),
            (team_plan("b4x9tz", module="team_cloud"), "team-cloud"),
            (cloud_plan("b4x9tz", [change('module.team_cloud["b4x9tz"].vultr_bare_metal_server.gateway', ["create"], "vultr_bare_metal_server")]), "team-cloud"),
            (cloud_plan("b4x9tz", [change('module.team_cloud["b4x9tz"].module.host.linode_instance.gateway', ["create"], "linode_instance")]), "team-cloud"),
        ]
        for plan, build in refused:
            with self.subTest(build=build), self.assertRaises(Refused):
                r.check_customers_plan(plan, "b4x9tz", build)

    def console(self, before, after, extra=()):
        return {"resource_changes": [
            change(r.CLAWS_KV, ["update"], "cloudflare_workers_kv", {"value": json.dumps(before)}, {"value": json.dumps(after)}),
            *extra,
        ]}

    def test_the_console_plan_only_adds_boxes_and_this_box_is_one(self):
        old = [{"name": "c0test", "hostname": "c0test.arcforge.space"}]
        new = {"name": "b4x9tz", "account": "c7k2mq", "hostname": "b4x9tz.arcforge.space"}
        other = {"name": "b5y0v1", "account": "cqrs00", "hostname": "b5y0v1.arcforge.space"}
        self.assertEqual(r.check_console_plan(self.console(old, old + [new]), "b4x9tz", "c7k2mq"), 0)
        # Another order's box, merged and not yet listed, comes with it.
        self.assertEqual(r.check_console_plan(self.console(old, old + [other, new]), "b4x9tz", "c7k2mq"), 1)
        bad = [
            self.console(old, [new]),                                           # a record leaves the list
            self.console(old, [{**old[0], "hostname": "x.arcforge.space"}, new]),  # a record changes
            self.console(old, old + [other]),                                   # not this box
            self.console(old, old + [{**new, "account": "czzzzz"}]),            # this box for another account
            self.console(old, old + [new, new]),                                # the same record twice
            self.console(old, old + [new, {**new, "account": "cqrs00"}]),       # the box name twice
            self.console(old, old + [new, {"name": "console", "account": "c7k2mq"}]),  # not a box
            self.console(old, old + [new, "b5y0v1"]),
            self.console(old, old),
            self.console(old, old + [new], [change("cloudflare_workers_script.console", ["update"])]),
            {"resource_changes": [change(r.CLAWS_KV, ["delete", "create"], None, {"value": "[]"}, {"value": json.dumps([new])})]},
            {"resource_changes": [change(r.CLAWS_KV, ["update"], None, {"value": "{}"}, {"value": json.dumps([new])})]},
        ]
        for plan in bad:
            with self.subTest(plan=plan), self.assertRaises(Refused):
                r.check_console_plan(plan, "b4x9tz", "c7k2mq")

    def test_an_empty_console_plan_counts_only_when_the_box_is_in_the_list(self):
        new = {"name": "b4x9tz", "account": "c7k2mq"}
        value = {"value": json.dumps([new])}
        same = {"resource_changes": [change(r.CLAWS_KV, ["no-op"], None, value, value)]}
        self.assertTrue(r.listed(same, "b4x9tz", "c7k2mq"))
        self.assertFalse(r.listed(same, "b5y0v1", "c7k2mq"))
        self.assertFalse(r.listed(same, "b4x9tz", "cqrs00"))
        self.assertFalse(r.listed({"resource_changes": []}, "b4x9tz", "c7k2mq"))
        self.assertFalse(r.listed(self.console([], [new]), "b4x9tz", "c7k2mq"), "a plan with a change is not empty")


    def test_the_grafana_plan_makes_only_the_box_push_token(self):
        token = r.token_address("b4x9tz")
        self.assertEqual(token, 'grafana_cloud_access_policy_token.alloy["prod-gw-b4x9tz-01"]')
        policy = change("grafana_cloud_access_policy.alloy_push", ["no-op"], "grafana_cloud_access_policy")
        self.assertTrue(r.check_grafana_plan({"resource_changes": [policy, change(token, ["create"])]}, "b4x9tz"))
        self.assertFalse(r.check_grafana_plan({"resource_changes": [policy, change(token, ["no-op"])]}, "b4x9tz"))
        bad = [
            [],                                                     # the code makes no token for the box
            [policy],
            [change(token, ["update"])],
            [change(token, ["delete", "create"])],
            [change(token, ["create"]), change("grafana_cloud_access_policy.alloy_push", ["update"])],
            [change(r.token_address("b5y0v1"), ["create"])],
            [change(token, ["create"]), change(r.token_address("b5y0v1"), ["create"])],
        ]
        for rows in bad:
            with self.subTest(rows=rows), self.assertRaises(Refused):
                r.check_grafana_plan({"resource_changes": rows}, "b4x9tz")
        with self.assertRaises(Refused):
            r.token_address("../x")


class Record(unittest.TestCase):
    def test_the_record_holds_ids_only(self):
        body = r.record_body(order(agent_name="Secret Project"), "b4x9tz")
        self.assertIn(r.record_marker(ORDER_A), body)
        self.assertIn("b4x9tz", body)
        self.assertNotIn("Secret Project", body)
        self.assertNotIn(BUYER, body)


class Gates(unittest.TestCase):
    def test_nothing_runs_while_a_gate_is_missing(self):
        with tempfile.TemporaryDirectory() as root:
            reasons = r.preflight(root)
            self.assertTrue(any("not enabled" in x for x in reasons))
            for path in (r.ENABLED, r.RUNNER_API_TOKEN, r.STRIPE_KEY, r.TOFU):
                full = Path(root, path.lstrip("/"))
                full.parent.mkdir(parents=True, exist_ok=True)
                full.write_text("PLATFORM_TOFU_JOB=order-runner\n")
            # Every gate holds: stage 7 waits for an attended mint, not a gate.
            self.assertEqual(r.preflight(root), [])
            halt = Path(root, r.HALT.lstrip("/"))
            halt.parent.mkdir(parents=True, exist_ok=True)
            halt.write_text("")
            self.assertTrue(any("halted" in x for x in r.preflight(root)))

    def test_the_first_stop_keeps_its_tag(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "HALT")
            r.halt(d, path, ORDER_A)
            r.halt(d, path, "console")
            self.assertEqual(Path(path).read_text(), ORDER_A + "\n")
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_only_a_reviewed_resume_removes_the_latch(self):
        tasks = (FILES.parent / "tasks" / "order-runner.yml").read_text()
        self.assertIn("== platform_order_runner_resume", tasks)
        self.assertIn('platform_order_runner_resume: ""', (FILES.parent / "defaults" / "main.yml").read_text())

    def test_no_argument_but_the_four_modes(self):
        self.assertEqual(r.main(["platform-order-runner"]), 2)
        self.assertEqual(r.main(["platform-order-runner", "run", "--order", ORDER_A]), 2)
        self.assertEqual(r.main(["platform-order-runner", "build"]), 2)

    def test_installed_but_off_until_activation(self):
        defaults = (FILES.parent / "defaults" / "main.yml").read_text()
        self.assertIn("platform_order_runner_enabled: false", defaults)
        service = (FILES / "platform-order-runner@.service").read_text()
        self.assertIn(f"ConditionPathExists={r.ENABLED}", service)
        self.assertIn("platform-order-runner run\n", service)
        tasks = (FILES.parent / "tasks" / "order-runner.yml").read_text()
        # Each worker timer runs only when the runner is enabled and the
        # worker is inside the pool size.
        self.assertIn("enabled: \"{{ platform_order_runner_enabled and item <= platform_order_runner_workers }}\"", tasks)
        self.assertIn("platform_order_runner_workers: 3", defaults)
        # The single unit from before the pool is stopped and removed, never left beside the workers.
        self.assertIn("systemctl disable --now platform-order-runner.timer", tasks)
        self.assertFalse((FILES / "platform-order-runner.service").exists() or (FILES / "platform-order-runner.timer").exists())

    def test_the_role_writes_the_marker_and_shows_the_gates(self):
        # Operators have no root shell and the runner is in no sudo rule: the
        # marker and the preflight read are role tasks behind the one switch.
        tasks = (FILES.parent / "tasks" / "order-runner.yml").read_text()
        names = re.findall(r"^- name: (.+)$", tasks, re.M)

        def task(name):
            return tasks.split(f"- name: {name}\n")[1].split("\n- name:")[0]

        write, remove = task("Write the order runner enabled marker"), task("Remove the order runner enabled marker")
        self.assertIn("dest: " + r.ENABLED + "\n", write)
        self.assertTrue(write.rstrip().endswith("when: platform_order_runner_enabled"))
        self.assertIn("path: " + r.ENABLED + "\n", remove)
        self.assertIn("state: absent", remove)
        self.assertTrue(remove.rstrip().endswith("when: not platform_order_runner_enabled"))
        # The standing backup minter's marker follows its own reviewed switch (#812 Route A).
        write, remove = task("Write the backup minter enabled marker"), task("Remove the backup minter enabled marker")
        self.assertIn("dest: " + r.BACKUP_MINTER_ENABLED + "\n", write)
        self.assertTrue(write.rstrip().endswith("when: platform_backup_minter_enabled"))
        self.assertIn("path: " + r.BACKUP_MINTER_ENABLED + "\n", remove)
        self.assertTrue(remove.rstrip().endswith("when: not platform_backup_minter_enabled"))
        defaults = (FILES.parent / "defaults" / "main.yml").read_text()
        self.assertIn("\nplatform_backup_minter_enabled: false\n", defaults)
        # The marker is there before a timer starts.
        self.assertLess(names.index("Write the order runner enabled marker"), names.index("Start (or stop) each order runner worker timer"))
        read = task("Read the order runner gates")
        self.assertIn('cmd: "{{ platform_libexec_dir }}/platform-order-runner preflight"', read)
        self.assertIn("changed_when: false", read)
        # A read: a check run does it too, so the next task has its lines.
        self.assertIn("check_mode: false", read)
        # A missing gate (exit code 3) is shown and does not fail the role run.
        self.assertIn("failed_when: platform_order_runner_gates.rc not in [0, 3]", read)
        self.assertIn("platform_order_runner_gates.stdout_lines", task("Show the order runner gates"))
        # The runner itself stays out of the scripts that sudo admits.
        self.assertNotIn("dest: platform-order-runner\n", (FILES.parent / "defaults" / "main.yml").read_text())

    def test_a_resume_names_one_order_or_the_latch_tag(self):
        tasks = (FILES.parent / "tasks" / "order-runner.yml").read_text()
        one = tasks.split("- name: Remove the stop of the order the reviewed resume names\n")[1].split("\n- name:")[0]
        self.assertIn('path: "/var/lib/platform-order-runner/halted/{{ platform_order_runner_resume }}"', one)
        self.assertIn("state: absent", one)
        pattern = one.split("platform_order_runner_resume is match('")[1].split("')")[0]
        # Only an order ID reaches that path: the same form as the runner's own.
        self.assertEqual(pattern, "^" + r.UUID.pattern + "$")
        self.assertTrue(re.search(pattern, ORDER_A))
        for bad in ("", "console", "../HALT", ORDER_A + "/..", "x/" + ORDER_A, "ABCDEF12-1111-4111-8111-111111111111", "*"):
            self.assertFalse(re.search(pattern, bad), bad)
        latch = tasks.split("- name: Remove the halt latch the reviewed resume names\n")[1].split("\n- name:")[0]
        self.assertIn("path: " + r.HALT, latch)
        self.assertIn("| b64decode | trim) == platform_order_runner_resume", latch)
        # The console holds the stops: the runner lifts the one the resume names there, before the files.
        lift = tasks.split("- name: Lift in the console the stop that the reviewed resume names\n")[1].split("\n- name:")[0]
        self.assertIn('argv: ["{{ platform_libexec_dir }}/platform-order-runner", resume, "{{ platform_order_runner_resume }}"]', lift)
        self.assertIn("^" + r.UUID.pattern + "$", lift)
        self.assertIn(str(list(r.HALT_TAGS)), lift)
        self.assertLess(tasks.index("Lift in the console"), tasks.index("Remove the stop of the order the reviewed resume names"))


class PlatformTofuAdmitsOnlyTheRunnersCommands(unittest.TestCase):
    """platform-tofu's order-runner gate: four tofu commands, two stacks."""

    @classmethod
    def setUpClass(cls):
        text = (FILES / "platform-tofu").read_text()
        cls.fn = text.split("# >>> order-runner-args\n")[1].split("# <<< order-runner-args")[0]

        cls.arg = text.split("# >>> box-state-arg\n")[1].split("# <<< box-state-arg")[0]

    def allowed(self, *args):
        # As platform-tofu calls it: the box-state argument is split first.
        script = 'die() { exit 9; }\n' + self.arg + self.fn + 'order_runner_args "$@"'
        return subprocess.run(["bash", "-c", script, "x", *args],
                              env={"PATH": os.environ["PATH"], "TF_WORKSPACE": "box-zzzzz"}).returncode == 0

    def split(self, spec):
        script = 'die() { exit 9; }\n' + self.arg + 'printf "%s %s %s" "$1" "$workspace" "${TF_WORKSPACE:-}"'
        done = subprocess.run(["bash", "-c", script, "x", spec], capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "TF_WORKSPACE": "box-zzzzz"})
        return done.returncode, done.stdout

    def test_the_four_commands_on_the_two_stacks(self):
        plan = "/var/lib/platform-order-runner/order-1.tfplan"
        for stack in ("tofu/customers@box-b4x9tz", "tofu/console"):
            for args in (["init", "-input=false", "-lockfile=readonly"],
                         ["init", "-input=false", "-lockfile=readonly", "-no-color"],
                         ["plan", "-input=false", "-out=" + plan],
                         ["show", "-json", plan],
                         ["apply", "-input=false", plan],
                         ["apply", "-input=false", "-no-color", plan]):
                with self.subTest(stack=stack, args=args):
                    self.assertTrue(self.allowed(stack, *args))

    def test_grafana_only_with_a_plan_that_targets_one_box_push_token(self):
        plan = "/var/lib/platform-order-runner/order-1-grafana.tfplan"
        token = '-target=grafana_cloud_access_policy_token.alloy["prod-gw-b4x9tz-01"]'
        for args in (["init", "-input=false", "-lockfile=readonly", "-no-color"],
                     ["plan", "-input=false", "-no-color", token, "-out=" + plan],
                     ["show", "-json", plan], ["apply", "-input=false", "-no-color", plan]):
            with self.subTest(args=args):
                self.assertTrue(self.allowed("tofu/grafana", *args))
        for args in (["plan", "-input=false", "-no-color", "-out=" + plan],
                     ["plan", "-input=false", "-no-color", "-target=grafana_cloud_access_policy.alloy_push", "-out=" + plan],
                     ["plan", "-input=false", "-no-color", token.replace("b4x9tz", "wazuh1"), "-out=" + plan],
                     ["plan", "-input=false", "-no-color", token.replace("-01", "-02"), "-out=" + plan],
                     ["plan", "-input=false", "-no-color", token, token, "-out=" + plan],
                     ["plan", "-input=false", "-no-color", token, "-destroy", "-out=" + plan],
                     ["plan", "-input=false", "-no-color", token + ",x", "-out=" + plan],
                     ["output", "-json"], ["apply", "-input=false", "-auto-approve"]):
            with self.subTest(args=args):
                self.assertFalse(self.allowed("tofu/grafana", *args))
        self.assertFalse(self.allowed("tofu/console", "plan", "-input=false", "-no-color", token, "-out=" + plan))
        self.assertFalse(self.allowed("tofu/customers@box-b4x9tz", "plan", "-input=false", "-no-color", token, "-out=" + plan))
        self.assertEqual(self.split("tofu/grafana@box-b4x9tz")[0], 9)

    def test_the_shared_customers_state_is_closed_to_the_runner(self):
        plan = "/var/lib/platform-order-runner/order-1.tfplan"
        for args in (["init", "-input=false", "-lockfile=readonly"], ["plan", "-input=false", "-out=" + plan],
                     ["show", "-json", plan], ["apply", "-input=false", plan]):
            with self.subTest(args=args):
                self.assertFalse(self.allowed("tofu/customers", *args))

    def test_a_box_state_is_named_only_by_the_checked_argument(self):
        # The caller's TF_WORKSPACE never counts.
        self.assertEqual(self.split("tofu/customers@box-b4x9tz"), (0, "tofu/customers box-b4x9tz "))
        self.assertEqual(self.split("tofu/customers@box-c7k2mq"), (0, "tofu/customers box-c7k2mq "))
        self.assertEqual(self.split("tofu/customers"), (0, "tofu/customers  "))
        self.assertEqual(self.split("tofu/console"), (0, "tofu/console  "))
        for spec in ("tofu/console@box-b4x9tz", "tofu/customers@default", "tofu/customers@", "tofu/customers@box-",
                     "tofu/customers@box-B4X9TZ", "tofu/customers@box-b4x9t", "tofu/customers@box-b4x9tzz",
                     "tofu/customers@box-b4x9tz@box-c7k2mq", "tofu/customers@box-../../x", "tofu/customers@box-b4x9tz\n",
                     "tofu/customers@box-a4x9tz", "tofu/customers@box-b4x9il", "tofu/customers/@box-b4x9tz",
                     "tofu/customers @box-b4x9tz", "@box-b4x9tz"):
            with self.subTest(spec=spec):
                self.assertEqual(self.split(spec)[0], 9)

    def test_everything_else_is_refused(self):
        plan = "/var/lib/platform-order-runner/order-1.tfplan"
        cases = [
            ["tofu/estate", "show", "-json", plan],
            ["tofu/estate@box-b4x9tz", "show", "-json", plan],
            ["tofu/console@box-b4x9tz", "show", "-json", plan],
            ["tofu/customers@box-b4x9tz", "apply", "-input=false", "-auto-approve"],
            ["tofu/customers@box-b4x9tz", "destroy", "-auto-approve"],
            ["tofu/customers@box-b4x9tz", "workspace", "delete", "box-b4x9tz"],
            ["tofu/customers@box-b4x9tz", "plan", "-input=false", "-out=" + plan, "-destroy"],
            ["tofu/customers/../estate", "show", "-json", plan],
            ["tofu/customers", "apply", "-input=false", "-auto-approve"],
            ["tofu/customers", "apply", "-input=false"],
            ["tofu/customers", "apply", "-input=false", "/tmp/x.tfplan"],
            ["tofu/customers", "apply", "-input=false", "/var/lib/platform-order-runner/../x.tfplan"],
            ["tofu/customers", "destroy", "-auto-approve"],
            ["tofu/customers", "state", "rm", "x"],
            ["tofu/customers", "import", "a", "b"],
            ["tofu/customers", "plan", "-input=false", "-out=" + plan, "-destroy"],
            ["tofu/customers", "plan", "-input=false", "-out=" + plan + " -destroy"],
            ["tofu/customers", "show", "-json", plan + "\nstate"],
            ["tofu/customers", "output", "-json"],
            ["tofu/customers", "init", "-input=false -lockfile=readonly"],
            ["tofu/customers"],
        ]
        for args in cases:
            with self.subTest(args=args):
                self.assertFalse(self.allowed(*args))



# ---- Stages 1 to 3 -----------------------------------------------------------

import base64

MAIN = "a" * 40
HEAD = "b" * 40
MERGE = "c" * 40
NEWEST = "d" * 40  # main when stage 5 runs: the merge commit or a later one
SUB = "sub_TESTabcdef12"


def row(**kw):
    base = {"order_id": ORDER_A, "account_id": "c7k2mq", "buyer_uid": BUYER, "sku": "personal",
            "agent_name": "Acme", "paid_at": 1, "subscription_id": SUB, "runner": None}
    base.update(kw)
    return base


def subscription(**kw):
    base = {"status": "active", "livemode": True, "metadata": {"order_id": ORDER_A},
            "latest_invoice": {"status": "paid", "livemode": True, "total": 4500, "amount_paid": 4500},
            "items": {"data": [{"quantity": 1, "price": {"lookup_key": "personal"}}]}}
    base.update(kw)
    return base


class FakeGitHub:
    """A tiny GitHub: issues, one branch, one pull request, check runs, merge."""

    def __init__(self, ci="success", extra_file=None, issues=(), app="github-actions"):
        self.ci, self.extra_file, self.app = ci, extra_file, app
        self.issues = list(issues)
        self.files = {}  # (ref, path) -> text
        self.pr = None
        self.merged = False
        self.calls = []
        self.comments = []  # comment bodies, in order

    def __call__(self, method, path, body=None):
        self.calls.append((method, path))
        if method == "GET" and "/issues?labels=order-runner" in path:
            return self.issues
        if method == "POST" and path.endswith("/issues"):
            self.issues.append({"number": 900 + len(self.issues), "body": body["body"], "labels": body["labels"]})
            return {"number": self.issues[-1]["number"]}
        if method == "POST" and path.endswith("/comments"):
            self.comments.append(body["body"])
            return {}
        if method == "PATCH" and "/issues/" in path:
            assert body == {"state": "closed", "state_reason": "completed"}
            return {}
        if method == "GET" and "/pulls?state=all" in path:
            return [self.pr] if self.pr else []
        if method == "POST" and path.endswith("/git/refs"):
            return {}
        if method == "GET" and "/contents/" in path:
            ref = path.split("?ref=")[1]
            if ref == HEAD:
                ref = self.pr["branch"]
            name = path.split("/contents/")[1].split("?")[0]
            if (ref, name) not in self.files:
                raise r.HTTPError(404)
            return {"sha": "blob", "encoding": "base64",
                    "content": base64.b64encode(self.files[(ref, name)].encode()).decode()}
        if method == "PUT" and "/contents/" in path:
            self.files[(body["branch"], path.split("/contents/")[1])] = base64.b64decode(body["content"]).decode()
            return {}
        if method == "POST" and path.endswith("/pulls"):
            self.pr = {"number": 77, "state": "open", "merged_at": None, "head": {"sha": HEAD}, "branch": body["head"]}
            return self.pr
        if method == "GET" and path.startswith(f"/repos/{r.DATA}/pulls/77/files"):
            names = sorted({name for (ref, name) in self.files if ref == self.pr["branch"]})
            return [{"filename": n} for n in names + ([self.extra_file] if self.extra_file else [])]
        if "/check-runs" in path:
            assert "check_name=platform/ci-gate" in path
            app = {"slug": self.app}
            if self.ci == "none":
                return {"check_runs": []}
            if self.ci == "running":
                return {"check_runs": [{"status": "in_progress", "app": app}]}
            return {"check_runs": [{"status": "completed", "conclusion": self.ci, "app": app}]}
        if method == "PUT" and path.endswith("/merge"):
            assert body == {"merge_method": "squash", "sha": HEAD}
            for (ref, name), text in list(self.files.items()):
                if ref == self.pr["branch"]:
                    self.files[(MERGE, name)] = text
            self.pr.update(merged_at="now", merge_commit_sha=MERGE, state="closed")
            self.merged = True
            return {"sha": MERGE, "merged": True}
        if method == "GET" and path.endswith(f"/commits/{MERGE}"):
            names = sorted({name for (ref, name) in self.files if ref == MERGE})
            return {"files": [{"filename": n} for n in names]}
        raise AssertionError(f"unexpected GitHub call {method} {path}")


KEY = b"k" * 32


def stopped(api):
    """The orders whose last report to the console is halted."""
    return sorted(oid for oid, rep in api.runner.items() if rep[0] == "halted")


class FakeAPI:
    def gateway_check(self, order_id, box):
        if self.runner.get(order_id) != ("building", 8, box):
            return None
        return time.time()

    """The console runner API: order rows, reports, the signed progress of
    each order and the halt latch, as runner.ts keeps them in D1."""

    def __init__(self, rows=()):
        self.rows, self.reports, self.saved, self.runner = list(rows), [], {}, {}
        self.latch, self.halted = None, 0

    def orders(self):
        last = self.runner
        self.halted = sum(1 for rep in last.values() if rep[0] == "halted")
        out = []
        for row in self.rows:
            row = dict(row, progress=self.saved.get(row.get("order_id")) if isinstance(row, dict) else None) \
                if isinstance(row, dict) else row
            if isinstance(row, dict) and not row.get("runner") and row.get("order_id") in last:
                state, stage, box = last[row["order_id"]]
                row["runner"] = {"state": state, "stage": stage, "box_id": box}
            out.append(row)
        return out

    def order(self, order_id):
        last = self.runner.get(order_id)
        return {"order_id": order_id, "progress": self.saved.get(order_id),
                "runner": {"state": last[0], "stage": last[1], "box_id": last[2]} if last else None}

    def save_progress(self, order_id, text):
        self.saved[order_id] = text

    def state(self, order_id):
        """The order's progress as the console holds it, checked."""
        return r.Progress(self, KEY).load(order_id)

    def halt(self, tag):
        self.latch = self.latch or tag

    def clear_halt(self, tag):
        if self.latch == tag:
            self.latch = None

    def report(self, order_id, state, stage, box=None):
        self.reports.append((order_id, state, stage, box))
        self.runner[order_id] = (state, stage, box if box is not None else (self.runner.get(order_id) or (0, 0, None))[2])


def checkout(root, catalogue=None, files=None):
    Path(root, "catalogue").mkdir()
    Path(root, "catalogue/boxes.json").write_text(json.dumps(catalogue or CATALOGUE))
    Path(root, "catalogue/test-accounts.json").write_text(json.dumps(["c0test"]))
    Path(root, "catalogue/promotions.json").write_text(json.dumps({}))
    Path(root, "customers").mkdir()
    for name, text in (files or {}).items():
        Path(root, "customers", name).write_text(text)
    mark_installed(root)
    # Candidate source is separate from the installed reader.
    Path(root, "scripts/customers").mkdir(parents=True)
    Path(root, r.FORMS).write_text((REPO / r.FORMS).read_text())


def OWNER(account, uid):
    return (account, uid) == ("c7k2mq", BUYER)


class CodeDataContract(unittest.TestCase):
    """docs/code-data-contract.md: forms, repos as settings, the commit pair."""

    def test_candidate_python_is_never_executed_as_the_form_reader(self):
        with tempfile.TemporaryDirectory() as root:
            checkout(root)
            sentinel = Path(root, "candidate-executed")
            Path(root, r.FORMS).write_text(
                f"from pathlib import Path\nPath({str(sentinel)!r}).touch()\nraise RuntimeError('candidate reader')\n")
            r.check_pair(root, valid_customer())
            self.assertFalse(sentinel.exists())
            Path(root, ".platform-approved-source").write_text("9" * 40)
            with self.assertRaisesRegex(ValueError, "not installed"):
                r.check_pair(root, valid_customer())
            self.assertFalse(sentinel.exists())

    def test_the_code_must_accept_the_runners_form_and_the_files_form(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(Refused, "no form list"):
                r.check_pair(root, None)
            checkout(root)
            r.check_pair(root, None)
            _, text, _ = r.render_file(order(), None, set(), lambda: "aaaaa")
            r.check_pair(root, text)
            r.check_pair(root, text.replace(f"form: {r.FORM}\n", ""))
            with self.assertRaisesRegex(Refused, "unsupported code and data pair"):
                r.check_pair(root, text.replace(f"form: {r.FORM}", f"form: {r.FORM + 1}"))
            # Code that has moved two forms on no longer reads this runner's form.
            forms = INSTALLED_ROOT / r.FORMS
            original = forms.read_text()
            self.addCleanup(forms.write_text, original)
            forms.write_text(forms.read_text().replace(f"CURRENT = {r.FORM}\n", f"CURRENT = {r.FORM + 2}\n"))
            with self.assertRaisesRegex(Refused, f"does not accept form {r.FORM}"):
                r.check_pair(root, None)

    def test_each_repo_gets_only_the_permissions_of_its_roles(self):
        one = {"code": r.REPO, "tracker": r.REPO, "data": r.REPO}
        self.assertEqual(r.repo_permissions(one, r.REPO),
                         {"contents": "write", "pull_requests": "write", "issues": "write", "checks": "read"})
        split = {"code": r.REPO, "tracker": "arcforgelabs/tracker", "data": r.REPO}
        self.assertEqual(r.repo_permissions(split, "arcforgelabs/tracker"), {"issues": "write"})
        self.assertNotIn("issues", r.repo_permissions(split, r.REPO))
        with self.assertRaises(Refused):
            r.repo_permissions(split, "arcforgelabs/other")

    def test_split_writes_require_private_data_and_private_journal(self):
        repos = dict(code=r.REPO, tracker="example/journal", data="example/data")
        for name in ("tracker", "data"):
            repo = repos[name]
            info = dict(full_name=repo, private=True, fork=False, has_issues=True)
            r.private_write_target(lambda *_: info, repos, repo)
            for change in (dict(private=False), dict(fork=True), dict(full_name=r.REPO)):
                with self.assertRaises(Refused):
                    r.private_write_target(lambda *_: dict(info, **change), repos, repo)
        with self.assertRaises(Refused):
            r.private_write_target(lambda *_: dict(info, full_name=repos["tracker"], has_issues=False),
                                   repos, repos["tracker"])
        with self.assertRaises(Refused):
            r.private_write_target(None, repos, r.REPO)

    def test_the_deploy_record_goes_to_the_tracker_repo(self):
        calls = []

        def gh(method, path, body=None):
            calls.append((method, path))
            return [] if method == "GET" else {"number": 7}

        try:
            r.configure({"code": r.REPO, "tracker": "arcforgelabs/tracker", "data": r.REPO})
            self.assertEqual(r.open_record(gh, order(), "c7k2mq"), 7)
            r.comment(gh, 7, "x")
        finally:
            r.configure({"code": r.REPO, "tracker": r.REPO, "data": r.REPO})
        self.assertTrue(all(path.startswith("/repos/arcforgelabs/tracker/issues") for _, path in calls))
        with self.assertRaises(Refused):
            r.configure({"code": "arcforgelabs/other", "tracker": r.REPO, "data": r.REPO})

    def test_the_commit_pair_names_both_repos_and_the_form(self):
        line = r.pair_line("a" * 40)
        self.assertIn(f"code `{r.REPO}@{'a' * 40}`", line)
        self.assertIn(f"data `{r.DATA}@{'a' * 40}`", line)
        self.assertIn(f"form {r.FORM}", line)


class VerifyOrder(unittest.TestCase):
    def test_the_console_cannot_change_the_product_account_or_buyer(self):
        team = row(sku="team-server")
        with self.assertRaises(Refused):  # a standard price, a team-server row
            r.verify_order(team, lambda path: subscription(), OWNER, CATALOGUE, set())
        for bad in (row(account_id="cother"), row(buyer_uid="44444444-4444-4444-8444-444444444444")):
            with self.assertRaises(Refused):
                r.verify_order(bad, lambda path: subscription(), OWNER, CATALOGUE, set())
        for items in ({"data": []}, {"data": [{"quantity": 2, "price": {"lookup_key": "personal"}}]},
                      {"data": [{"quantity": 1, "price": {"lookup_key": "personal"}}] * 2}):
            with self.assertRaises(Refused):
                r.verify_order(row(), lambda path, i=items: subscription(items=i), OWNER, CATALOGUE, set())

    def test_an_old_price_keeps_its_product_after_the_lookup_key_moves(self):
        moved = {"data": [{"quantity": 1, "price": {"lookup_key": None, "metadata": {"sku": "personal"}}}]}
        got = r.verify_order(row(), lambda path: subscription(items=moved), OWNER, CATALOGUE, set())
        self.assertEqual(got, order())
        other = {"data": [{"quantity": 1, "price": {"lookup_key": "personal", "metadata": {"sku": "team-server"}}}]}
        with self.assertRaises(Refused):
            r.verify_order(row(), lambda path: subscription(items=other), OWNER, CATALOGUE, set())

    def test_a_paid_live_subscription_for_this_order(self):
        got = r.verify_order(row(), lambda path: subscription(), OWNER, CATALOGUE, set())
        self.assertEqual(got, order())

    def test_stripe_decides_paid_and_mode_never_the_console(self):
        for sub in (subscription(status="past_due"),
                    subscription(metadata={"order_id": ORDER_B}),
                    subscription(latest_invoice={"status": "open", "livemode": True}),
                    subscription(latest_invoice={"status": "paid", "livemode": False})):
            with self.assertRaises(Refused):
                r.verify_order(row(), lambda path, s=sub: s, OWNER, CATALOGUE, set())

    def test_no_subscription_yet(self):
        for sub_id in (None, "", "cus_123", "sub_x/../../v1/customers"):
            with self.assertRaises(Refused):
                r.verify_order(row(subscription_id=sub_id), lambda path: subscription(), OWNER, CATALOGUE, set())

    def test_an_adoption_with_no_buyer_builds_only_for_a_staff_made_account(self):
        # Samuel, 24 Nov 2026: a staff adoption of a new account builds before
        # the invite is accepted. Keycloak is asked with no buyer: was the
        # account made by staff for a named Owner email?
        asked = []
        def named(account, uid):
            asked.append((account, uid))
            return uid is None
        got = r.verify_order(row(buyer_uid=None), lambda path: subscription(), named, CATALOGUE, set())
        self.assertIsNone(got["buyer_uid"])
        self.assertEqual(asked, [(got["account_id"], None)])
        with self.assertRaisesRegex(Refused, "named Owner email"):
            r.verify_order(row(buyer_uid=None), lambda path: subscription(), lambda a, u: False, CATALOGUE, set())
        # Stripe still decides: an unpaid or unlinked adoption builds nothing.
        with self.assertRaises(Refused):
            r.verify_order(row(buyer_uid=None), lambda path: subscription(status="past_due"), named, CATALOGUE, set())

    def test_the_stripe_path_names_only_the_subscription(self):
        seen = []
        r.verify_order(row(), lambda path: seen.append(path) or subscription(), OWNER, CATALOGUE, set())
        self.assertEqual(seen, [f"/v1/subscriptions/{SUB}?expand[]=latest_invoice&expand[]=discounts"])


class RunnerAPIClient(unittest.TestCase):
    def test_trial_references_do_not_authorize_changed_pins_or_other_provider_routes(self):
        api = r.RunnerAPI(dict(client_id="runner", client_secret="synthetic"), call=mock.Mock())
        pin = dict(account_id="cmanat", order_id=ORDER_A, buyer_uid=BUYER, candidate=LATER_CUT, usage_product=ORDER_B,
                   price="price_test", hourly_e8=5000000, hold_e8=10000000, expires=1200)
        row = dict(id=ORDER_A, account_id="cmanat", created_by=BUYER, candidate=LATER_CUT, usage_product=ORDER_B,
                   price_id="price_test", hourly_e8=5000000, hold_e8=10000000, expires_ms=1200000)
        api.call.return_value = row
        call = mock.Mock()
        readers = r.TrialReaders(api, pin, call)
        self.assertRaises(Refused, readers.topup, ORDER_B)
        api.call.assert_not_called()
        self.assertEqual(readers.topup(ORDER_A), row)
        api.call.assert_called_once_with("GET", r.CONSOLE + "/api/runner/orders/" + ORDER_A + "/funding", api.headers)
        for name in row:
            with mock.patch.dict(row, {name: None}):
                self.assertRaises(Refused, readers.topup, ORDER_A)
        with mock.patch.object(readers, "_key", return_value="synthetic"):
            self.assertRaises(Refused, readers.stripe, "/v1/subscriptions")
            self.assertRaises(Refused, readers.stripe, "/v1/checkout/sessions/cs_live_one")
            self.assertRaises(Refused, readers.metronome, "/v2/contracts/edit", {})
            call.assert_not_called()
            query = dict(customer_id=ORDER_A, contract_id=ORDER_B, include_balance=True)
            self.assertRaises(Refused, readers.metronome, "/v2/contracts/get", query, reader_fingerprint="wrong")
            call.return_value = dict(data=dict(id="other"))
            self.assertRaises(Refused, readers.metronome, "/v2/contracts/get", query)
            self.assertEqual(call.call_count, 1)
            call.side_effect = [dict(data=dict(id=readers.CARD)), {"data": "verified"}]
            self.assertRaises(Refused, readers.metronome, "/v2/contracts/get", query)

    def test_token_headers_and_report_body(self):
        calls = []
        api = r.RunnerAPI({"client_id": "id.access", "client_secret": "s"},
                          call=lambda *a: calls.append(a) or {"orders": []}, base="https://c.example")
        self.assertEqual(api.orders(), [])
        api.report(ORDER_A, "built", 9, "c7k2mq")
        self.assertEqual(calls[1][1], f"https://c.example/api/runner/orders/{ORDER_A}")
        self.assertEqual(calls[1][3], {"state": "built", "stage": 9, "box_id": "c7k2mq"})
        self.assertEqual(calls[1][2]["CF-Access-Client-Id"], "id.access")

    def test_refuses_a_bad_token_file_and_a_bad_report(self):
        with self.assertRaises(Refused):
            r.RunnerAPI({"client_id": "x"})
        api = r.RunnerAPI({"client_id": "a", "client_secret": "b"}, call=lambda *a: {})
        for args in (("not-a-uuid", "building", 1), (ORDER_A, "done", 1), (ORDER_A, "building", 10)):
            with self.assertRaises(Refused):
                api.report(*args)


class DeployRecord(unittest.TestCase):
    def test_opens_once_and_finds_it_again(self):
        gh = FakeGitHub()
        first = r.open_record(gh, order(), "c7k2mq")
        self.assertEqual(r.open_record(gh, order(), "c7k2mq"), first)
        self.assertEqual(len(gh.issues), 1)
        self.assertEqual(gh.issues[0]["labels"], ["deploy", "order-runner"])

    def test_two_records_for_one_order_is_a_surprise(self):
        body = r.record_marker(ORDER_A) + "\n"
        gh = FakeGitHub(issues=[{"number": 1, "body": body}, {"number": 2, "body": body}])
        with self.assertRaises(Refused):
            r.find_record(gh, ORDER_A)


class SplitCustomerRepo(unittest.TestCase):
    def setUp(self):
        self.repo = "arcforgelabs/synthetic-data"
        patch = mock.patch.object(r, "DATA", self.repo)
        patch.start()
        self.addCleanup(patch.stop)
        role = mock.patch.object(r, "ROLE_SELF", str(FILES / "platform-role-self"))
        role.start()
        self.addCleanup(role.stop)
        rs = load("split_role", FILES / "platform-role-self")
        rs.host_lock = lambda *args, **kwargs: os.open(os.devnull, os.O_RDONLY)
        loader = mock.patch.object(r, "load_module", return_value=rs)
        loader.start()
        self.addCleanup(loader.stop)
        self.root = "/repos/" + self.repo
        self.info = dict(full_name=self.repo, private=True, default_branch="main", fork=False)
        self.fake = FakeGitHub()
        self.path = "customers/c7k2mq.yaml"
        self.calls = []
        self.text = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_A}})
        self.other = r.emit("c12345", {"c12345": {"agent_name": "Other", "order": ORDER_B}})
        self.truncated = False
        import runpy
        forms = mock.patch.object(r, "private_forms", return_value=runpy.run_path(str(INSTALLED_ROOT / r.FORMS)))
        forms.start()
        self.addCleanup(forms.stop)

    def inventory(self, sha):
        import hashlib
        entries = [dict(path="customers", type="tree", mode="040000", sha=HEAD)]
        for name in ("README.md", "support-ssh.json", "deny-terms.txt"):
            entries.append(dict(path="customers/" + name, type="blob", mode="100644", sha=MAIN))
        for name, text in (("customers/c12345.yaml", self.other), (self.path, self.text)):
            if sha == MAIN and name == self.path:
                continue
            raw = text.encode()
            oid = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            entries.append(dict(path=name, type="blob", mode="100644", sha=oid))
        return dict(sha=sha, tree=entries, truncated=self.truncated)

    def gh(self, method, path, body=None):
        self.calls.append((method, path))
        self.assertTrue(path == self.root or path.startswith(self.root + "/"))
        if method == "GET":
            if "/git/commits/" in path:
                sha = path.split("/")[-1]
                return dict(sha=sha, tree=dict(sha=sha), parents=[dict(sha=MAIN)])
            if "/git/trees/" in path:
                return self.inventory(path.split("/")[-1].split("?")[0])
            if "/contents/customers/c12345.yaml?" in path:
                return dict(encoding="base64", content=base64.b64encode(self.other.encode()).decode())
            if path == self.root:
                return self.info
            if path == self.root + "/commits/" + MERGE:
                return dict(files=[dict(filename=self.path)], parents=[dict(sha=MAIN)])
            if path == self.root + "/commits/main":
                return dict(sha=MAIN)
            if path == self.root + "/pulls/77":
                return self.fake.pr
        result = self.fake(method, path, body)
        if method == "POST" and path.endswith("/pulls"):
            result["head"].update(ref=body["head"], repo=self.info.copy())
            result["base"] = dict(ref="main", sha=MAIN, repo=self.info.copy())
        return result

    def test_checkout_uses_data_token_main_only_and_exact_tree(self):
        rs, source, token, github = (mock.Mock() for _ in range(4))
        token.return_value = "data-token"
        source.tarball.return_value = contextlib.nullcontext("stream")
        rs.customer_tree.return_value = HEAD

        def read(sha):
            r.customer_snapshot(rs, source, github, self.gh, token, sha, "installed", "scratch")

        for ref in ("main", MAIN[:7], None, ""):
            self.assertRaises(Refused, read, ref)
        token.assert_not_called()
        rs.on_main.side_effect = Refused("not on main")
        self.assertRaises(Refused, read, MAIN)
        rs.customer_tree.assert_not_called()
        rs.on_main.side_effect = None
        rs.customer_tree.side_effect = Refused("unverified customer commit")
        self.assertRaises(Refused, read, MAIN)
        source.tarball.assert_not_called()
        rs.customer_tree.side_effect = None
        read(MAIN)
        rs.on_main.assert_called_with(github, self.repo, "data-token", MAIN, trains=False)
        token.assert_called_with(self.repo)
        rs.customer_tree.assert_called_with(self.gh, self.repo, MAIN)
        source.tarball.assert_called_once_with(self.repo, "data-token", MAIN)
        base = self.repo.replace("/", "-")
        rs.unpack.assert_called_once_with("stream", "scratch", (base + "-" + MAIN, base + "-" + MAIN[:7]))
        rs.overlay_customers.assert_called_once_with("installed", "scratch", expected_tree=HEAD)

    def write(self, sha=MAIN, path=None):
        return r.pull_request(self.gh, order(), "c7k2mq", path or self.path, self.text, sha)

    def test_writer_only_changes_customer_in_private_data_repository(self):
        self.assertEqual(self.write(), MERGE)
        self.assertTrue(self.fake.merged)
        self.assertEqual(self.fake.files[(MERGE, self.path)], self.text)

        self.assertFalse(any("/check-runs" in path for _, path in self.calls))

    def test_invalid_sibling_or_moved_base_blocks_private_merge(self):
        with mock.patch.object(self, "other", "invalid private value"):
            with self.assertRaises(Refused) as caught:
                self.write()
            self.assertNotIn("invalid private value", str(caught.exception))
        with mock.patch.dict(self.fake.pr["base"], sha=HEAD):
            self.assertRaises(Refused, self.write)
        self.assertFalse(self.fake.merged)

    def test_lost_merge_response_rechecks_squash_ancestry_and_current_record(self):
        self.assertEqual(self.write(), MERGE)
        current = "f" * 40
        normal = self.gh
        def retry(method, path, body=None):
            self.assertEqual(method, "GET")
            if path.endswith("/commits/main"):
                return dict(sha=current)
            if path.endswith(f"/compare/{MERGE}...{current}?per_page=1"):
                return dict(status="ahead")
            return normal(method, path, body)
        self.gh = retry
        self.fake.files[current, self.path] = self.text
        for base in (MAIN, current):
            self.assertEqual(self.write(base), MERGE)
        self.fake.files[current, self.path] = "different"
        self.assertRaises(Refused, self.write)

    def interrupted_writer(self):
        branch = r.BRANCH_PREFIX + ORDER_A
        blob = "d" * 40
        self.change = dict(filename=self.path, sha=blob, status="added")
        self.commit = dict(sha=HEAD, parents=[dict(sha=MAIN)], files=[self.change],
                           commit=dict(tree=dict(sha=MERGE)))
        self.entry = dict(path=self.path, type="blob", mode="100644", sha=blob)
        self.listing = dict(sha=MERGE, truncated=False, tree=[self.entry])
        self.pending = dict(ref="refs/heads/" + branch, object=dict(type="commit", sha=HEAD))
        self.written = (branch, self.path)
        normal = self.gh

        def gh(method, path, body=None):
            if method == "POST" and path.endswith("/pulls") and not self.interrupted:
                self.interrupted = True
                raise r.HTTPError(503)
            if self.interrupted:
                if method == "POST" and path.endswith("/git/refs"):
                    raise r.HTTPError(422)
                if path == self.root + "/git/ref/heads/" + branch:
                    return self.pending
                if path == self.root + "/commits/" + HEAD:
                    return self.commit
                if not self.fake.pr and path == self.root + "/git/trees/" + MERGE + "?recursive=1":
                    return self.listing
                if path == self.root + "/contents/" + self.path + "?ref=" + HEAD and not self.fake.pr:
                    return dict(encoding="base64", content=base64.b64encode(
                        self.fake.files[self.written].encode()).decode())
            return normal(method, path, body)

        self.interrupted = False
        self.gh = gh
        self.assertRaises(r.HTTPError, self.write)
        self.assertEqual(self.fake.files[self.written], self.text)
        self.assertIsNone(self.fake.pr)

    def test_interrupted_contents_write_recovers_once_with_local_validation(self):
        self.interrupted_writer()
        self.truncated = True
        self.assertRaises(Refused, self.write)
        self.assertFalse(self.fake.merged)
        self.assertIsNotNone(self.fake.pr)
        self.truncated = False
        self.assertEqual(self.write(), MERGE)
        self.assertEqual(self.calls.count(("PUT", self.root + "/contents/" + self.path)), 1)

    def test_interrupted_contents_write_rejects_unexpected_branch_without_writing(self):
        self.interrupted_writer()
        self.calls.clear()
        for target, changes in (
                (self.pending, dict(ref="refs/heads/other")),
                (self.commit, dict(sha=MERGE)), (self.commit, dict(parents=[dict(sha=MERGE)])),
                (self.commit, dict(parents=[dict(sha=MAIN), dict(sha=MERGE)])),
                (self.commit, dict(files=[self.change, self.change])),
                (self.change, dict(filename="customers/other.yaml")), (self.change, dict(status="renamed")),
                (self.listing, dict(truncated=True)), (self.listing, dict(tree=[])),
                (self.entry, dict(mode="100755")), (self.entry, dict(mode="120000")),
                (self.entry, dict(sha=MERGE)), (self.fake.files, {self.written: "unexpected"})):
            with self.subTest(changes=changes), mock.patch.dict(target, changes):
                self.assertRaises(Refused, self.write)
        self.assertTrue(all(method == "GET" for method, _ in self.calls))
        self.assertIsNone(self.fake.pr)

    def test_wrong_destination_and_stale_pin_block_all_writes(self):
        self.assertRaises(r.Wait, self.write, HEAD)
        for sha in ("main", MAIN[:7], None):
            self.assertRaises(Refused, self.write, sha)
        self.assertRaises(Refused, self.write, MAIN, "customers/c12345.yaml")
        for changes in (dict(private=False), dict(full_name=r.REPO), dict(default_branch="other"), dict(fork=True)):
            with mock.patch.dict(self.info, changes):
                self.assertRaises(Refused, self.write)
                self.assertRaises(Refused, r.close_pending_archive_pr, self.gh, ORDER_A)
        self.assertTrue(all(method == "GET" for method, _ in self.calls))

    def test_reused_pr_requires_own_branch_and_main_before_merge(self):
        self.truncated = True
        self.assertRaises(Refused, self.write)
        self.truncated = False
        self.calls.clear()
        for side in ("base", "head"):
            for changes in (dict(ref="other"), dict(repo=dict(full_name=r.REPO))):
                with mock.patch.dict(self.fake.pr[side], changes):
                    self.assertRaises(Refused, self.write)
        self.assertTrue(all(method == "GET" for method, _ in self.calls))
        self.assertEqual(self.write(), MERGE)


class PullRequest(unittest.TestCase):
    def setUp(self):
        self.path = "customers/c7k2mq.yaml"
        self.text = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_A}})

    def test_waits_for_ci_then_merges_the_one_file(self):
        gh = FakeGitHub(ci="running")
        with self.assertRaises(r.Wait):
            r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN)
        self.assertEqual(gh.pr["branch"], r.BRANCH_PREFIX + ORDER_A)
        gh.ci = "success"
        self.assertEqual(r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN), MERGE)
        # A replay finds the merged pull request and opens no second one.
        self.assertEqual(r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN), MERGE)
        self.assertEqual(sum(1 for m, p in gh.calls if m == "POST" and p.endswith("/pulls")), 1)

    def test_a_failed_check_a_closed_pull_request_or_an_extra_file(self):
        gh = FakeGitHub(ci="failure")
        with self.assertRaises(Refused):
            r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN)
        gh.pr.update(state="closed")
        with self.assertRaises(Refused):
            r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN)
        gh = FakeGitHub(extra_file="customers/cother.yaml")
        with self.assertRaises(Refused):
            r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN)
        self.assertFalse(gh.merged, "refused before the merge, while main is unchanged")

    def test_a_branch_with_other_bytes_is_refused_before_the_merge(self):
        # A state file lost after the pull request was opened: the next run
        # renders another box, but the open pull request holds the old one.
        gh = FakeGitHub(ci="running")
        with self.assertRaises(r.Wait):
            r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN)
        gh.ci = "success"
        other = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Other", "order": ORDER_A}})
        with self.assertRaises(Refused):
            r.pull_request(gh, order(), "c7k2mq", self.path, other, MAIN)
        self.assertFalse(gh.merged)

    def test_no_check_run_yet_or_one_from_another_app_waits(self):
        for gh in (FakeGitHub(ci="none"), FakeGitHub(app="some-other-app")):
            with self.assertRaises(r.Wait):
                r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN)
            self.assertFalse(gh.merged)


class Soon(unittest.TestCase):
    """The runner looks again every 10 seconds while the gate runs, in the same tick."""

    def setUp(self):
        self.path = "customers/c7k2mq.yaml"
        self.text = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_A}})

    def clock(self, gh, green_after):
        now, slept = [0.0], []

        def sleep(seconds):
            slept.append(seconds)
            now[0] += seconds
            if now[0] >= green_after:
                gh.ci = "success"
        return {"soon_for": r.SOON_FOR, "clock": lambda: now[0], "sleep": sleep}, slept

    def test_a_gate_that_turns_green_merges_in_the_same_tick(self):
        gh = FakeGitHub(ci="running")
        deps, slept = self.clock(gh, 70)
        merged = r.soon(lambda: r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN), deps)
        self.assertEqual(merged, MERGE)
        self.assertEqual(slept, [r.SOON_EVERY] * 7)
        self.assertEqual(sum(1 for m, p in gh.calls if m == "POST" and p.endswith("/pulls")), 1)

    def test_a_slow_gate_goes_up_as_a_wait_after_the_cap(self):
        gh = FakeGitHub(ci="running")
        deps, slept = self.clock(gh, 10 ** 6)
        with self.assertRaises(r.Wait):
            r.soon(lambda: r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN), deps)
        self.assertEqual(sum(slept), r.SOON_FOR)
        self.assertFalse(gh.merged)

    def test_without_soon_for_it_waits_at_once_and_a_refusal_is_not_retried(self):
        gh = FakeGitHub(ci="running")
        with self.assertRaises(r.Wait):
            r.soon(lambda: r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN), {})
        gh, calls = FakeGitHub(ci="failure"), []
        deps, slept = self.clock(gh, 0)
        with self.assertRaises(Refused):
            r.soon(lambda: calls.append(1) or r.pull_request(gh, order(), "c7k2mq", self.path, self.text, MAIN), deps)
        self.assertEqual((calls, slept), ([1], []))


class TaskTimes(unittest.TestCase):
    def test_only_the_callback_lines_and_at_most_the_limit(self):
        out = "TASK [x]\nok: [h]\ntask-time:   83.4s  openclaw-gateway : Install Homebrew, first time only\n" \
              "token=abc task-time: nothing\n" + "".join(f"task-time:    1.0s  t{i}\n" for i in range(20))
        lines = r.task_times(out)
        self.assertEqual(lines[0], "task-time:   83.4s  openclaw-gateway : Install Homebrew, first time only")
        self.assertEqual(len(lines), 12)
        self.assertNotIn("token", "".join(lines))


class ToMerge(unittest.TestCase):
    def deps(self, state, gh, api):
        picks = iter(["x4k9t"])
        return {"api": api, "progress": r.Progress(api, KEY), "gh": gh, "state": state, "stripe": lambda path: subscription(), "owner": OWNER,
                "choose": lambda: next(picks), "halt": os.path.join(state, "HALT")}

    def test_the_box_is_chosen_once_and_kept_across_ticks(self):
        account = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_B}})
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root, files={"c7k2mq.yaml": account})
            gh, api = FakeGitHub(ci="running"), FakeAPI()
            deps = self.deps(state, gh, api)
            with self.assertRaises(r.Wait):
                r.to_merge(row(), root, MAIN, deps)
            # choose() is spent: a second pick would raise StopIteration.
            gh.ci = "success"
            done = r.to_merge(row(), root, MAIN, deps)
            self.assertEqual(done["box"], "bx4k9t")
            self.assertEqual(done["merge"], MERGE)
            self.assertIn("bx4k9t:", gh.files[(MERGE, "customers/c7k2mq.yaml")])
            self.assertEqual(api.reports[-1], (ORDER_A, "building", 3, "bx4k9t"))

    def test_an_owner_who_joins_mid_build_becomes_the_buyer_and_nothing_else_may_change(self):
        account = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_B}})
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root, files={"c7k2mq.yaml": account})
            gh, api = FakeGitHub(ci="running"), FakeAPI()
            deps = self.deps(state, gh, api)
            deps["owner"] = lambda a, u: True
            with self.assertRaises(r.Wait):
                r.to_merge(row(buyer_uid=None), root, MAIN, deps)
            self.assertIsNone(api.state(ORDER_A)["order"]["buyer_uid"])
            gh.ci = "success"
            done = r.to_merge(row(), root, MAIN, deps)
            self.assertEqual(done["order"]["buyer_uid"], BUYER)
            self.assertEqual(api.state(ORDER_A)["order"]["buyer_uid"], BUYER)
            with self.assertRaisesRegex(Refused, "order changed"):
                r.to_merge(row(buyer_uid="55555555-5555-4555-8555-555555555555"), root, MAIN, deps)

    def test_an_order_already_on_main_needs_no_pull_request(self):
        account = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_A}})
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root, files={"c7k2mq.yaml": account})
            gh = FakeGitHub()
            done = r.to_merge(row(), root, MAIN, self.deps(state, gh, FakeAPI()))
            self.assertEqual((done["box"], done["merge"]), ("c7k2mq", MAIN))
            self.assertFalse(any(p.endswith("/pulls") and m == "POST" for m, p in gh.calls))


ORDER_C = "44444444-4444-4444-8444-444444444444"


class Leases:
    """Stands in for the host locks of run_once: a name is held or free."""

    def __init__(self, taken=()):
        self.taken, self.log = set(taken), []

    def lease(self, name):
        if name in self.taken:
            return None
        self.taken.add(name)
        self.log.append(name)
        return name

    def release(self, name):
        self.taken.discard(name)


class Tick(unittest.TestCase):
    def deps(self, state, api, stripe=None, gh=None, leases=None):
        deps = {"api": api, "progress": r.Progress(api, KEY), "gh": gh or FakeGitHub(ci="running"), "state": state, "halt": os.path.join(state, "HALT"),
                "stripe": stripe or (lambda path: subscription()), "owner": OWNER, "choose": lambda: "x4k9t"}
        if leases:
            deps.update(lease=leases.lease, release=leases.release)
        return deps

    @staticmethod
    def by_order(**status):
        """Stripe's answer for each order: canceled for a named order, else paid."""
        def stripe(path):
            oid = next(o for o, sub in (("A", ORDER_A), ("B", ORDER_B), ("C", ORDER_C)) if sub[:8] in path)
            real = {"A": ORDER_A, "B": ORDER_B, "C": ORDER_C}[oid]
            return subscription(status=status.get(oid, "active"), metadata={"order_id": real})
        return stripe

    ACCOUNTS = {ORDER_A: "c7k2mq", ORDER_B: "cqrs00", ORDER_C: "czed00"}

    def rows(self, *orders, account=None):
        return [row(order_id=o, subscription_id="sub_" + o[:8] + "abcdef", account_id=account or self.ACCOUNTS[o])
                for o in orders]

    def each_order_its_own_github(self, deps, stripe):
        """The fake GitHub holds one pull request, so each order gets its own:
        the Stripe read at stage 1 names the order that is in work."""
        fakes, current = {}, []

        def read(path):
            current[:] = [o for o in (ORDER_A, ORDER_B, ORDER_C) if o[:8] in path]
            return stripe(path)

        deps.update(stripe=read, owner=lambda account, uid: uid == BUYER,
                    gh=lambda *a: fakes.setdefault(current[0], FakeGitHub(ci="running"))(*a))
        return deps

    def test_a_surprise_stops_that_order_and_reports_halted(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            deps = self.deps(state, api, stripe=lambda path: subscription(status="canceled"))
            self.assertEqual(r.tick(deps, root, MAIN), 1)
            self.assertEqual(stopped(api), [ORDER_A])
            self.assertFalse(os.path.exists(deps["halt"]), "one stopped order does not stop the others")
            self.assertEqual(api.reports[-1][:2], (ORDER_A, "halted"))
            # No worker takes it again.
            del api.reports[:]
            self.assertEqual(r.tick(deps, root, MAIN), 0)
            self.assertEqual(api.reports, [])

    def test_a_stopped_order_does_not_hold_the_line(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI(self.rows(ORDER_A, ORDER_B))
            deps = self.each_order_its_own_github(self.deps(state, api), self.by_order(A="canceled"))
            self.assertEqual(r.tick(deps, root, MAIN), 1)  # A stops; the pass ends
            self.assertEqual(r.tick(deps, root, MAIN), 0)  # B starts (and waits for its check)
            self.assertEqual(stopped(api), [ORDER_A])
            self.assertIn((ORDER_B, "building", 3, "cqrs00"), api.reports)

    def test_a_waiting_order_does_not_hold_the_line(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI(self.rows(ORDER_A, ORDER_B))
            deps = self.each_order_its_own_github(self.deps(state, api), self.by_order())
            self.assertEqual(r.tick(deps, root, MAIN), 0)
            started = {rep[0] for rep in api.reports if rep[1:3] == ("building", 3)}
            self.assertEqual(started, {ORDER_A, ORDER_B}, "both orders are in work after one pass")
            self.assertEqual(stopped(api), [])

    def test_a_later_order_of_the_same_account_waits_for_the_older_one(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI(self.rows(ORDER_A, ORDER_B, account="c7k2mq"))
            deps = self.deps(state, api, stripe=self.by_order())
            for _ in range(2):  # A waits for its check; B never starts behind it
                self.assertEqual(r.tick(deps, root, MAIN), 0)
            self.assertEqual({rep[0] for rep in api.reports}, {ORDER_A})
            # Also behind a stopped order: Samuel decides that account first.
            # The console lists a halted order last; the paid time gives the age.
            older, newer = self.rows(ORDER_A, ORDER_B, account="c7k2mq")
            api.rows = [{**newer, "paid_at": 2000}, {**older, "paid_at": 1000, "runner": {"state": "halted"}}]
            del api.reports[:]
            self.assertEqual(r.tick(deps, root, MAIN), 0)
            self.assertEqual(api.reports, [])

    def test_the_oldest_order_of_an_account_is_by_paid_time_not_by_place(self):
        a, b, c = self.rows(ORDER_A, ORDER_B, ORDER_C, account="c7k2mq")
        other = self.rows(ORDER_A)[0] | {"order_id": ORDER_C, "account_id": "cqrs00"}
        self.assertEqual(r.oldest_of_each_account([{**a, "paid_at": 30}, {**b, "paid_at": 10}, {**c, "paid_at": 20}]),
                         {"c7k2mq": ORDER_B})
        self.assertEqual(r.oldest_of_each_account([{**b, "paid_at": 5}, {**a, "paid_at": 5}, other]),
                         {"c7k2mq": ORDER_A, "cqrs00": ORDER_C})
        # Rows of a wrong form name no account; stage 1 refuses them.
        self.assertEqual(r.oldest_of_each_account(["x", {"account_id": "../x", "order_id": ORDER_A},
                                                   {**a, "paid_at": True}, {**b, "paid_at": 7}]), {"c7k2mq": ORDER_B})

    def test_the_third_stopped_order_sets_the_halt_latch(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI(self.rows(ORDER_A, ORDER_B, ORDER_C))
            deps = self.deps(state, api, stripe=self.by_order(A="canceled", B="canceled", C="canceled"))
            self.assertEqual([r.tick(deps, root, MAIN) for _ in range(2)], [1, 1])
            self.assertFalse(os.path.exists(deps["halt"]))
            self.assertEqual(r.tick(deps, root, MAIN), 1)
            self.assertEqual(stopped(api), sorted([ORDER_A, ORDER_B, ORDER_C]))
            self.assertEqual(Path(deps["halt"]).read_text(), "orders\n")

    def test_the_halt_latch_stops_the_pass(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            deps = self.deps(state, api)
            r.halt(state, deps["halt"], "manual")
            self.assertEqual(r.tick(deps, root, MAIN), 1)
            self.assertEqual(api.reports, [])

    def test_a_worker_skips_an_order_that_another_worker_holds(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            leases = Leases(taken={"order-" + ORDER_A})
            self.assertEqual(r.tick(self.deps(state, api, leases=leases), root, MAIN), 0)
            self.assertEqual(api.reports, [])
            self.assertEqual(leases.log, [])

    def test_a_worker_gets_the_source_only_for_an_order_it_takes(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            got = []

            def tree():
                got.append(root)
                return root

            held = Leases(taken={"order-" + ORDER_A})
            self.assertEqual(r.tick(self.deps(state, FakeAPI([row()]), leases=held), tree, MAIN), 0)
            self.assertEqual(r.tick(self.deps(state, FakeAPI([])), tree, MAIN), 0)
            self.assertEqual(got, [])
            api = FakeAPI([row()])
            self.assertEqual(r.tick(self.deps(state, api), tree, MAIN), 0)
            self.assertEqual(got, [root])
            self.assertTrue(api.reports)

    def test_two_orders_of_one_account_never_run_at_the_same_time(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI(self.rows(ORDER_B, account="c7k2mq"))
            # Another worker builds order A of the same account (this pass
            # read the order list after A left it).
            leases = Leases(taken={"order-" + ORDER_A, "order-account-c7k2mq"})
            self.assertEqual(r.tick(self.deps(state, api, stripe=self.by_order(), leases=leases), root, MAIN), 0)
            self.assertEqual(api.reports, [])
            self.assertEqual(leases.taken, {"order-" + ORDER_A, "order-account-c7k2mq"}, "the order lease is given back")

    def test_leases_are_given_back_after_the_order(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            for stripe in (self.by_order(), self.by_order(A="canceled")):  # a wait, then a stop
                leases = Leases()
                r.tick(self.deps(state, FakeAPI(self.rows(ORDER_A)), stripe=stripe, leases=leases), root, MAIN)
                self.assertEqual(leases.log, ["order-" + ORDER_A, "order-account-c7k2mq"])
                self.assertEqual(leases.taken, set())

    def test_an_account_id_of_a_wrong_form_is_never_a_lease_name(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            leases = Leases()
            api = FakeAPI([row(account_id="../../etc")])
            self.assertEqual(r.tick(self.deps(state, api, leases=leases), root, MAIN), 1)
            self.assertEqual(leases.log, ["order-" + ORDER_A])
            self.assertEqual(stopped(api), [ORDER_A])

    def test_a_console_that_is_down_is_not_a_surprise(self):
        class Down(FakeAPI):
            def orders(self):
                raise r.HTTPError(503)
        with tempfile.TemporaryDirectory() as state:
            deps = {"api": Down(), "state": state, "halt": os.path.join(state, "HALT")}
            self.assertEqual(r.tick(deps, state, MAIN), 0)
            self.assertFalse(os.path.exists(deps["halt"]))

    def test_waiting_is_not_a_surprise(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            deps = {"api": api, "progress": r.Progress(api, KEY), "gh": FakeGitHub(ci="running"), "state": state,
                    "halt": os.path.join(state, "HALT"), "stripe": lambda path: subscription(),
                    "owner": OWNER, "choose": lambda: "x4k9t"}
            self.assertEqual(r.tick(deps, root, MAIN), 0)
            self.assertFalse(os.path.exists(deps["halt"]))



# ---- Stages 4 to 9 -----------------------------------------------------------

import contextlib


def console_plan(box, account):
    old = [{"name": "c0test", "hostname": "c0test.arcforge.space"}]
    new = {"name": box, "account": account, "hostname": f"{box}.arcforge.space"}
    return {"resource_changes": [change(r.CLAWS_KV, ["update"], "cloudflare_workers_kv",
                                        {"value": json.dumps(old)}, {"value": json.dumps(old + [new])})]}


BOX_STATE = "tofu/customers@box-bx4k9t"  # the own state of BuildBox.BOX


class FakeTofu:
    """Plans per stack: the first plan of each stack, then empty ones. An
    applied box list stays: later console plans show it with no change."""

    def __init__(self, plans, listed=None):
        self.plans = {k: list(v) for k, v in plans.items()}
        self.saved, self.calls, self.trees = {}, [], []
        self.kv = {"value": json.dumps(listed)} if listed is not None else None

    def __call__(self, dest, stack, *args, out=False):
        self.calls.append((stack, args[0]))
        self.trees.append((stack, args[0], dest))
        if args[0] == "apply":
            for c in self.saved[args[-1]]["resource_changes"]:
                if c["address"] == r.CLAWS_KV and c["change"]["actions"] == ["update"]:
                    self.kv = c["change"]["after"]
        if args[0] == "plan":
            path = args[-1].removeprefix("-out=")
            queue = self.plans[stack]
            empty = {"resource_changes": []}
            if stack == "tofu/console" and self.kv:
                empty = {"resource_changes": [change(r.CLAWS_KV, ["no-op"], "cloudflare_workers_kv", self.kv, self.kv)]}
            self.saved[path] = queue.pop(0) if queue else empty
        if args[0] == "show":
            return json.dumps(self.saved[args[-1]]).encode()
        return b""


class ConsoleProgress(unittest.TestCase):
    """The rebuildable gateway: order progress lives in the console order
    record, signed by the runner, and the gateway keeps no state of its own."""

    def deps(self, state, api, **kw):
        deps = {"api": api, "progress": r.Progress(api, KEY), "gh": FakeGitHub(ci="running"), "state": state,
                "halt": os.path.join(state, "HALT"), "stripe": lambda path: subscription(), "owner": OWNER,
                "choose": lambda: "x4k9t"}
        deps.update(kw)
        return deps

    def test_the_signature_binds_the_data_and_the_order(self):
        text = r.seal(KEY, ORDER_A, {"box": "bx4k9t", "done": [4]})
        self.assertEqual(r.unseal(KEY, ORDER_A, text), {"box": "bx4k9t", "done": [4]})
        changed = json.loads(text)
        changed["data"]["done"] = [4, 5, 6, 7, 8]
        for bad, why in ((json.dumps(changed), "signature"), (text, "signature"), ("[]", "cannot be read"),
                         ("not json", "cannot be read"), (json.dumps({**changed, "v": 2}), "cannot be read")):
            with self.subTest(bad=bad[:30]), self.assertRaisesRegex(Refused, why):
                r.unseal(KEY, ORDER_B if bad == text else ORDER_A, bad)
        with self.assertRaisesRegex(Refused, "signature"):
            r.unseal(b"x" * 32, ORDER_A, text)
        with self.assertRaisesRegex(Refused, "too large"):
            r.seal(KEY, ORDER_A, {"rendered": "x" * r.MAX_PROGRESS})

    def test_the_key_comes_from_the_runner_token_and_follows_it(self):
        token = {"client_id": "id.access", "client_secret": "s" * 40}
        self.assertEqual(r.progress_key(token), r.progress_key(dict(token)))
        self.assertNotEqual(r.progress_key(token), r.progress_key({**token, "client_secret": "t" * 40}))
        self.assertNotIn(b"s" * 16, r.progress_key(token))
        with self.assertRaises(Refused):
            r.progress_key({"client_id": "x"})

    def test_a_rebuilt_gateway_goes_on_from_the_console(self):
        account = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_B}})
        with tempfile.TemporaryDirectory() as root:
            checkout(root, files={"c7k2mq.yaml": account})
            gh, api = FakeGitHub(ci="running"), FakeAPI([row()])
            with tempfile.TemporaryDirectory() as old:
                picks = iter(["x4k9t"])
                deps = self.deps(old, api, gh=gh, choose=lambda: next(picks))
                self.assertEqual(r.tick(deps, root, MAIN), 0)  # waits for its check
                self.assertEqual(os.listdir(old), [], "the gateway keeps no order state")
            # The old gateway and its disk are gone. A new one reads the console.
            gh.ci = "success"
            with tempfile.TemporaryDirectory() as new:
                deps = self.deps(new, api, gh=gh, choose=lambda: self.fail("a second box choice"))
                state = r.to_merge(api.orders()[0], root, MAIN, deps)
            self.assertEqual((state["box"], state["merge"]), ("bx4k9t", MERGE))
            self.assertEqual(len([c for c in gh.calls if c == ("POST", f"/repos/{r.TRACKER}/issues")]), 1)

    def test_a_changed_console_row_stops_the_order_and_builds_nothing(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            api.saved[ORDER_A] = r.seal(b"not the runner key".ljust(32), ORDER_A, {"done": [4, 5, 6, 7, 8]})
            gh = FakeGitHub()
            self.assertEqual(r.tick(self.deps(state, api, gh=gh), root, MAIN), 1)
            self.assertEqual(stopped(api), [ORDER_A])
            self.assertEqual(gh.calls, [])

    def test_the_console_cannot_start_a_stopped_order_again(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row(runner={"state": "building", "stage": 3, "box_id": "bx4k9t"})])
            api.saved[ORDER_A] = r.seal(KEY, ORDER_A, {"halted": True, "stopped": True, "stage": 3})
            self.assertEqual(r.tick(self.deps(state, api), root, MAIN), 0)
            self.assertEqual(api.reports, [])

    def test_a_save_the_console_does_not_take_is_a_wait(self):
        class Lost(FakeAPI):
            def save_progress(self, order_id, text):
                raise r.HTTPError(503)
        with self.assertRaisesRegex(r.Wait, "HTTP 503"):
            r.Progress(Lost(), KEY).save(ORDER_A, {"stage": 4})

    def test_the_consoles_halt_latch_stops_the_pass(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            deps = self.deps(state, api)
            r.halt(state, deps["halt"], "manual", api)
            self.assertEqual((api.latch, Path(deps["halt"]).read_text()), ("manual", "manual\n"))
            os.remove(deps["halt"])  # a rebuild: the file is gone, the console row is not
            self.assertEqual(r.tick(deps, root, MAIN), 1)
            self.assertEqual(api.reports, [])

    def test_the_third_stopped_order_counts_the_consoles_stops(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            api.runner = {ORDER_B: ("halted", 4, None), ORDER_C: ("halted", 8, None)}  # before a rebuild
            deps = self.deps(state, api, stripe=lambda path: subscription(status="canceled"))
            self.assertEqual(r.tick(deps, root, MAIN), 1)
            self.assertEqual(api.latch, "orders")

    def test_resume_lifts_one_stop_and_the_cut_is_taken_again(self):
        api = FakeAPI([row()])
        api.saved[ORDER_A] = r.seal(KEY, ORDER_A, {"order": order(), "halted": True, "stopped": True, "stage": 8, "box": "bx4k9t"})
        api.report(ORDER_A, "halted", 8, "bx4k9t")
        deps = {"api": api, "progress": r.Progress(api, KEY)}
        r.resume(deps, ORDER_A)
        self.assertEqual(api.state(ORDER_A), {"order": order(), "stopped": True, "stage": 8, "box": "bx4k9t"})
        self.assertEqual(api.reports[-1], (ORDER_A, "building", 8, "bx4k9t"))
        api.latch = "orders"
        r.resume(deps, "manual")
        self.assertEqual(api.latch, "orders", "a resume names the same tag")
        r.resume(deps, "orders")
        self.assertIsNone(api.latch)
        with self.assertRaises(Refused):
            r.resume(deps, "../x")

    def test_a_stopped_order_with_a_bad_signature_does_not_block_the_pass(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            api.saved[ORDER_A] = r.seal(b"the old runner key".ljust(32), ORDER_A, {"order": order(), "stage": 4, "box": "bx4k9t"})
            deps = self.deps(state, api)
            self.assertEqual(r.tick(deps, root, MAIN), 1)
            self.assertEqual(stopped(api), [ORDER_A])
            reports = len(api.reports)
            self.assertEqual(r.tick(deps, root, MAIN), 0, "a stopped order is skipped, not stopped again")
            self.assertEqual(len(api.reports), reports)
            self.assertIsNone(api.latch)
            # After a token rotation the reviewed resume takes the value and signs it again.
            self.assertIn("failed its signature check", r.resume(deps, ORDER_A))
            self.assertEqual(api.state(ORDER_A), {"order": order(), "stopped": True, "stage": 4, "box": "bx4k9t"})

    def test_a_resume_value_left_in_the_repo_is_harmless(self):
        api = FakeAPI([row()])
        api.report(ORDER_A, "built", 9, "bx4k9t")
        deps = {"api": api, "progress": r.Progress(api, KEY)}
        self.assertIn("nothing to resume", r.resume(deps, ORDER_A))
        api.report(ORDER_A, "building", 4, "bx4k9t")
        api.saved[ORDER_A] = r.seal(b"not the runner key".ljust(32), ORDER_B, {"stage": 9})
        self.assertIn("nothing to resume", r.resume(deps, ORDER_A), "a value is trusted only for a stopped order")
        self.assertIn("nothing to resume", r.resume(deps, ORDER_C), "no console row")
        self.assertEqual(set(api.saved), {ORDER_A})

    def test_an_old_stop_before_stage_one_starts_again(self):
        with tempfile.TemporaryDirectory() as legacy:
            Path(legacy, r.HALTED).mkdir()
            Path(legacy, r.HALTED, ORDER_A).write_text("")
            api = FakeAPI([row()])
            api.report(ORDER_A, "halted", 1)
            r.resume({"api": api, "progress": r.Progress(api, KEY, legacy)}, ORDER_A)
            self.assertEqual(r.Progress(api, KEY, legacy).load(ORDER_A), {})

    def test_a_worker_reads_the_progress_again_after_it_takes_the_lease(self):
        api = FakeAPI([row()])
        progress = r.Progress(api, KEY)
        progress.seen(api.orders())
        api.saved[ORDER_A] = r.seal(KEY, ORDER_A, {"stage": 3})  # another worker saved since
        self.assertEqual(progress.load(ORDER_A), {})
        progress.forget(ORDER_A)
        self.assertEqual(progress.load(ORDER_A), {"stage": 3})

    def test_a_malformed_signature_is_refused_not_a_crash(self):
        text = json.dumps({"v": 1, "data": {}, "mac": "\u00e9" * 64})
        with self.assertRaises(Refused):
            r.unseal(KEY, ORDER_A, text)

    def test_old_state_files_move_to_the_console_once(self):
        with tempfile.TemporaryDirectory() as legacy:
            Path(legacy, ORDER_A + ".json").write_text(json.dumps({"box": "bx4k9t", "done": [4]}))
            Path(legacy, r.HALTED).mkdir()
            Path(legacy, r.HALTED, ORDER_B).write_text("")
            api = FakeAPI()
            progress = r.Progress(api, KEY, legacy)
            self.assertEqual(progress.load(ORDER_A), {"box": "bx4k9t", "done": [4]})
            self.assertEqual(progress.load(ORDER_B), {"halted": True})
            progress.save(ORDER_A, {"box": "bx4k9t", "done": [4, 5]})
            Path(legacy, ORDER_A + ".json").unlink()
            self.assertEqual(r.Progress(api, KEY, legacy).load(ORDER_A), {"box": "bx4k9t", "done": [4, 5]})


class ToolsMoved(unittest.TestCase):
    def test_a_worker_that_waited_through_a_role_run_stops(self):
        with tempfile.TemporaryDirectory() as d:
            old, new = os.path.join(d, "releases", "a" * 40), os.path.join(d, "releases", "b" * 40)
            os.makedirs(old)
            os.makedirs(new)
            current = os.path.join(d, "current")
            os.symlink(old, current)
            self.assertFalse(r.tools_moved(old, current))
            os.remove(current)
            os.symlink(new, current)
            self.assertTrue(r.tools_moved(old, current))
            self.assertFalse(r.tools_moved("/usr/local", current))

    def test_the_check_runs_right_after_the_role_lock(self):
        source = Path(r.__file__).read_text()
        lock = source.index("role = rs.host_lock(rs.ROLE_LOCK, shared=True")
        self.assertLess(source.index("if tools_moved():", lock), source.index("token_tool = ", lock))


class BuildBox(unittest.TestCase):
    BOX = "bx4k9t"

    def setUp(self):
        self.store = {}  # the console's progress column, kept across ticks

    def store_state(self):
        api = FakeAPI()
        api.saved = self.store
        return api.state(ORDER_A)

    def run_build(self, state_dir, tofu, gateway=lambda mode, box, sha: 0, backup=lambda box, sha: None, state=None,
                  console_busy=False):
        gh, api, kc = FakeGitHub(), FakeAPI(), []
        api.saved = self.store
        gh.issues.append({"number": 901, "body": r.record_marker(ORDER_A)})
        state = state or {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901}
        self.console_lock = []
        self.checkouts = []

        @contextlib.contextmanager
        def checkout(sha):
            # Stage 4 plans at the merge commit, stage 5 at the newest main.
            self.assertIn(sha, (MERGE, NEWEST))
            self.checkouts.append(sha)
            tree = os.path.join(state_dir, sha[:1])
            os.makedirs(tree, exist_ok=True)
            yield tree

        @contextlib.contextmanager
        def console_lock():
            if console_busy:
                raise r.Wait("another order has the tofu/console stage")
            self.console_lock.append("taken")
            try:
                yield
            finally:
                self.console_lock.append("free")

        deps = {"api": api, "progress": r.Progress(api, KEY), "gh": gh, "state": state_dir, "checkout": checkout, "tofu": tofu,
                "keycloak_new_box": lambda *a: kc.append(a), "backup_key": backup, "gateway": gateway,
                "main": lambda: NEWEST, "console_lock": console_lock}
        return r.build_box(state, deps), gh, api, kc

    def test_missing_gateway_check_retries_only_monitoring_before_completion(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            calls = []
            def gateway(*args):
                calls.append(args)
                return 0
            with mock.patch.object(FakeAPI, "gateway_check", return_value=None), self.assertRaises(r.Wait):
                self.run_build(d, tofu, gateway)
            self.assertEqual(self.store_state()["done"], [4, 5, 6, 7, 8])
            for bad in (0, self.store_state()["times"]["8"], time.time() + 900, "1", True):
                with mock.patch.object(FakeAPI, "gateway_check", return_value=bad), self.assertRaises(r.Wait):
                    self.run_build(d, tofu, gateway, state=self.store_state())
            resumed = self.store_state()
            resumed["stage"] = 3
            state, _, api, _ = self.run_build(d, tofu, gateway, state=resumed)
            self.assertEqual(api.reports[0], (ORDER_A, "building", 8, self.BOX))
            self.assertIn(9, state["done"])
            self.assertEqual(len(calls), 1)

    def test_stage_5_runs_alone_at_the_newest_main(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            self.run_build(d, tofu)
            self.assertEqual({tree for stack, _, tree in tofu.trees if stack == BOX_STATE}, {os.path.join(d, MERGE[:1])})
            self.assertEqual({tree for stack, _, tree in tofu.trees if stack == "tofu/console"}, {os.path.join(d, NEWEST[:1])})
            self.assertEqual(self.console_lock, ["taken", "free"])

    def test_stage_5_waits_while_another_order_has_the_console_stage(self):
        # The lock is busy: no wait under the role lock, the order goes on later.
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            with self.assertRaises(r.Wait):
                self.run_build(d, tofu, console_busy=True)
            self.assertEqual(self.store_state()["done"], [4])
            self.assertFalse([call for call in tofu.calls if call[0] == "tofu/console"])
            state, gh, api, kc = self.run_build(d, tofu, state=self.store_state())
            self.assertEqual(state["done"], [4, 5, 6, 7, 8, 9])
            # The built box's note for platform-box-users-sync (built_boxes): the only file an order leaves.
            note = json.loads(Path(d, "built", self.BOX + ".json").read_text())
            self.assertEqual(note, {"box": self.BOX, "done": [9], "order": {"account_id": "c7k2mq"},
                                    "gateway_sha": state["gateway_sha"]})
            self.assertEqual(self.store_state()["done"], [4, 5, 6, 7, 8, 9])

    def test_stage_5_finds_the_box_that_another_order_listed(self):
        # Another order's stage 5 ran first at a main that had both boxes.
        listed = [{"name": self.BOX, "account": "c7k2mq"}]
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": []}, listed=listed)
            state, gh, api, kc = self.run_build(d, tofu)
            self.assertEqual(state["done"], [4, 5, 6, 7, 8, 9])
            self.assertNotIn(("tofu/console", "apply"), tofu.calls)

    def test_stage_5_stops_when_the_list_has_no_such_box_and_no_change(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": []}, listed=[{"name": "c0test"}])
            with self.assertRaises(Refused):
                self.run_build(d, tofu)
            self.assertNotIn(("tofu/console", "apply"), tofu.calls)

    def test_stage_5_never_applies_a_plan_that_takes_a_box_away(self):
        gone = {"resource_changes": [change(r.CLAWS_KV, ["update"], None,
                                            {"value": json.dumps([{"name": "b5y0v1", "account": "cqrs00"}])},
                                            {"value": json.dumps([{"name": self.BOX, "account": "c7k2mq"}])})]}
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [gone]})
            with self.assertRaises(Refused):
                self.run_build(d, tofu)
            self.assertNotIn(("tofu/console", "apply"), tofu.calls)
            self.assertEqual(self.console_lock, ["taken", "free"], "a stop frees the console lock")

    def test_every_stage_once_then_the_record_closes(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            ran = []
            state, gh, api, kc = self.run_build(d, tofu, gateway=lambda mode, box, sha: ran.append((mode, box, sha)) or 0)
            self.assertEqual(state["done"], [4, 5, 6, 7, 8, 9])
            self.assertEqual(kc, [("c7k2mq", self.BOX, BUYER)])
            # restore-test runs every apply task, then the restore gate: one role run, not two.
            self.assertEqual(ran, [("restore-test", self.BOX, MERGE)])
            self.assertEqual([c for c in tofu.calls if c[1] == "apply"], [(BOX_STATE, "apply"), ("tofu/console", "apply")])
            self.assertIn(("PATCH", f"/repos/{r.REPO}/issues/901"), gh.calls)
            self.assertEqual(api.reports[-1], (ORDER_A, "built", 9, self.BOX))

    def test_newest_main_never_selects_code_even_when_the_customer_file_is_unchanged(self):
        # Matching data is not an installation receipt for newer code.
        rendered = "id: c7k2mq\n"
        for on_main, want in ((rendered, MERGE), ("id: c7k2mq\nboxes: []\n", MERGE), (None, MERGE)):
            with self.subTest(want=want, on_main=on_main), tempfile.TemporaryDirectory() as d:
                if on_main is not None:
                    os.makedirs(os.path.join(d, NEWEST[:1], r.CUSTOMERS))
                    Path(d, NEWEST[:1], r.CUSTOMERS, "c7k2mq.yaml").write_text(on_main)
                tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
                ran, keys = [], []
                state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                         "rendered": rendered}
                done, gh, api, kc = self.run_build(d, tofu, state=state,
                                                   gateway=lambda mode, box, sha: ran.append(sha) or 0,
                                                   backup=lambda box, sha: keys.append(sha))
                self.assertEqual(done["build_sha"], want)
                self.assertEqual({tree for stack, _, tree in tofu.trees if stack == BOX_STATE}, {os.path.join(d, want[:1])})
                self.assertEqual((ran, keys), ([want], [want]))
                said = [c for c in gh.comments if "builds at" in c]
                self.assertEqual(len(said), 1 if want == NEWEST else 0)

    def test_a_started_stage_4_and_stage_8_both_keep_the_saved_code(self):
        # Neither infrastructure nor role code is selected by newer main.
        for on_main, want in (("id: c7k2mq\n", MERGE), ("id: c7k2mq\nboxes: []\n", MERGE)):
            with self.subTest(want=want), tempfile.TemporaryDirectory() as d:
                os.makedirs(os.path.join(d, NEWEST[:1], r.CUSTOMERS))
                Path(d, NEWEST[:1], r.CUSTOMERS, "c7k2mq.yaml").write_text(on_main)
                tofu = FakeTofu({BOX_STATE: [], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
                ran, keys = [], []
                state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                         "rendered": "id: c7k2mq\n", "done": [4], "customers_plan": []}
                done, gh, api, kc = self.run_build(d, tofu, state=state,
                                                   gateway=lambda mode, box, sha: ran.append(sha) or 0,
                                                   backup=lambda box, sha: keys.append(sha))
                self.assertEqual((done["build_sha"], keys, ran, done["gateway_sha"]), (MERGE, [MERGE], [want], want))
                self.assertEqual(len([c for c in gh.comments if c.startswith("Stage 8 runs at")]), 1 if want == NEWEST else 0)
                self.assertEqual(len([c for c in gh.comments if "builds at" in c]), 0)

    def test_a_plan_with_anything_else_is_never_applied(self):
        extra = [change('module.gateway["c0test"].module.host.linode_instance.gateway', ["update"], "linode_instance")]
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX, extra)], "tofu/console": []})
            with self.assertRaises(Refused):
                self.run_build(d, tofu)
            self.assertNotIn((BOX_STATE, "apply"), tofu.calls)

    def test_a_plan_that_is_not_empty_after_the_apply(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX), box_plan(self.BOX)], "tofu/console": []})
            with self.assertRaises(Refused):
                self.run_build(d, tofu)

    def test_a_replay_goes_on_from_the_last_finished_stage(self):
        with tempfile.TemporaryDirectory() as d:
            state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                     "done": [4], "customers_plan": ["x"], "console_plan": True}
            # Stage 5 was applied but not recorded: its first plan is empty,
            # and the box is in the list.
            tofu = FakeTofu({BOX_STATE: [], "tofu/console": []}, listed=[{"name": self.BOX, "account": "c7k2mq"}])
            done, *_ = self.run_build(d, tofu, state=state)
            self.assertEqual(done["done"], [4, 5, 6, 7, 8, 9])
            self.assertFalse(any(c == (BOX_STATE, "plan") for c in tofu.calls))
            self.assertNotIn(("tofu/console", "apply"), tofu.calls)

    def test_a_replay_checks_any_plan_that_is_not_empty(self):
        # Stage 4 was checked before (flag set), but the plan now holds a
        # change to another box: it is checked again and never applied.
        extra = [change('module.gateway["c0test"].module.host.linode_instance.gateway', ["update"], "linode_instance")]
        with tempfile.TemporaryDirectory() as d:
            state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                     "customers_plan": ["x"]}
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX, extra)], "tofu/console": []})
            with self.assertRaises(Refused):
                self.run_build(d, tofu, state=state)
            self.assertNotIn((BOX_STATE, "apply"), tofu.calls)

    def test_a_failed_restore_test_stops_before_built(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            with self.assertRaises(Refused):
                self.run_build(d, tofu, gateway=lambda mode, box, sha: 1 if mode == "restore-test" else 0)
            saved = self.store_state()
            self.assertEqual(saved["stage"], 8)
            self.assertNotIn(8, saved["done"])

    def test_stage_7_waits_for_an_attended_mint_then_goes_on(self):
        with tempfile.TemporaryDirectory() as d:
            key = os.path.join(d, "{box}-backup.env")
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            backup = lambda box, sha: r.attended_backup_key(box, key)
            with self.assertRaises(r.Wait):
                _, gh, _, _ = self.run_build(d, tofu, backup=backup)
            saved = self.store_state()
            self.assertEqual((saved["stage"], saved["done"]), (7, [4, 5, 6]))
            self.assertTrue(saved["asked_backup_key"])
            # A second tick asks no second time and downloads no source tree;
            # then the operator mints the key.
            with self.assertRaises(r.Wait):
                self.run_build(d, tofu, backup=backup, state=saved)
            self.assertEqual(self.checkouts, [])
            Path(key.format(box=self.BOX)).write_text("")
            state, gh, api, _ = self.run_build(d, tofu, backup=backup, state=self.store_state())
            self.assertEqual(state["done"], [4, 5, 6, 7, 8, 9])
            self.assertEqual(api.reports[-1], (ORDER_A, "built", 9, self.BOX))

    def test_stage_7_with_the_standing_minter_runs_the_fixed_job_with_no_person(self):
        with tempfile.TemporaryDirectory() as d:
            key = os.path.join(d, "{box}-backup.env")
            enabled = os.path.join(d, "backup-minter.enabled")
            ran = []

            def job(argv):
                ran.append(argv)
                Path(key.format(box=argv[2])).write_text("")
                return 0
            backup = lambda box, sha: r.standing_backup_key(box, sha, job, enabled, key)
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            # Off: the attended wait, as before. No job runs.
            with self.assertRaises(r.Wait):
                self.run_build(d, tofu, backup=backup)
            self.assertEqual(ran, [])
            # On: the next tick mints with the fixed job at the order's merge commit, and the build goes on.
            Path(enabled).write_text("platform_backup_minter_enabled\n")
            state, gh, api, _ = self.run_build(d, tofu, backup=backup, state=self.store_state())
            self.assertEqual(ran, [[r.ORDER_SETUP, "backup-key", self.BOX, MERGE]])
            self.assertEqual(state["done"], [4, 5, 6, 7, 8, 9])
            # A key file that is there is the key: no second mint.
            r.standing_backup_key(self.BOX, MERGE, job, enabled, key)
            self.assertEqual(len(ran), 1)

    def test_a_standing_mint_that_fails_or_leaves_no_file_stops_the_order(self):
        with tempfile.TemporaryDirectory() as d:
            key = os.path.join(d, "{box}-backup.env")
            enabled = os.path.join(d, "backup-minter.enabled")
            Path(enabled).write_text("")
            for job, text in ((lambda argv: 3, "exited 3"), (lambda argv: 0, "not there")):
                with self.subTest(text=text), self.assertRaisesRegex(Refused, text):
                    r.standing_backup_key(self.BOX, MERGE, job, enabled, key)

    def test_stage_8_sets_the_router_policy_once_before_the_role_run(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            order_seen, ran = [], []
            gh, api = FakeGitHub(), FakeAPI()
            gh.issues.append({"number": 901, "body": r.record_marker(ORDER_A)})

            @contextlib.contextmanager
            def checkout(sha):
                yield d

            deps = {"api": api, "progress": r.Progress(api, KEY), "gh": gh, "state": d, "checkout": checkout, "tofu": tofu,
                    "keycloak_new_box": lambda *a: None, "backup_key": lambda box, sha: None,
                    "router": lambda box, account, sku, dest: order_seen.append((box, account, sku)) or "policy set",
                    "gateway": lambda mode, box, sha: ran.append(mode) or 0,
                    "slowest": lambda: ["task-time:   83.4s  openclaw-gateway : Install Homebrew, first time only"]}
            state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901}
            done = r.build_box(state, deps)
            self.assertEqual(order_seen, [(self.BOX, "c7k2mq", order()["sku"])])
            self.assertTrue(done["router_noted"])
            self.assertEqual(ran, ["restore-test"])
            # The slowest role tasks go on the record with stage 8.
            stage8 = [c for c in gh.comments if c.startswith("Stage 8: platform-customer-gateway")]
            self.assertEqual(len(stage8), 1)
            self.assertIn("83.4s  openclaw-gateway : Install Homebrew", stage8[0])

    def test_the_mint_ask_names_only_the_box_and_no_value(self):
        ask = r.mint_ask(self.BOX)
        self.assertIn(f"sudo mint-token mint {self.BOX}-gw-backups", ask)
        self.assertIn(f"/etc/arcforge/secrets/customers/{self.BOX}-backup.env", ask)
        self.assertIn("--bucket " + self.BOX + "-gw-backups", ask)
        self.assertIn(f"`1166 order-backup-key-{self.BOX} <full main SHA>`", ask)  # Arc's fixed job (platform-order-setup)

    def test_the_closing_record_gives_the_time_of_each_stage(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            clock = iter([*range(1_800_000_600, 1_800_003_600, 600), 1_800_003_590, 1_800_003_600])
            state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                     "times": {"paid": 1_800_000_000, "1": 1_800_000_060, "3": 1_800_000_300}}
            gh, api = FakeGitHub(), FakeAPI()
            gh.issues.append({"number": 901, "body": r.record_marker(ORDER_A)})

            @contextlib.contextmanager
            def checkout(sha):
                yield d

            deps = {"api": api, "progress": r.Progress(api, KEY), "gh": gh, "state": d, "checkout": checkout, "tofu": tofu, "now": lambda: next(clock),
                    "keycloak_new_box": lambda *a: None, "backup_key": lambda box, sha: None, "gateway": lambda *a: 0}
            api.gateway_check = lambda *_: 1_800_003_580
            done = r.build_box(state, deps)
            self.assertEqual(sorted(done["times"], key=lambda k: (k != "paid", k)), ["paid", "1", "3", "4", "5", "6", "7", "8", "9"])
            lines = r.timing_lines(done["times"])
            self.assertEqual(lines[2], "| 1. Stripe and Keycloak checked | 2027-01-15 08:01:00 UTC | 1.0 |")
            self.assertTrue(lines[-1].startswith("| 9. built |") and lines[-1].endswith("| 60.0 |"))

    def test_plan_files_are_ones_platform_tofu_admits(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            calls = []
            real = tofu.__call__
            tofu_spy = lambda dest, stack, *args, out=False: calls.append((stack, args)) or real(dest, stack, *args, out=out)
            self.run_build(d, tofu_spy)
        PlatformTofuAdmitsOnlyTheRunnersCommands.setUpClass()
        gate = PlatformTofuAdmitsOnlyTheRunnersCommands()
        for stack, args in calls:
            fixed = tuple(a.replace(d, r.STATE) for a in args)
            self.assertTrue(gate.allowed(stack, *fixed), (stack, fixed))


class StopErrorLines(unittest.TestCase):
    """#1459: a failed tofu step says why on the journal, with no secret."""

    TOFU_ERR = (
        "\u2577\n"
        "\u2502 Error: error creating bare metal server: {\"error\":\"Insufficient account limit\",\"status\":400}\n"
        "\u2502 \n"
        "\u2502   with module.team_server[\"c2t2pv\"].vultr_bare_metal_server.gateway,\n"
        "\u2502   on ../modules/gateway/main.tf line 12:\n"
        "\u2502   token = \"abc\"\n"
        "\u2502   password_hash = \"" + "A" * 40 + "\"\n"
        "\u2575\n")

    def test_error_lines_keep_the_diagnostic_and_drop_secretish_lines(self):
        got = r.error_lines("Refreshing state...\n" + self.TOFU_ERR)
        self.assertTrue(got.startswith("Error: error creating bare metal server"))
        self.assertIn("vultr_bare_metal_server.gateway", got)
        self.assertNotIn("token", got)
        self.assertNotIn("A" * 32, got)
        self.assertNotIn("\u2502", got)

    def test_no_error_line_gives_nothing_and_long_output_is_cut(self):
        # No "Error:" line (a platform-tofu refusal): the last lines, still filtered.
        self.assertEqual(r.error_lines("one\ntwo\nplatform-tofu: refused: x\ntoken=abc\n"), "one\ntwo\nplatform-tofu: refused: x")
        got = r.error_lines("Error: x\n" + "\n".join("line %d" % i + "y" * 300 for i in range(40)))
        self.assertLessEqual(len(got.splitlines()), 12)
        self.assertTrue(all(len(line) <= 200 for line in got.splitlines()))

    def test_a_failed_tofu_step_carries_its_error_lines(self):
        import subprocess as sp
        failed = sp.CompletedProcess([], 1, stdout=b"", stderr=self.TOFU_ERR.encode())
        with mock.patch.object(sp, "run", return_value=failed), mock.patch.object(r.sys, "stderr", io.StringIO()) as err, \
                mock.patch.object(r.sys, "stdout", io.StringIO()):
            with self.assertRaises(r.Refused) as caught:
                r.tofu_runner("/bin/false")("/unused", "tofu/customers@box-c2t2pv", "apply", "x.tfplan")
        self.assertEqual(str(caught.exception), "tofu apply in tofu/customers@box-c2t2pv exited 1")
        self.assertIn("Insufficient account limit", caught.exception.detail)
        self.assertIn("Insufficient account limit", err.getvalue(), "the journal still gets the full output")

    def test_a_refusal_on_stdout_is_carried_too(self):
        import subprocess as sp
        failed = sp.CompletedProcess([], 1, stdout=b"platform-tofu: the order runner may not run: tofu apply\n", stderr=b"")
        with mock.patch.object(sp, "run", return_value=failed), mock.patch.object(r.sys, "stderr", io.StringIO()), \
                mock.patch.object(r.sys, "stdout", io.StringIO()) as out:
            with self.assertRaises(r.Refused) as caught:
                r.tofu_runner("/bin/false")("/unused", "tofu/customers@box-c2t2pv", "apply", "x.tfplan")
        self.assertIn("may not run", caught.exception.detail)
        self.assertIn("may not run", out.getvalue())

    ANSIBLE_OUT = (
        "TASK [openclaw-gateway : Show the team worktree plan] ****\n"
        'ok: [c2t2pv] => {"msg": {"action": "refuse"}}\n'
        "TASK [openclaw-gateway : Refuse a disk layout with no reviewed step] ****\n"
        'fatal: [c2t2pv]: FAILED! => {"assertion": "x", "changed": false, "evaluated_to": false, '
        '"msg": "No team worktree filesystem was made: root is not on a raid1 array."}\n'
        "TASK [openclaw-gateway : Write the key] ****\n"
        'fatal: [c2t2pv]: FAILED! => {"censored": "the output has been hidden", "changed": false}\n'
        "TASK [openclaw-gateway : Read the token] ****\n"
        'fatal: [c2t2pv]: FAILED! => {"changed": false, "msg": "bad token AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"}\n'
        "PLAY RECAP ****\nc235hc : ok=40 changed=0 unreachable=0 failed=1\n")

    def test_a_failed_gateway_run_carries_the_failed_task_and_its_message(self):
        got = r.ansible_error_lines(self.ANSIBLE_OUT).splitlines()
        self.assertEqual(got[:2], ["TASK [openclaw-gateway : Refuse a disk layout with no reviewed step]",
                                   "fatal: [c2t2pv]: FAILED! No team worktree filesystem was made: root is not on a raid1 array."])
        self.assertEqual(got[2:4], ["TASK [openclaw-gateway : Write the key]", "fatal: [c2t2pv]: FAILED!"])
        self.assertNotIn("A" * 32, "\n".join(got), "a secret-like message is left out")
        self.assertNotIn("Show the team worktree plan", "\n".join(got), "only failed tasks")
        self.assertEqual(r.ansible_error_lines("platform-customer-gateway: refused: ValueError: x\n"),
                         "platform-customer-gateway: refused: ValueError: x")

    # ansible-core 2.21.5 (versions.yaml), a failed command: the cause is only in stderr_lines.
    COMMAND_OUT = (
        "TASK [openclaw-gateway : Onboard with the managed service, first time only] ****\n"
        "[ERROR]: Task failed: Module failed: The command exited with a non-zero return code.\n"
        'fatal: [prod-gw-c2t2pv-01]: FAILED! => {"changed": true, "cmd": ["openclaw", "onboard"], '
        '"msg": "The command exited with a non-zero return code.", "rc": 1, '
        '"stderr": "x", "stderr_lines": ["one", "two", "", "three", "four", "five", "six", '
        '"Error: gateway service install failed: systemctl --user unavailable", '
        '"auth token AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"], "stdout": "x", "stdout_lines": ["ignored"]}\n'
        "TASK [openclaw-gateway : Read the version] ****\n"
        'fatal: [prod-gw-c2t2pv-01]: FAILED! => {"msg": "The command exited with a non-zero return code.", '
        '"rc": 1, "stderr": "", "stderr_lines": [], "stdout_lines": ["only stdout"]}\n'
        "PLAY RECAP ****\n")

    def test_a_failed_command_carries_the_tail_of_its_output(self):
        got = r.ansible_error_lines(self.COMMAND_OUT).splitlines()
        self.assertEqual(got[:2], ["TASK [openclaw-gateway : Onboard with the managed service, first time only]",
                                   "fatal: [prod-gw-c2t2pv-01]: FAILED! The command exited with a non-zero return code."])
        self.assertEqual(got[2:7], ["  three", "  four", "  five", "  six",
                                    "  Error: gateway service install failed: systemctl --user unavailable"],
                         "the last six non-empty stderr lines, less the secret-like one")
        self.assertNotIn("A" * 32, "\n".join(got))
        self.assertNotIn("ignored", "\n".join(got), "stdout only when stderr is empty")
        self.assertEqual(got[-1], "  only stdout")

    def test_a_failed_handler_is_named_not_the_last_task(self):
        out = ("TASK [openclaw-gateway : The restore gate passed] ****\n"
               "ok: [prod-gw-c2t2pv-01] => {\"msg\": \"Restore gate: ok\"}\n"
               "RUNNING HANDLER [openclaw-gateway : Restart ssh.socket] ****\n"
               'fatal: [prod-gw-c2t2pv-01]: FAILED! => {"changed": false, '
               '"msg": "Unable to start service ssh.socket: Job failed."}\n')
        self.assertEqual(r.ansible_error_lines(out).splitlines(),
                         ["RUNNING HANDLER [openclaw-gateway : Restart ssh.socket]",
                          "fatal: [prod-gw-c2t2pv-01]: FAILED! Unable to start service ssh.socket: Job failed."])

    def test_trial_pipe_excludes_lease_from_environment_and_arguments(self):
        handoff = dict(pin=dict(candidate=MAIN), access=dict(client_secret="only-in-pipe"))
        args = [r.GATEWAY_JOB,"restore-test","cmanat",MAIN]
        env = {"PLATFORM_TARGET2_SCOPE":"b"*64}
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0,stdout=b"",stderr=b"")) as run:
            self.assertEqual(r.gateway_run(args,env,"restore-test",handoff=handoff),0)
            sent = run.call_args.kwargs
            self.assertNotIn("only-in-pipe",str((run.call_args.args,sent["env"])))
            self.assertEqual(json.loads(sent["input"])["lease"],handoff)
            self.assertRaises(Refused,r.gateway_run,args,env,"apply",handoff=handoff)
            run.assert_called_once()

    def test_a_failed_gateway_run_stops_with_its_lines_and_the_journal_keeps_all(self):
        import subprocess as sp
        failed = sp.CompletedProcess([], 2, stdout=self.ANSIBLE_OUT.encode(), stderr=b"")
        with mock.patch.object(sp, "run", return_value=failed), mock.patch.object(r.sys, "stderr", io.StringIO()), \
                mock.patch.object(r.sys, "stdout", io.StringIO()) as out:
            with self.assertRaises(r.Refused) as caught:
                r.gateway_run(["/bin/false"], {}, "apply")
        self.assertEqual(str(caught.exception), "platform-customer-gateway apply exited 2")
        self.assertIn("root is not on a raid1 array", caught.exception.detail)
        self.assertIn("PLAY RECAP", out.getvalue())
        with mock.patch.object(sp, "run", return_value=sp.CompletedProcess([], 0, stdout=b"ok\n", stderr=b"")), \
                mock.patch.object(r.sys, "stdout", io.StringIO()), mock.patch.object(r.sys, "stderr", io.StringIO()):
            self.assertEqual(r.gateway_run(["/bin/true"], {}, "apply"), 0)


class StaffClaim(unittest.TestCase):
    def test_signature_expiry_takeover_and_unsigned_fallback(self):
        import base64
        import io
        import shutil
        import subprocess

        ssh_keygen = shutil.which("ssh-keygen")
        self.assertIsNotNone(ssh_keygen)
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(r, "STAFF_CLAIM_SSH_KEYGEN", ssh_keygen):
            root = Path(temp)

            def signed(runner, generation, key):
                claim = dict(audience="prod-forge-gateway", runner=runner, grant_id=ORDER_B, box="b11111",
                             source="a" * 40, changes_sha256="b" * 64, generation=generation,
                             not_before=100, expires=200)
                path = root / runner
                body = json.dumps(claim).encode()
                path.write_bytes(body)
                subprocess.run([ssh_keygen, "-Y", "sign", "-f", str(key), "-n", r.STAFF_CLAIM_NAMESPACE, str(path)],
                               check=True, capture_output=True)
                signature = path.with_suffix(".sig").read_bytes()
                envelope = json.dumps({field: base64.b64encode(value).decode()
                                       for field, value in (("body", body), ("signature", signature))}).encode()
                return r.read_staff_claim(io.BytesIO(envelope))

            a, b = root / "key-a", root / "key-b"
            for key in (a, b):
                subprocess.run([ssh_keygen, "-q", "-t", "ed25519", "-N", "", "-f", str(key)],
                               check=True, capture_output=True)
            old, new = signed("worker-a", 1, a), signed("worker-b", 2, b)
            pinned_key = lambda key: " ".join(key.with_suffix(".pub").read_text().split()[:2])
            with mock.patch.object(r, "staff_claim_record", return_value={
                    "claim": old[0], "public_key": pinned_key(a)}) as record:
                with r.staff_claim_guard(root, ORDER_B, old, now=lambda: 150):
                    pass
                with self.assertRaisesRegex(r.Refused, "expired|superseded"):
                    with r.staff_claim_guard(root, ORDER_B, old, now=lambda: 200):
                        self.fail("an expired runner entered the effect boundary")
                with self.assertRaisesRegex(r.Refused, "signed handoff"):
                    with r.staff_claim_guard(root, ORDER_B, None):
                        self.fail("the unsigned gateway timer entered the claimed slot")
                record.return_value = {"claim": new[0], "public_key": pinned_key(b)}
                with self.assertRaisesRegex(r.Refused, "superseded"):
                    with r.staff_claim_guard(root, ORDER_B, old, now=lambda: 150):
                        self.fail("a superseded runner entered the effect boundary")
                with self.assertRaisesRegex(r.Refused, "signature refused"):
                    with r.staff_claim_guard(root, ORDER_B, (new[0], new[1], old[2]), now=lambda: 150):
                        self.fail("the old runner signed for the replacement")
                now = iter((199, 200))
                with self.assertRaisesRegex(r.Refused, "expired during verification"):
                    with r.staff_claim_guard(root, ORDER_B, new, now=lambda: next(now)):
                        self.fail("a claim expired while signature verification ran")
                with r.staff_claim_guard(root, ORDER_B, new, now=lambda: 150):
                    pass


class FixedGrant(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.account = "c7k2mq"
        self.box = "b11111"
        self.g = dict(id=ORDER_B, account=self.account, recipient=BUYER, active=True,
                      starts=1, expires=3, slots={self.box: "Client", "b22222": "Two"},
                      plan="g6-standard-2", deploy=123, monthly_usd_cents=2000)
        self.paid = r.emit(self.account, {self.account: {"agent_name": "Paid", "order": ORDER_A}})
        self.ledger = tmp.name + "/ledger"
        self.sku = "g6-standard-2"
        self.writes = []
        self.deps = dict(reviewed=lambda _: self.g.copy(), owner=lambda _: BUYER,
                         clock=lambda: 2, inventory=lambda _: (self.paid, set()),
                         ledger=self.ledger, prepare=self.prepare, apply=self.write)

    def prepare(self, account, box, rendered):
        p = box_plan(box)
        p["resource_changes"][0]["change"]["after"] = {"type": self.sku}
        return p, 2000, box

    def write(self, handle):
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.ledger)) as db:
            self.assertEqual(db.execute("select box,cents,done from reservations").fetchall(),
                             [(handle, 2000, 0)])
        self.writes.append(handle)

    def provision(self, box=None):
        return r.provision_grant(ORDER_B, box or self.box, **self.deps)

    def test_gateway_refuses_a_grant_assigned_to_an_independent_writer(self):
        root = Path(self.ledger).parent
        grant = self.g | {"staff_request": True, "slots": {self.box: "Client"}}
        path = f"config/fixed-grants/{ORDER_B}.json"
        installed, main = root / "installed", root / "main"
        for tree in (installed, main):
            (tree / path).parent.mkdir(parents=True)
        sha = "a" * 40

        def gh(method, request):
            self.assertEqual((method, request), ("GET", f"/repos/{r.REPO}/contents/{path}?ref={sha}"))
            return {"encoding": "base64", "content": base64.b64encode((main / path).read_bytes()).decode()}

        deps = dict(main=lambda: sha, halt=root / "HALT", gh=gh, tofu=mock.Mock())
        for signed_claim in (None, object()):
            grant["runner_handoff"] = signed_claim is not None
            for installed_grant, main_grant, reason in (
                    (grant, grant | {"write_owner": "runner-takeover-canary"}, "assigned outside the gateway"),
                    (grant | {"write_owner": "runner-takeover-canary"}, grant, "assigned outside the gateway"),
                    (grant, grant | {"write_owner": ""}, "assigned outside the gateway"),
                    (grant, grant | {"write_owner": None}, "assigned outside the gateway"),
                    (grant, grant | {"monthly_usd_cents": 1500}, "installed grant differs from reviewed main"),
                    (grant, None, "missing or invalid reviewed grant")):
                with self.subTest(main=main_grant, signed=signed_claim is not None):
                    (installed / path).write_text(json.dumps(installed_grant))
                    (main / path).write_text(json.dumps(main_grant))
                    with self.assertRaisesRegex(Refused, reason):
                        r.run_fixed_grant(dict(grant_id=ORDER_B, box=self.box), installed, sha, deps,
                                          signed_claim=signed_claim)
        deps["tofu"].assert_not_called()

    def test_split_grant_requires_stable_code_main_and_separate_inventory_main(self):
        root = Path(self.ledger).parent
        path = f"config/fixed-grants/{ORDER_B}.json"
        (root / path).parent.mkdir(parents=True)
        (root / path).write_text(json.dumps(self.g))
        req = dict(grant_id=ORDER_B, box=self.box)
        deps = dict(main=lambda: MAIN, halt=root / "HALT", gh=mock.Mock(), tofu=mock.Mock())
        with mock.patch.object(r, "DATA", "arcforgelabs/synthetic-data"):
            deps["code_main"] = mock.Mock(side_effect=[HEAD, MERGE])
            with self.assertRaisesRegex(Refused, "main moved"):
                r.run_fixed_grant(req, root, MAIN, deps, installed_code=INSTALLED_SHA)
            deps["gh"].assert_not_called()
            deps["code_main"] = lambda: HEAD
            deps["gh"].return_value = dict(encoding="base64", content=base64.b64encode(b"{}").decode())
            with self.assertRaisesRegex(Refused, "installed grant differs"):
                r.run_fixed_grant(req, root, MAIN, deps, installed_code=INSTALLED_SHA)
            deps["gh"].assert_called_once_with("GET", f"/repos/{r.REPO}/contents/{path}?ref={HEAD}")
            deps["tofu"].assert_not_called()

    def test_split_grant_pins_installed_source_for_setup_and_inventory_for_gateway(self):
        root = Path(self.ledger).parent
        path = f"config/fixed-grants/{ORDER_B}.json"
        (root / path).parent.mkdir(parents=True)
        (root / path).write_text(json.dumps(self.g))
        req = dict(grant_id=ORDER_B, box=self.box)

        def gh(method, request):
            if request == f"/repos/{r.REPO}/contents/{path}?ref={HEAD}":
                return dict(encoding="base64", content=base64.b64encode((root / path).read_bytes()).decode())
            self.assertEqual(request, f"/repos/{r.TRACKER}/issues/123")
            return dict(state="open", labels=[dict(name="deploy")], body=f"<!-- fixed-grant:{ORDER_B} -->")

        def run(services, dest, data, **kwargs):
            self.assertEqual(data, MAIN)
            self.assertEqual(services["grant"]["source_sha"], INSTALLED_SHA)
            services["grant"]["setup"][3]()
            services["grant"]["setup"][5]()
            return 0

        deps = dict(main=lambda: MAIN, code_main=lambda: HEAD, halt=root / "HALT", gh=gh,
                    state=str(root), backup_key=mock.Mock(), gateway=mock.Mock(return_value=0))
        with (mock.patch.object(r, "DATA", "arcforgelabs/synthetic-data"),
              mock.patch.object(r, "staff_claim_record", return_value=None),
              mock.patch.object(r, "tick", side_effect=run)):
            with self.assertRaisesRegex(Refused, "installed code commit"):
                r.run_fixed_grant(req, root, MAIN, deps)
            r.run_fixed_grant(req, root, MAIN, deps, installed_code=INSTALLED_SHA)
        deps["backup_key"].assert_called_once_with(self.box, INSTALLED_SHA)
        deps["gateway"].assert_called_once_with("restore-test", self.box, INSTALLED_SHA, MAIN)

    def test_console_grant_check_uses_the_commit_that_supplies_plan_data(self):
        root = Path(self.ledger).parent
        path = f"config/fixed-grants/{ORDER_B}.json"
        (root / path).parent.mkdir(parents=True)
        grant = self.g | {"staff_request": True, "slots": {self.box: "Client"}}
        (root / path).write_text(json.dumps(grant))
        source, console_data = "a" * 40, "b" * 40

        def gh(method, request):
            if request == f"/repos/{r.REPO}/contents/{path}?ref={source}":
                selected = grant
            elif request == f"/repos/{r.REPO}/contents/{path}?ref={console_data}":
                selected = grant | {"write_owner": "runner-takeover-canary"}
            else:
                return dict(state="open", labels=[dict(name="deploy")],
                            body=f"<!-- fixed-grant:{ORDER_B} -->")
            return {"encoding": "base64", "content": base64.b64encode(json.dumps(selected).encode()).decode()}

        def register(deps, *_args, **_kwargs):
            deps["grant"]["setup"][1]()

        deps = dict(main=lambda: source, halt=root / "HALT", state=str(root), gh=gh,
                    console_lock=contextlib.nullcontext)
        with mock.patch.object(r, "tick", side_effect=register), \
                mock.patch.object(r, "console_tree", return_value=contextlib.nullcontext(
                    (root, "c" * 40, console_data))), mock.patch.object(r, "list_box") as listed:
            with self.assertRaisesRegex(Refused, "grant changed at console plan data commit"):
                r.run_fixed_grant(dict(grant_id=ORDER_B, box=self.box), root, source, deps)
            listed.assert_not_called()

    def staff_cloud_plan(self):
        plan = cloud_plan(self.box)
        resources = plan["resource_changes"]
        resources[0]["change"]["after"] = dict(plan="vx1-g-2c-8g-120s", region="syd", backups="disabled")
        resources[2]["change"]["after"] = dict(region="syd", size_gb=40, block_type="high_perf")
        return plan

    def test_grant_build_is_pinned_to_staff_and_default(self):
        for staff, sku in [(False, "vx1-g-2c-8g-120s"), (True, "vx1-m-2c-16g-120s")]:
            with self.assertRaises(Refused):
                r.grant_entry(ORDER_B, self.box, dict(self.g, staff_request=staff, plan=sku))
        grant = dict(self.g, staff_request=True, plan="vx1-g-2c-8g-120s")
        with mock.patch.object(r, "default_plan", return_value="vx1-m-2c-16g-120s"), self.assertRaises(Refused):
            r.grant_entry(ORDER_B, self.box, grant)
        for override in [dict(build="team-server"), dict(build="team-cloud", plan="vx1-m-2c-16g-120s")]:
            entry = dict(agent_name="Client", grant=ORDER_B, **override)
            with self.assertRaises(Refused):
                r.parse(r.emit(self.account, {self.box: entry}), self.account)

    def test_staff_cloud_rejects_drift_before_admission(self):
        self.g.update(staff_request=True, slots={self.box: "Client"}, plan="vx1-g-2c-8g-120s")
        admit = mock.Mock()
        for index, fields in [(0, dict(plan="vx1-m-2c-16g-120s")), (0, dict(region="mel")),
                              (0, dict(backups="enabled")), (2, dict(size_gb=100)),
                              (2, dict(region="mel")), (2, dict(block_type="storage_opt")),
                              (1, "missing"), (2, "duplicate"), (0, "other box")]:
            with self.subTest(fields=fields):
                plan = self.staff_cloud_plan()
                resources = plan["resource_changes"]
                if fields == "missing":
                    resources.pop(index)
                elif fields == "duplicate":
                    resources.append(resources[index])
                elif fields == "other box":
                    resources[index]["address"] = resources[index]["address"].replace(self.box, "b22222")
                else:
                    resources[index]["change"]["after"].update(fields)
                self.deps["prepare"] = lambda *_: (plan, 2000, self.box)
                with self.assertRaises(Refused):
                    r.provision_grant(ORDER_B, self.box, **self.deps, admit=admit, source_sha="sha")
        admit.assert_not_called()
        self.assertEqual(self.writes, [])

    def test_production_caller_applies_only_the_reviewed_quote(self):
        self.exercise_production_caller(cloud=False)

    def test_production_caller_applies_only_the_reviewed_cloud_quote(self):
        self.exercise_production_caller(cloud=True)

    def test_staff_cloud_as_first_computer(self):
        self.exercise_production_caller(cloud=True, first=True)

    def test_first_grant_requires_a_cloud_slot_and_survives_removal(self):
        paid = dict(agent_name="First", order=ORDER_A, build="team-cloud")
        grant = dict(agent_name="First", grant=ORDER_B)
        for entry in (paid, grant):
            with self.assertRaises(Refused):
                r.parse(r.emit(self.account, {self.box: entry}), self.account)
        removed = {self.box: dict(grant=ORDER_B, removal=ORDER_A, build="team-cloud")}
        self.assertEqual(r.parse_removed(r.emit(self.account, {}, removed=removed), self.account), removed)

    def test_database_preview(self):
        self.exercise_production_caller(cloud=True, first=True, database=True)

    def test_staff_openbao_identity_never_falls_back(self):
        with mock.patch.object(r, "load_module") as module:
            keys = module.return_value.keys
            for data in (None, {}, {"RUNNER_CLIENT_ID": "only"}):
                keys.return_value = data
                with self.assertRaisesRegex(Refused, "OpenBao"):
                    r.staff_database_api()
            keys.return_value = {"RUNNER_CLIENT_ID": "one", "RUNNER_CLIENT_SECRET": "two"}
            api = r.staff_database_api()
            keys.assert_called_with("plan", "staff-runner", "RUNNER_CLIENT_ID|RUNNER_CLIENT_SECRET")
            api.call = mock.Mock()
            api.staff_build(ORDER_B, self.account)
            self.assertEqual(api.call.call_args.args[:2], ("GET", f"{api.base}/api/runner/staff-preview/{ORDER_B}"))
            self.assertEqual(api.call.call_args.args[2]["X-Staff-Build-Account"], self.account)

    def test_private_preview_output(self):
        run = mock.Mock(return_value=subprocess.CompletedProcess([], 1, b"private", b"private"))
        journal = io.StringIO()
        with contextlib.redirect_stdout(journal), contextlib.redirect_stderr(journal), self.assertRaises(Refused):
            r.tofu_runner(job_run=run)("tree", r.box_state(self.box), "plan", staff_preview=True)
        self.assertEqual(journal.getvalue(), "")
        self.assertEqual(run.call_args.kwargs["env"]["PLATFORM_TOFU_PROFILE"], "staff-db-preview")

    def exercise_production_caller(self, cloud, first=False, database=False):
        import hashlib
        import contextlib
        root = Path(self.ledger).parent
        folder = root / "config/fixed-grants"
        folder.mkdir(parents=True)
        customers = root / "customers"
        customers.mkdir()
        boxes = {} if first else r.parse(self.paid, self.account)
        boxes[self.box] = dict(grant=ORDER_B, agent_name="Client")
        if cloud:
            self.g["plan"] = "vx1-g-2c-8g-120s"
            boxes[self.box]["build"] = "team-cloud"
        (customers / (self.account + ".yaml")).write_text(r.emit(self.account, boxes))
        plan = self.staff_cloud_plan() if cloud else self.prepare(self.account, self.box, "")[0]
        quote = dict(changes_sha256="wrong", monthly_usd_cents=2000)
        self.g.update(quotes={self.box: quote}, staff_request=True)
        tofu = mock.Mock()
        locked = []
        @contextlib.contextmanager
        def console_lock():
            locked.append(True)
            try:
                yield
            finally:
                locked.pop()
        def checkout(sha):
            self.assertTrue(locked)
            self.assertEqual(sha, "latest")
            return contextlib.nullcontext(root)
        issue = mock.Mock(return_value=dict(
            state="open", labels=[dict(name="deploy")], body=f"<!-- fixed-grant:{ORDER_B} -->"))

        def gh(method, path, *args):
            if path.startswith(f"/repos/{r.REPO}/contents/config/fixed-grants/"):
                self.assertIn(path.rsplit("?ref=", 1)[-1], {"sha", "latest"})
                return {"encoding": "base64", "content": base64.b64encode(
                    (folder / (ORDER_B + ".json")).read_bytes()).decode()}
            return issue(method, path, *args)

        deps = dict(main=lambda: "latest" if locked else "sha", halt=root / "HALT", state=str(root),
                    owner=lambda a, u: u == BUYER, gh=gh,
                    tofu=tofu, checkout=checkout,
                    console_lock=console_lock, keycloak_new_box=mock.Mock(),
                    backup_key=mock.Mock(), gateway=mock.Mock(return_value=0))
        staff_api = mock.Mock()
        deps["staff_api"] = lambda: staff_api
        deps["bind_staff"] = mock.Mock(side_effect=lambda: self.assertTrue(
            (customers / (self.account + ".yaml")).is_file()))
        second = self.g["slots"].pop("b22222")
        def run(tree=root, code=INSTALLED_SHA if first else None):
            (folder / (ORDER_B + ".json")).write_text(json.dumps(self.g))
            return r.run_fixed_grant(dict(grant_id=ORDER_B, box=self.box), tree, "sha", deps, staff_code=code)
        mark_installed(root)
        (root / r.FORMS).parent.mkdir(parents=True)
        (root / r.FORMS).touch()
        if first:
            self.g.update(preview_only=True, quotes={})
            customer_file = customers / (self.account + ".yaml")
            active_inventory = customer_file.read_text()
            with mock.patch.object(r.time, "time", return_value=2), mock.patch.object(
                    r, "saved_plan", return_value=("preview", plan)) as preview:
                with self.assertRaisesRegex(Refused, "installed Staff"):
                    run(code=None)
                if database:
                    identity = [ORDER_B, self.account, BUYER, "Client", self.box]
                    digest = hashlib.sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()
                    self.g.pop("slots")
                    self.g.pop("recipient")
                    self.g.update(database_request=True, box_id=self.box, request_sha256=digest)
                    with self.assertRaisesRegex(Refused, "inactive"):
                        run()
                    self.g["active"] = False
                    row = dict(id=ORDER_B, account=self.account, recipient=BUYER, agent_name="Client", box_id=None)
                    with mock.patch.object(r, "staff_database_api", return_value=staff_api):
                        for change in (dict(id=ORDER_A), dict(account="c11111"), dict(recipient=ORDER_A),
                                       dict(agent_name="Other"), dict(box_id="b22222"), dict(extra=True)):
                            staff_api.staff_build.return_value = dict(row, **change)
                            with self.assertRaises(Refused):
                                run()
                        staff_api.staff_build.return_value = row
                        self.assertEqual(run(), 1)
                        self.assertEqual(customer_file.read_text(), active_inventory)
                        customer_file.unlink()
                        tofu.assert_not_called()
                        self.assertEqual(run(), 0)
                        deps["bind_staff"].assert_called_once_with()
                        self.assertTrue(tofu.call_args.kwargs["staff_preview"])
                        self.assertEqual(customer_file.stat().st_mode & 0o777, 0o600)
                        self.assertFalse(r.parse(customer_file.read_text(), self.account)[self.box]["console_listed"])
                        staff_api.report_staff_box.assert_not_called()
                        deps["gateway"].assert_not_called()
                    return
                self.assertEqual(run(), 1)  # Active grants cannot preview.
                self.g["active"] = False
                self.assertEqual(run(), 1)  # Public inventory cannot be used for previews.
                boxes[self.box]["console_listed"] = False
                customer_file.write_text(r.emit(self.account, boxes))
                self.g["quotes"] = {self.box: quote}
                self.assertEqual(run(), 1)
                self.g["quotes"] = {}
                preview.assert_not_called()
                scratch = root / f"preview-{ORDER_B}-{self.box}.tfplan"
                scratch.write_text("private")
                self.assertEqual(run(), 0)
                self.assertFalse(scratch.exists())
                self.assertEqual(run(), 0)
                preview.assert_called_once()
                self.assertFalse(any("apply" in c.args for c in tofu.call_args_list))
                staff_api.report_staff_box.assert_not_called()
                deps["keycloak_new_box"].assert_not_called()
                deps["gateway"].assert_not_called()
                receipts = [c.args[2]["body"] for c in issue.call_args_list if c.args[0] == "POST"]
                self.assertEqual(len(receipts), 1)
                self.assertIn(r.grant_digest(plan), receipts[0])
                self.assertIn("1 vultr_instance", receipts[0])
                self.assertNotIn(BUYER, receipts[0])
                self.assertNotIn("resource_changes", receipts[0])
                self.g.update(active=True, preview_only=False, quotes={self.box: quote})
                self.assertEqual(run(), 1)  # Hidden inventory cannot activate.
                customer_file.write_text(active_inventory)
        with mock.patch.object(r.time, "time", return_value=2), \
                mock.patch.object(r, "list_box") as listed, mock.patch.object(r, "saved_plan",
                    side_effect=[("one", plan), ("unbound", plan), ("revoked", plan), ("two", plan), Refused("verification unavailable")]) as saved:
            # Multiple slots stop before the plan. A bad quote never binds.
            self.g["slots"]["b22222"] = second
            with self.assertRaisesRegex(Refused, "exactly one box"):
                run()
            del self.g["slots"]["b22222"]
            self.assertEqual(run(), 1)
            staff_api.report_staff_box.assert_not_called()
            quote["changes_sha256"] = hashlib.sha256(json.dumps(plan["resource_changes"],
                    sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            staff_api.report_staff_box.side_effect = Refused("request does not match")
            self.assertEqual(run(), 1)
            self.assertFalse(any("apply" in c.args for c in tofu.call_args_list))
            staff_api.report_staff_box.side_effect = None
            # The Deploy closes after plan creation. A fresh request must
            # still be able to reserve the slot once approval is restored.
            approval = issue.return_value
            issue.side_effect = [approval, approval, approval, dict(approval, state="closed")]
            self.assertEqual(run(), 1)
            issue.side_effect = None
            deps["backup_key"].side_effect = [Refused("mint unavailable"), None]
            self.assertEqual(run(), 1)
            # The host apply succeeded, but verification failed. The retry
            # gets a clean source checkout and the same durable ledger.
            import shutil
            fresh = root / "retry"
            for name in ("config", "customers", "scripts"):
                shutil.copytree(root / name, fresh / name)
            mark_installed(fresh)
            def verified_plan(_, tree, stack, name, state):
                self.assertEqual(tree, fresh)
                self.assertEqual(tofu.call_args.args,
                                 (fresh, stack, "init", "-input=false", "-lockfile=readonly", "-no-color"))
                return "after", {"resource_changes": []}
            saved.side_effect = verified_plan
            self.assertEqual(run(fresh), 1)  # backup key unavailable
            self.assertEqual(run(), 0)
            self.assertEqual(run(), 0)
            listed.assert_called_once()
            if first:
                deps["gateway"].assert_any_call("apply", self.box, INSTALLED_SHA, "sha")
                deps["gateway"].assert_any_call("restore-test", self.box, INSTALLED_SHA, "sha")
            self.assertEqual(staff_api.report_staff_box.call_args.args,
                             (ORDER_B, self.account, BUYER, "Client", self.box, "ready"))
            self.assertEqual([call.args[-1] for call in tofu.call_args_list if "apply" in call.args], ["two"])
            deps["keycloak_new_box"].assert_called_once_with(self.account, self.box, BUYER)
            # Model the ledger after a killed writer: retry reports attention,
            # but cannot repeat a provider write or declare the box ready.
            import sqlite3
            with sqlite3.connect(root / "grant-reservations.sqlite") as ledger:
                ledger.execute("UPDATE reservations SET done=0 WHERE box=?", (self.box,))
            staff_api.report_staff_box.reset_mock()
            self.assertEqual(run(), 1)
            staff_api.report_staff_box.assert_called_once_with(
                ORDER_B, self.account, BUYER, "Client", self.box, "needs_attention")
            staff_api.report_staff_box.side_effect = TimeoutError("simulated console timeout")
            with mock.patch("builtins.print") as logged:
                self.assertEqual(run(), 1)
                self.assertTrue(any("unresolved provider outcome" in c.args[0] for c in logged.call_args_list))
            self.assertEqual([call.args[-1] for call in tofu.call_args_list if "apply" in call.args], ["two"])

    def test_planning_does_not_lock_other_slots_or_allow_same_slot_planner(self):
        import sqlite3
        def prepare(account, box, rendered):
            with sqlite3.connect(self.ledger, timeout=0) as db:
                db.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(Refused, "busy"):
                self.provision()
            return self.prepare(account, box, rendered)
        self.deps["prepare"] = prepare
        self.provision()
        self.assertEqual(self.writes, [self.box])

    def test_staff_effect_is_durable_before_apply_and_grant_cannot_move(self):
        import sqlite3
        from contextlib import closing
        self.g.update(staff_request=True, slots={self.box: "Client"}, monthly_usd_cents=4000)
        self.deps.update(source_sha="a" * 40, admit=lambda: None)
        original_apply = self.deps["apply"]

        def inspect_and_lose_reply(handle):
            original_apply(handle)
            with closing(sqlite3.connect(self.ledger)) as db:
                effect = db.execute(
                    """SELECT grant_id,box,effect_id,source_sha,changes_sha256,state_scope,host_address
                       FROM staff_grant_effects""").fetchone()
            self.assertEqual(effect[:2], (ORDER_B, self.box))
            self.assertRegex(effect[2], r"^[a-f0-9]{64}$")
            self.assertEqual(effect[3], "a" * 40)
            self.assertRegex(effect[4], r"^[a-f0-9]{64}$")
            self.assertEqual(effect[5], r.box_state(self.box))
            self.assertEqual(effect[6], f'module.gateway["{self.box}"].module.host.linode_instance.gateway')
            raise TimeoutError("provider reply lost")

        self.deps["apply"] = inspect_and_lose_reply
        with self.assertRaises(TimeoutError):
            self.provision()
        with self.assertRaises(r.UncertainGrant):
            self.provision()
        self.g["slots"] = {"b22222": "Client"}
        with self.assertRaisesRegex(Refused, "already has a provider effect"):
            self.provision("b22222")
        self.assertEqual(self.writes, [self.box])

    def test_older_staff_reservation_still_blocks_a_new_slot(self):
        import sqlite3
        from contextlib import closing
        self.g.update(staff_request=True, slots={self.box: "Client"}, monthly_usd_cents=4000)
        with closing(sqlite3.connect(self.ledger)) as db:
            db.execute("""CREATE TABLE reservations (
                box TEXT PRIMARY KEY, grant_id TEXT NOT NULL, binding TEXT NOT NULL,
                cents INTEGER NOT NULL, done INTEGER NOT NULL)""")
            db.execute("INSERT INTO reservations VALUES(?,?,?,?,0)",
                       (self.box, ORDER_B, json.dumps(self.g, sort_keys=True), 2000))
            db.commit()
        self.g["slots"] = {"b22222": "Client"}
        self.deps.update(source_sha="a" * 40, admit=lambda: None)
        with self.assertRaisesRegex(Refused, "already reserved for another slot"):
            self.provision("b22222")
        del self.g["staff_request"]
        self.deps["admit"] = None
        with self.assertRaisesRegex(Refused, "already reserved for another slot"):
            self.provision("b22222")
        self.assertEqual(self.writes, [])

    def test_claim_refusal_after_reservation_never_calls_provider(self):
        entered = 0

        @contextlib.contextmanager
        def guard():
            nonlocal entered
            entered += 1
            if entered > 1:
                raise Refused("runner claim expired")
            yield

        self.deps["effect_guard"] = guard
        with self.assertRaisesRegex(Refused, "expired"):
            self.provision()
        with self.assertRaises(r.UncertainGrant):
            self.provision()
        self.assertEqual(self.writes, [])

    def test_replay_budget_and_retirement(self):
        mixed = self.provision()
        self.assertEqual(self.provision(), mixed)
        with self.assertRaises(Refused):
            self.provision("b22222")
        billing = load("billing", FILES / "platform-billing-watch")
        boxes = r.parse(mixed, self.account)
        self.assertEqual(boxes.pop(self.box)["grant"], ORDER_B)
        retired = r.emit(self.account, boxes)
        self.assertEqual(retired, self.paid)
        for text in (mixed, retired):
            self.assertEqual(billing.runner_boxes([(self.account, text)], r.parse),
                             [(self.account, self.account, ORDER_A)])
        self.assertEqual(self.writes, [self.box])

    def test_concurrent_and_ambiguous(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        started, resume = Event(), Event()
        def timeout(handle):
            self.write(handle)
            started.set()
            self.assertTrue(resume.wait(5))
            raise TimeoutError()
        self.deps["apply"] = timeout
        with ThreadPoolExecutor() as pool:
            first = pool.submit(self.provision)
            self.assertTrue(started.wait(5))
            try:
                with self.assertRaises(Refused):
                    self.provision()
            finally:
                resume.set()
            with self.assertRaises(TimeoutError):
                first.result()
        with self.assertRaises(Refused):
            self.provision()
        self.assertEqual(self.writes, [self.box])

    def test_worker_tick_dispatches_only_explicit_offline_grants(self):
        deps = {"grant": self.deps}
        req = dict(grant_id=ORDER_B, box=self.box)
        def run(request):
            return r.tick(deps, None, "synthetic-reviewed-base", grant_request=request)

        with mock.patch.object(r, "https", side_effect=AssertionError("unexpected network")), \
                mock.patch.object(r, "stripe_reader", side_effect=AssertionError("unexpected Stripe")):
            for invalid in ({}, dict(req, paid=True), dict(req, box="b33333"),
                            dict(req, grant_id=ORDER_A)):
                self.assertEqual(run(invalid), 1)
            self.assertEqual(self.writes, [])
            self.assertEqual(run(req), 0)
            self.assertEqual(run(req), 0)
            self.assertEqual(self.writes, [self.box])

    def test_worker_tick_holds_timeout_across_calls(self):
        def ambiguous(handle):
            self.write(handle)
            raise TimeoutError()
        self.deps["apply"] = ambiguous
        req = dict(grant_id=ORDER_B, box=self.box)
        def run():
            return r.tick({"grant": self.deps}, None, "synthetic-reviewed-base", grant_request=req)
        with self.assertRaises(TimeoutError):
            run()
        self.assertEqual(run(), 1)
        self.assertEqual(self.writes, [self.box])

    def test_denials(self):
        for key, value in (("owner", lambda _: ORDER_A), ("clock", lambda: 3),
                           ("reviewed", lambda _: None)):
            with mock.patch.dict(self.deps, {key: value}), self.assertRaises(Refused):
                self.provision()
        with self.assertRaises(Refused):
            self.provision("b33333")
        self.sku = "g6-standard-4"
        with self.assertRaises(Refused):
            self.provision()
        self.assertEqual(self.writes, [])


CUT = "e" * 40      # the promoted cut (platform_order_cut)
LIVE = "f" * 40     # the last commit applied to tofu/console
LATER_CUT = "a" * 40


class PromotedCut(unittest.TestCase):
    """docs/releasing.md, Order builds: one promoted cut per order, the data
    from its merge commit, and stage 5 at the live console code."""
    BOX = "bx4k9t"

    def run_build(self, d, tofu, state=None, cut=CUT, live=LIVE, live_after=None, main=NEWEST, candidate=None, prepaid=None, missing_promoted=False):
        gh, api = FakeGitHub(), FakeAPI()
        state = state or {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                          "rendered": valid_customer()}
        self.checkouts, self.ran, self.keys = [], [], []
        reads = {"n": 0}

        @contextlib.contextmanager
        def checkout(sha, data=None):
            self.checkouts.append((sha, data))
            tree = os.path.join(d, sha[:1] + (data or "")[:1])
            if not os.path.isdir(tree):
                checkout_tree(tree)
            yield tree

        def applied():
            reads["n"] += 1
            return live if reads["n"] == 1 or live_after is None else live_after

        deps = {"api": api, "progress": r.Progress(api, KEY), "gh": gh, "state": d, "checkout": checkout, "tofu": tofu,
                "keycloak_new_box": lambda *a: None, "backup_key": lambda box, sha: self.keys.append(sha),
                "gateway": lambda mode, box, sha, data=None, **kw: (
                    setattr(self, "trial_source", kw.get("target2_checkout"))
                    or self.ran.append((mode, sha, data)) or 0),
                "main": lambda: main, "console_lock": contextlib.nullcontext,
                "cut": lambda: cut, "console_applied": applied}
        if candidate:
            api.rows = [row()]
            invoice = {"status": "paid", "livemode": False, "total": 4500, "amount_paid": 4500}
            deps.update(Tick().deps(d, api, stripe=lambda path: subscription(livemode=False, latest_invoice=invoice), gh=gh))
            deps["candidate"] = candidate
            api.rows = [row(sandbox=True)]
            if prepaid:
                api.rows[0].pop("subscription_id")
                api.rows[0]["funding"] = "prepaid"
                deps["prepaid_trial"] = prepaid
                deps["router"] = lambda *args: self.fail("prepaid order used the shared router")
            deps["stripe"] = lambda path: self.fail("sandbox read reached live Stripe")
            deps["sandbox_reader"] = lambda path: subscription(id=SUB, livemode=False, latest_invoice=invoice)
            intake = d
            if missing_promoted:
                intake = mock.Mock(side_effect=r.Wait("missing promoted installation"))
                deps["cut"] = intake
                deps["configured_cut"] = lambda: CUT
                deps["candidate_root"] = mock.Mock(return_value=d)
            self.assertEqual(r.tick(deps, intake, MAIN), 0)
            if missing_promoted:
                intake.assert_not_called()
                deps["candidate_root"].assert_called_once_with(LATER_CUT)
            self.assertEqual(api.reports[-1], (ORDER_A, "built", 9, self.BOX))
            return r.load_state(deps, ORDER_A), gh
        return r.build_box(state, deps), gh

    def test_sandbox_route_requires_matching_progress_before_delete(self):
        sub = subscription(id=SUB, livemode=False)
        state = {"order": order(livemode=False), "test_candidate": LATER_CUT, "test_subscription": SUB,
                 "box": "c7k2mq", "cut": LATER_CUT, "done": [9]}
        deps = {"candidate": lambda o: LATER_CUT, "progress": mock.Mock(), "stripe": mock.Mock(),
                "sandbox_reader": mock.Mock(return_value=sub)}
        deps["progress"].load.return_value = state
        ask = removal_row(sandbox=True, sku="personal", subscription_id=SUB)
        for override in ({"subscription_id": "sub_other12345"}, {"box_id": "b4x9tz"}, {"sandbox": False}):
            with self.assertRaises(r.Refused):
                r.order_provider({**ask, **override}, deps, removing=True)
        deps["sandbox_reader"].assert_not_called()
        read, chosen = r.order_provider(ask, deps, removing=True)
        self.assertEqual(chosen, LATER_CUT)
        self.assertEqual(read("/v1/subscriptions/" + SUB), sub)
        sub["livemode"] = True
        with self.assertRaises(r.Refused):
            read("/v1/subscriptions/" + SUB)
        deps["candidate"] = lambda o: None
        with self.assertRaises(r.Refused):
            r.order_provider(ask, deps)
        deps["stripe"].assert_not_called()

    def test_prepaid_uses_one_hold_through_restore_and_never_reads_a_subscription(self):
        with tempfile.TemporaryDirectory() as d:
            checkout(d, files={"c7k2mq.yaml": r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_B}})})
            Path(d, r.TEST_ACCOUNTS).write_text(json.dumps(["c7k2mq"]))
            trial = mock.Mock()
            trial.catalogue_root.return_value = d
            trial.reserve_or_read.side_effect = lambda binding, box: {
                "binding": binding, "box": box, "paid": True, "livemode": False, "hold": ORDER_B,
                "reserved": True, "cleanup_armed": True, "watching": True, "expires": int(time.time()) + 120}
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            result, _ = self.run_build(d, tofu, candidate=lambda o: LATER_CUT, prepaid=trial)
            self.assertEqual(result["trial_hold"], ORDER_B)
            self.assertEqual(trial.private_route.call_args_list,
                             [mock.call(ORDER_B, self.BOX, phase) for phase in ("prepared", "installed")])
            self.assertNotIn("test_subscription", result)
            self.assertEqual(result["cut"], LATER_CUT)
            self.assertEqual([c.args[1] for c in trial.reserve_or_read.call_args_list], [None, self.BOX, self.BOX])
            self.assertEqual(self.trial_source, os.path.join(d, LATER_CUT[:1] + MERGE[:1]))
            self.assertEqual(self.ran, [("restore-test", LATER_CUT, MERGE)])

    def test_prepaid_rejects_nonstandard_saved_machine_before_apply(self):
        state = {"order": order(livemode=False), "box": self.BOX, "build": "team-cloud",
                 "merge": MERGE, "record": 901, "trial_hold": ORDER_B, "cut": LATER_CUT,
                 "test_candidate": LATER_CUT}
        with tempfile.TemporaryDirectory() as d:
            deps = {"api": FakeAPI(), "gh": FakeGitHub(), "state": d, "prepaid_trial": mock.Mock(),
                    "candidate": lambda o: LATER_CUT, "cut": lambda: LATER_CUT}
            self.assertRaises(Refused, r.build_box, state, deps)
            deps["prepaid_trial"].reserve_or_read.assert_not_called()

    def test_prepaid_refuses_unbound_unfunded_or_uncapped_orders(self):
        pending = row(funding="prepaid", sandbox=True)
        del pending["subscription_id"]
        trial = mock.Mock()
        deps = {"candidate": lambda o: LATER_CUT, "owner": OWNER}
        def verify(ask):
            return r.prepaid_order(ask, deps, CATALOGUE, {"c7k2mq"})
        self.assertRaises(Refused, verify, pending)
        deps["prepaid_trial"] = trial
        for bad in ({"sandbox": False}, {"subscription_id": SUB}, {"buyer_uid": OWNER_UID}):
            self.assertRaises(Refused, verify, {**pending, **bad})
        self.assertRaises(Refused, verify, {**pending, "agent_name": ""})
        self.assertRaises(Refused, r.prepaid_order, pending, deps, CATALOGUE, set())
        self.assertRaises(Refused, r.prepaid_order, pending, deps, {"personal": {"build": "team-cloud"}}, {"c7k2mq"})
        trial.reserve_or_read.assert_not_called()
        for bad in ({"binding": {}}, {"box": "c7k2mq"}, {"reserved": False}, {"expires": 1}, {"paid": 1},
                    {"livemode": True}, {"cleanup_armed": False}, {"watching": False}, {"hold": None}):
            trial.reserve_or_read.side_effect = lambda binding, box: {
                "binding": binding, "box": box, "paid": True, "livemode": False, "hold": ORDER_B,
                "reserved": True, "cleanup_armed": True, "watching": True, "expires": int(time.time()) + 120, **bad}
            self.assertRaises(Refused, verify, pending)

    def test_one_non_live_order_uses_verified_candidate_through_restore(self):
        with tempfile.TemporaryDirectory() as d:
            checkout(d, files={"c7k2mq.yaml": r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_B}})})
            Path(d, r.TEST_ACCOUNTS).write_text(json.dumps(["c7k2mq"]))
            path = Path(d, "binding")
            path.write_text(f"{ORDER_A} c7k2mq {LATER_CUT}\n")
            path.chmod(0o600)
            approved = mock.Mock()
            approved.trusted.side_effect = os.lstat
            approved.selected.return_value = MAIN
            approved.snapshot.return_value = d
            with mock.patch.object(r, "ORDER_CANDIDATE", path):
                def select(row):
                    return r.test_order_cut(row, approved)

                self.assertIsNone(select(order()))
                self.assertIsNone(select(order(livemode=False, order_id=ORDER_B)))
                approved.snapshot.assert_not_called()
                tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
                result, gh = self.run_build(d, tofu, candidate=select, missing_promoted=True)
                self.assertEqual(approved.snapshot.call_args_list, [mock.call(LATER_CUT), mock.call(MAIN)] * 3)
                self.assertEqual(result["test_subscription"], SUB)
                self.assertEqual(result["cut"], LATER_CUT)
                self.assertIn((LATER_CUT, MERGE), self.checkouts)
                self.assertEqual(self.ran, [("restore-test", LATER_CUT, MERGE)])
                self.assertIn(9, result["done"])
                self.assertTrue(any("Stage 9" in text and "test candidate" in text for text in gh.comments))

    def test_only_a_bound_sandbox_subscription_can_open_candidate_intake(self):
        ordinary = mock.Mock(side_effect=r.Wait("uninstalled promotion"))
        open_candidate = mock.Mock(return_value="private")
        deps = dict(candidate=mock.Mock(return_value=LATER_CUT), candidate_root=open_candidate,
                    configured_cut=mock.Mock(return_value=CUT))
        for item in (row(), row(sandbox=False), row(sandbox=1), row(sandbox=True, funding="prepaid")):
            self.assertRaises(r.Wait, r.order_input, item, ordinary, deps)
        deps["candidate"].assert_not_called()
        for configured in (None, LATER_CUT):
            deps["configured_cut"].return_value = configured
            self.assertRaises(r.Wait, r.order_input, row(sandbox=True), ordinary, deps)
        deps["configured_cut"].return_value = CUT
        deps["candidate"].return_value = None
        self.assertRaises(r.Wait, r.order_input, row(sandbox=True), ordinary, deps)
        open_candidate.assert_not_called()
        self.assertEqual(ordinary.call_count, 4)

    def test_missing_invalid_and_unapproved_test_order_binding(self):
        approved = mock.Mock()
        approved.trusted.side_effect = os.lstat
        with tempfile.TemporaryDirectory() as d, mock.patch.object(r, "load_catalogue") as catalogue:
            path = Path(d, "binding")
            with mock.patch.object(r, "ORDER_CANDIDATE", path):
                def select():
                    return r.test_order_cut(order(livemode=False), approved)

                self.assertIsNone(select())
                path.write_text(f"{ORDER_A} c7k2mq main\n")
                path.chmod(0o600)
                self.assertRaises(r.Wait, select)
                path.write_text(f"{ORDER_A} c9zzzz {LATER_CUT}\n")
                self.assertRaises(Refused, select)
                path.write_text(f"{ORDER_A} c7k2mq {LATER_CUT}\n")
                catalogue.return_value = ({}, set(), {})
                self.assertRaises(Refused, select)
                approved.snapshot.assert_called_once_with(LATER_CUT)
                catalogue.return_value = ({}, {"c7k2mq"}, {})
                approved.snapshot.side_effect = ValueError
                self.assertRaises(r.Wait, select)
                approved.trusted.side_effect = ValueError
                self.assertRaises(r.Wait, select)

    def test_test_pin_never_switches_on_retry_or_resume(self):
        for stopped in (False, True):
            state = {"order": order(livemode=False), "test_candidate": LATER_CUT, "cut": LATER_CUT, "stopped": stopped}
            deps = {"candidate": lambda row: None, "cut": lambda: CUT}
            with self.assertRaises(r.Wait):
                r.repin(state, deps, lambda: None)
            deps["candidate"] = lambda row: LATER_CUT
            r.repin(state, deps, lambda: None)
            self.assertEqual(state["cut"], LATER_CUT)
            self.assertNotIn("stopped", state)

    def test_every_stage_runs_the_cut_with_the_data_of_the_merge_commit(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            state, gh = self.run_build(d, tofu)
            self.assertEqual((state["cut"], state["build_sha"], state["gateway_sha"]), (CUT, CUT, CUT))
            self.assertIn((CUT, MERGE), self.checkouts)
            self.assertEqual(self.keys, [CUT])
            self.assertEqual(self.ran, [("restore-test", CUT, MERGE)])
            self.assertTrue(any("promoted cut" in c and CUT in c for c in gh.comments))
            self.assertTrue(any(f"data `{r.DATA}@{MERGE}`" in c for c in gh.comments))

    def test_a_newer_main_never_moves_a_pinned_order(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            state, gh = self.run_build(d, tofu, main="9" * 40)
            self.assertEqual({sha for mode, sha, data in self.ran}, {CUT})
            self.assertFalse([c for c in gh.comments if c.startswith("Stage 8 runs at") or "builds at" in c])

    def test_stage_5_plans_the_live_console_code_with_the_newest_customer_files(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            state, gh = self.run_build(d, tofu)
            self.assertIn((LIVE, NEWEST), self.checkouts)
            self.assertEqual({tree for stack, _, tree in tofu.trees if stack == "tofu/console"},
                             {os.path.join(d, LIVE[:1] + NEWEST[:1])})
            self.assertTrue(any(f"live code {LIVE} with the customer files of {NEWEST}" in c for c in gh.comments))

    def grafana_build(self, d, tofu, grafana_after=None, **kw):
        reads = {"n": 0}

        def grafana():
            reads["n"] += 1
            return LIVE if reads["n"] == 1 or grafana_after is None else grafana_after

        real = r.build_box
        with mock.patch.object(r, "build_box", lambda state, deps: real(state, {**deps, "grafana_applied": grafana,
                                                                                  "grafana_lock": contextlib.nullcontext})):
            return self.run_build(d, tofu, **kw)

    def token_plan(self):
        return {"resource_changes": [change(r.token_address(self.BOX), ["create"])]}

    def test_stage_8_makes_the_box_push_token_at_the_live_grafana_code_before_the_role_run(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")],
                             "tofu/grafana": [self.token_plan()]})
            state, gh = self.grafana_build(d, tofu)
            self.assertTrue(state["push_token"])
            self.assertIn(("tofu/grafana", "apply"), tofu.calls)
            self.assertEqual({tree for stack, _, tree in tofu.trees if stack == "tofu/grafana"},
                             {os.path.join(d, LIVE[:1] + NEWEST[:1])})
            self.assertTrue(any(f"push token `{r.token_address(self.BOX)}` made" in c for c in gh.comments))
            # The token comes before the role run.
            token = [i for i, c in enumerate(gh.comments) if "push token" in c]
            role = [i for i, c in enumerate(gh.comments) if c.startswith("Stage 8: platform-customer-gateway restore-test")]
            self.assertEqual(len(token), 1)
            self.assertEqual(len(role), 1)
            self.assertLess(token[0], role[0])

    def test_stage_8_waits_when_grafana_is_applied_during_its_plan(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")],
                             "tofu/grafana": [self.token_plan()]})
            with self.assertRaises(r.Wait):
                self.grafana_build(d, tofu, grafana_after="1" * 40)
            self.assertNotIn(("tofu/grafana", "apply"), tofu.calls)
            self.assertEqual(self.ran, [])

    def test_stage_8_stops_on_a_grafana_plan_that_changes_more(self):
        with tempfile.TemporaryDirectory() as d:
            more = self.token_plan()
            more["resource_changes"].append(change("grafana_cloud_access_policy.alloy_push", ["update"]))
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")],
                             "tofu/grafana": [more]})
            with self.assertRaises(Refused):
                self.grafana_build(d, tofu)
            self.assertNotIn(("tofu/grafana", "apply"), tofu.calls)
            self.assertEqual(self.ran, [])

    def test_the_grafana_floor_is_the_file_platform_tofu_writes(self):
        self.assertEqual(os.path.dirname(r.GRAFANA_APPLIED), os.path.dirname(r.CONSOLE_APPLIED))
        self.assertEqual(os.path.basename(r.GRAFANA_APPLIED), "grafana")

    def test_stage_5_waits_with_no_applied_console_commit(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            with self.assertRaises(r.Wait):
                self.run_build(d, tofu, live=None)
            self.assertFalse([c for c in tofu.calls if c[0] == "tofu/console"])

    def test_stage_5_waits_when_the_console_is_applied_during_its_plan(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            with self.assertRaises(r.Wait):
                self.run_build(d, tofu, live_after="1" * 40)
            self.assertNotIn(("tofu/console", "apply"), tofu.calls)

    def test_stage_5_waits_while_the_live_code_does_not_accept_main_customer_files(self):
        with tempfile.TemporaryDirectory() as d:
            tree = os.path.join(d, LIVE[:1] + NEWEST[:1])
            checkout_tree(tree)
            Path(tree, r.CUSTOMERS, "c9zzzz.yaml").write_text("form: 99\nid: c9zzzz\n")
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            with self.assertRaises(r.Wait):
                self.run_build(d, tofu)
            self.assertNotIn(("tofu/console", "apply"), tofu.calls)

    def test_no_installed_cut_waits_before_any_plan_or_gateway_run(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            with self.assertRaisesRegex(r.Wait, "no successfully installed order cut"):
                self.run_build(d, tofu, cut=None)
            self.assertEqual(tofu.calls, [])
            self.assertEqual(self.ran, [])
            self.assertEqual(self.checkouts, [])

    def test_an_order_that_began_before_any_cut_initially_selects_the_installed_cut(self):
        # Finished stage 4, or began it (its plan answer is saved) and stopped.
        for done_before in ([4], []):
            with self.subTest(done=done_before), tempfile.TemporaryDirectory() as d:
                tofu = FakeTofu({BOX_STATE: [], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
                state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                         "done": done_before, "customers_plan": [], "build_sha": MERGE}
                done, gh = self.run_build(d, tofu, state=state)
                self.assertEqual(done["cut"], CUT)
                self.assertEqual(self.ran, [("restore-test", CUT, MERGE)])

    def test_a_resumed_order_takes_the_cut_of_that_time_and_a_running_one_does_not(self):
        for stopped, want in ((True, LATER_CUT), (False, CUT)):
            with self.subTest(stopped=stopped), tempfile.TemporaryDirectory() as d:
                tofu = FakeTofu({BOX_STATE: [], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
                state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                         "rendered": valid_customer(), "done": [4], "customers_plan": [],
                         "cut": CUT, "build_sha": CUT}
                if stopped:
                    state["stopped"] = True
                done, gh = self.run_build(d, tofu, state=state, cut=LATER_CUT)
                self.assertEqual((done["cut"], done["gateway_sha"]), (want, want))
                self.assertNotIn("stopped", done)
                self.assertEqual(len([c for c in gh.comments if f"was `{CUT}`" in c]), 1 if stopped else 0)


def checkout_tree(tree):
    os.makedirs(os.path.join(tree, r.CUSTOMERS))
    Path(tree, r.CUSTOMERS, "c7k2mq.yaml").write_text(valid_customer())
    mark_installed(tree)
    Path(tree, "scripts/customers").mkdir(parents=True)
    Path(tree, r.FORMS).write_text((REPO / r.FORMS).read_text())


class CommitFiles(unittest.TestCase):
    def test_read_commit_takes_one_full_commit_in_a_plain_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "cut")
            self.assertIsNone(r.read_commit(path))
            Path(path).write_text(CUT + "\n")
            self.assertEqual(r.read_commit(path), CUT)
            Path(path).write_text("main\n")
            self.assertIsNone(r.read_commit(path))
            os.remove(path)
            os.symlink(os.path.join(d, "other"), path)
            Path(d, "other").write_text(CUT)
            self.assertIsNone(r.read_commit(path))

    def test_overlay_puts_only_the_data_customer_files_in_the_code_tree(self):
        with tempfile.TemporaryDirectory() as d:
            code, data = os.path.join(d, "code"), os.path.join(d, "data")
            os.makedirs(os.path.join(code, r.CUSTOMERS))
            os.makedirs(os.path.join(data, r.CUSTOMERS))
            Path(code, r.CUSTOMERS, "old.yaml").write_text("old")
            Path(data, r.CUSTOMERS, "c7k2mq.yaml").write_text("new")
            r.overlay_customers(code, data)
            self.assertEqual(os.listdir(os.path.join(code, r.CUSTOMERS)), ["c7k2mq.yaml"])
            os.symlink("/etc/passwd", os.path.join(data, r.CUSTOMERS, "x.yaml"))
            with self.assertRaises(Refused):
                r.overlay_customers(code, data)


class CutPointer(unittest.TestCase):
    def test_the_role_writes_the_file_the_runner_reads_and_the_default_is_empty(self):
        tasks = (FILES.parent / "tasks" / "order-runner.yml").read_text()
        self.assertIn(f"dest: {r.ORDER_CUT}", tasks)
        self.assertIn(f"path: {r.ORDER_CUT}", tasks)
        self.assertIn("platform_order_cut is match('^[0-9a-f]{40}$')", tasks)
        self.assertIn('\nplatform_order_cut: ""\n', (FILES.parent / "defaults" / "main.yml").read_text())

    def test_the_console_floor_is_the_file_platform_tofu_writes(self):
        tofu = (FILES / "platform-tofu").read_text()
        self.assertIn("APPLIED_DIR=" + os.path.dirname(r.CONSOLE_APPLIED) + "\n", tofu)




# ---- Box delete (platform#819) ----------------------------------------------

REMOVAL = "44444444-4444-4444-8444-444444444444"
OWNER_UID = "55555555-5555-4555-8555-555555555555"
MAIN = "a" * 40


def team_file(boxes=None, removed=None):
    return r.emit("c7k2mq", boxes if boxes is not None else
                  {"c7k2mq": {"agent_name": "Acme", "order": ORDER_A, "build": "team-cloud"},
                   "b4x9tz": {"agent_name": "Sales", "order": ORDER_B}}, removed=removed)


def removal_row(**kw):
    row = {"removal_id": REMOVAL, "account_id": "c7k2mq", "box_id": "c7k2mq", "order_id": ORDER_A,
           "sku": "team", "subscription_id": "sub_12345678", "requested_by": OWNER_UID,
           "requested_at": 1, "state": "requested", "stage": 0}
    row.update(kw)
    return row


def delete_plan(box="c7k2mq", module="team_cloud", bucket=True, extra=(), identity="original"):
    p = f'module.{module}["{box}"].'
    found = [
        {**change(p + "vultr_instance.gateway", ["delete"], "vultr_instance",
                  {"id": identity, "label": f"prod-gw-{box}-01"}), "mode": "managed"},
        change(p + "vultr_block_storage.worktrees", ["delete"], "vultr_block_storage"),
        change(p + "module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway", ["delete"],
               "cloudflare_zero_trust_tunnel_cloudflared"),
    ]
    if bucket:
        found.append(change(p + "module.edge.cloudflare_r2_bucket.backups", ["delete"], "cloudflare_r2_bucket"))
    return {"resource_changes": found + list(extra)}


class RemovedBoxesInTheFile(unittest.TestCase):
    def test_a_retired_order_cannot_allocate_a_new_box_or_resume_saved_work(self):
        retired, _ = r.render_removal(team_file(), "c7k2mq", "c7k2mq", ORDER_A, REMOVAL)
        with self.assertRaisesRegex(Refused, "removed"):
            r.render_file(order(order_id=ORDER_A), retired, set(), lambda: "zzzzz")
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root, files={"c7k2mq.yaml": retired})
            deps = ToMerge().deps(state, FakeGitHub(), FakeAPI())
            r.save_state(deps, ORDER_A, {"box": "c7k2mq", "merge": MERGE})
            with self.assertRaisesRegex(Refused, "saved build"):
                r.to_merge(row(), root, MAIN, deps)

    def test_a_file_with_no_removed_box_is_byte_for_byte_as_before(self):
        text = team_file()
        self.assertNotIn("removed:", text)
        self.assertEqual(r.parse_full(text, "c7k2mq")[1], {})

    def test_render_moves_the_box_to_removed_and_reads_back(self):
        text, changed = r.render_removal(team_file(), "c7k2mq", "c7k2mq", ORDER_A, REMOVAL)
        self.assertTrue(changed)
        boxes, removed = r.parse_full(text, "c7k2mq")
        self.assertEqual(list(boxes), ["b4x9tz"])
        self.assertEqual(removed, {"c7k2mq": {"order": ORDER_A, "removal": REMOVAL, "build": "team-cloud"}})
        # The ID stays in use: no later order gets it again.
        with tempfile.TemporaryDirectory() as d:
            Path(d, "c7k2mq.yaml").write_text(text)
            self.assertIn("c7k2mq", r.used_box_ids(d))
        # Again: no change.
        self.assertEqual(r.render_removal(text, "c7k2mq", "c7k2mq", ORDER_A, REMOVAL), (text, False))

    def test_the_last_box_leaves_an_empty_boxes_map(self):
        one = team_file({"c7k2mq": {"agent_name": "Acme", "order": ORDER_A}})
        text, _ = r.render_removal(one, "c7k2mq", "c7k2mq", ORDER_A, REMOVAL)
        self.assertIn("boxes: {}\nremoved:\n", text)
        self.assertEqual(r.parse_full(text, "c7k2mq"), ({}, {"c7k2mq": {"order": ORDER_A, "removal": REMOVAL}}))

    def test_a_new_order_keeps_the_removed_boxes(self):
        text, _ = r.render_removal(team_file(), "c7k2mq", "c7k2mq", ORDER_A, REMOVAL)
        new = "66666666-6666-4666-8666-666666666666"
        box, rendered, made = r.render_file(order(order_id=new), text, {"c7k2mq", "b4x9tz"}, lambda: "zzzzz")
        self.assertTrue(made)
        self.assertEqual(box, "bzzzzz")
        self.assertIn("c7k2mq", r.parse_full(rendered, "c7k2mq")[1])

    def test_refuses_another_order_or_another_ask(self):
        with self.assertRaises(Refused):
            r.render_removal(team_file(), "c7k2mq", "c7k2mq", ORDER_B, REMOVAL)
        text, _ = r.render_removal(team_file(), "c7k2mq", "c7k2mq", ORDER_A, REMOVAL)
        with self.assertRaises(Refused):
            r.render_removal(text, "c7k2mq", "c7k2mq", ORDER_A, "77777777-7777-4777-8777-777777777777")


class ArchiveLifecycle(unittest.TestCase):
    ACCOUNT = "c7k2mq"
    BOX = ACCOUNT
    LABEL = "prod-gw-c7k2mq-01"
    OLD = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    NEW = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
    POINT = "20261117T060000Z-a1b2c3d4.tar.gz"
    DIGEST = "a" * 64

    def row(self, state):
        return {"id": ORDER_B, "order_id": ORDER_A, "account_id": self.ACCOUNT, "box_id": self.BOX,
                "requested_by": BUYER, "restore_requested_by": BUYER, "state": state,
                "backup_key": self.POINT, "backup_sha256": self.DIGEST, "source_server_id": self.OLD}

    def host_change(self, op):
        instance = {"id": self.OLD, "label": self.LABEL, "hostname": self.LABEL}
        return {**change(f'module.team_server["{self.BOX}"].vultr_bare_metal_server.gateway[0]', [op],
                         "vultr_bare_metal_server", instance if op == "delete" else {},
                         instance if op == "create" else None), "mode": "managed"}

    def test_only_the_original_server_can_be_deleted(self):
        row = self.host_change("delete")
        plan = {"resource_changes": [row]}
        self.assertEqual(r.archive_host_plan(plan, self.BOX, self.ACCOUNT, self.LABEL, "delete", self.OLD),
                         (self.OLD, True))
        for forbidden in (
            {"resource_changes": [row, change("module.edge.backups", ["delete"])]},
            {"resource_changes": [{**row, "address": 'module.team_server["b12345"].vultr_bare_metal_server.gateway[0]'}]},
            {"resource_changes": [row], "resource_drift": [{"address": row["address"]}]},
        ):
            with self.subTest(forbidden=forbidden), self.assertRaises(Refused):
                r.archive_host_plan(forbidden, self.BOX, self.ACCOUNT, self.LABEL, "delete", self.OLD)
        with self.assertRaises(Refused):
            r.archive_host_plan(plan, self.BOX, self.ACCOUNT, self.LABEL, "delete", self.NEW)

    def test_archive_round_trip_keeps_other_settings_in_the_customer_file(self):
        forms = load("archive_fixture_forms", REPO / r.FORMS)
        existing = valid_customer() + f'    order: "{ORDER_A}"\n    build: team-server\n    # retained\n    bitwarden: true\n'
        archived, _ = r.archive_customer(existing, forms, self.row("verified"), archive=True)
        self.assertIn('    # retained\n    bitwarden: true\n', archived)
        restored, _ = r.archive_customer(archived, forms, self.row("restoring"), archive=False)
        self.assertEqual(restored, existing + f'    restore_generation: "{ORDER_B}"\n')
        self.assertEqual(r.archive_customer(restored, forms, self.row("restoring"), archive=False)[0], restored)

    def test_a_rejected_receipt_never_reaches_compute_apply(self):
        row = self.row("verified")
        tofu = mock.Mock(return_value='{"resource_changes": []}')
        before = mock.Mock(side_effect=Refused("the recovery point differs"))
        with (mock.patch.object(r, "archive_cut_plan", return_value=("stack", "plan", self.OLD, True)),
              mock.patch.object(r, "archive_plan_offer"),
              mock.patch.object(r, "wait_for_archive_approval")):
            with self.assertRaisesRegex(Refused, "recovery point"):
                r.archive_apply({"tofu": tofu, "state": "/state"}, "checkout", row, self.LABEL,
                                "delete", self.OLD, INSTALLED_SHA, before_apply=before)
        tofu.assert_not_called()

    def test_archive_receipt_requires_worktree_knowledge_and_lossless_proof(self):
        namespace = f"archive-{ORDER_B}"
        evidence = {"result": "ok", "inspection": "storage", "namespace": namespace,
                    "source_server_id": self.OLD, "point": self.POINT, "sha256": self.DIGEST,
                    "knowledge_stores": 1, "worktree_entries": 1,
                    "lossless": {"conversations": 1, "messages": 3, "summaries": 0, "files": 1}}
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "receipt.json"
            with mock.patch.object(r, "ARCHIVE_RECEIPTS", str(path)):
                path.write_text(json.dumps(evidence))
                self.assertEqual(r.read_archive_receipt(self.BOX, namespace, self.OLD),
                                 (self.POINT, self.DIGEST))
                for missing in ("worktree_entries", "knowledge_stores", "lossless"):
                    with self.subTest(missing=missing), self.assertRaises(Refused):
                        path.write_text(json.dumps({key: value for key, value in evidence.items() if key != missing}))
                        r.read_archive_receipt(self.BOX, namespace, self.OLD)

    def test_archive_cancellation_during_backup_recheck_prevents_compute_apply(self):
        row = self.row("verified")
        tofu = mock.Mock()
        api = mock.Mock(archives=mock.Mock(return_value=[row]))
        before = mock.Mock(side_effect=lambda: setattr(api.archives, "return_value", [dict(row, cancel_by=BUYER)]))
        with (mock.patch.object(r, "archive_cut_plan", return_value=("stack", "plan", self.OLD, True)),
              mock.patch.object(r, "archive_plan_offer"),
              mock.patch.object(r, "wait_for_archive_approval")):
            with self.assertRaisesRegex(r.Wait, "Archive request changed"):
                r.archive_apply({"tofu": tofu, "api": api, "state": "/state"}, "checkout",
                                row, self.LABEL, "delete", self.OLD, INSTALLED_SHA, before_apply=before)
        before.assert_called_once_with()
        tofu.assert_not_called()

    def test_archive_capture_resolves_the_retained_reader_from_the_job_checkout(self):
        existing = valid_customer() + f'    order: "{ORDER_A}"\n    build: team-server\n'
        with tempfile.TemporaryDirectory() as dest:
            mark_installed(dest)
            candidate = Path(dest, r.FORMS)
            candidate.parent.mkdir(parents=True)
            candidate.write_text('raise AssertionError("executed customer job copy")\n')
            deps = {
                "owner": mock.Mock(return_value=True),
                "archive_source": mock.Mock(return_value=INSTALLED_SHA),
                "checkout": mock.Mock(return_value=contextlib.nullcontext(dest)),
                "archive_ready": mock.Mock(),
                "archive_gateway": mock.Mock(),
                "gh": mock.Mock(),
                "api": mock.Mock(),
            }
            with (mock.patch.object(r, "blob_at", return_value=existing.encode()),
                  mock.patch.object(r, "archive_journal", return_value=123),
                  mock.patch.object(r, "archive_cut_plan", return_value=("stack", "plan", self.OLD, False)),
                  mock.patch.object(r, "read_archive_receipt", return_value=(self.POINT, self.DIGEST)),
                  mock.patch.object(r, "comment")):
                with tempfile.TemporaryDirectory() as state, mock.patch.object(r, "STATE", state):
                    with self.assertRaisesRegex(Refused, "independent"):
                        r.archive_step(self.row("requested"), deps, INSTALLED_SHA)
                    deps["archive_gateway"].assert_not_called()
                    self.recovery_evidence(state)
                    r.archive_step(self.row("requested"), deps, INSTALLED_SHA)
            deps["archive_gateway"].assert_called_once_with(
                "archive-capture", self.BOX, INSTALLED_SHA, INSTALLED_SHA, f"archive-{ORDER_B}")
            deps["api"].report_archive.assert_called_once_with(
                ORDER_B, "requested", "verified", point=self.POINT, sha256=self.DIGEST, source_server_id=self.OLD)

    def test_archive_stop_names_the_stage_without_exception_details(self):
        requested = self.row("requested")
        existing = valid_customer() + f'    order: "{ORDER_A}"\n    build: team-server\n'
        api = mock.Mock(latch=None, archives=mock.Mock(return_value=[requested]))
        log = io.StringIO()
        with tempfile.TemporaryDirectory() as dest:
            mark_installed(dest)
            deps = {
                "owner": mock.Mock(return_value=True),
                "archive_source": mock.Mock(return_value=INSTALLED_SHA),
                "checkout": mock.Mock(return_value=contextlib.nullcontext(dest)),
                "archive_ready": mock.Mock(),
                "archive_gateway": mock.Mock(),
                "archive_role_waiting": mock.Mock(return_value=False),
                "lease": mock.Mock(return_value=8),
                "release": mock.Mock(),
                "gh": mock.Mock(),
                "api": api,
            }
            with (mock.patch.object(r, "archive_halted", return_value=False),
                  mock.patch.object(r, "blob_at", return_value=existing.encode()),
                  mock.patch.object(r, "archive_journal", return_value=123),
                  mock.patch.object(r, "archive_cut_plan", side_effect=RuntimeError("private fixture detail")),
                  contextlib.redirect_stderr(log)):
                self.assertEqual(r.archive_tick(deps, INSTALLED_SHA), 1)
        self.assertIn(f"archive {ORDER_B} stopped: [source-plan] RuntimeError", log.getvalue())
        self.assertNotIn("private fixture detail", log.getvalue())
        api.report_archive.assert_called_once_with(ORDER_B, "requested", "blocked", retry_at=None)
        deps["archive_gateway"].assert_not_called()
        deps["release"].assert_called_once_with(8)

    def test_pending_operator_approval_is_a_wait_with_no_compute_write(self):
        tofu = mock.Mock(return_value='{"resource_changes": []}')
        with (tempfile.TemporaryDirectory() as state,
              mock.patch.object(r, "archive_cut_plan", return_value=("stack", "plan", self.OLD, True)),
              mock.patch.object(r, "archive_plan_offer", return_value=contextlib.nullcontext({"expires": 600})),
              mock.patch.object(r, "read_archive_approval", return_value=None)):
            deps = {"tofu": tofu, "state": state, "clock": mock.Mock(return_value=601),
                    "sleep": mock.Mock(), "archive_role_waiting": mock.Mock(return_value=False)}
            with self.assertRaisesRegex(r.Wait, "approval window ended"):
                r.archive_apply(deps, "checkout", self.row("verified"),
                                self.LABEL, "delete", self.OLD, INSTALLED_SHA)
        tofu.assert_not_called()

    def test_a_waiting_role_run_releases_the_review(self):
        import fcntl

        with tempfile.TemporaryDirectory() as locks:
            deps = {"state": "/state", "clock": mock.Mock(), "sleep": mock.Mock(),
                    "archive_role_waiting": lambda: r.archive_role_waiting(locks)}
            self.assertFalse(r.archive_role_waiting(locks))
            with Path(locks, "gateway-role.intent").open("w") as intent:
                fcntl.flock(intent, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaisesRegex(r.Wait, "gateway update is waiting"):
                    r.wait_for_archive_approval(deps, self.row("verified"), {"expires": 600})
            self.assertFalse(r.archive_role_waiting(locks))
            deps["sleep"].assert_not_called()

    def test_staff_cloud_mode_is_separate_from_legacy_grant(self):
        with (mock.patch.object(r, "preflight", return_value=[]),
              mock.patch.object(r.os, "geteuid", return_value=0),
              mock.patch.object(r, "run_once", return_value=0) as run_once):
            args = dict(grant_id=ORDER_B, box="b11111")
            self.assertEqual(r.main(["platform-order-runner", "staff-cloud", ORDER_B, args["box"]]), 0)
            run_once.assert_called_once_with(args, staff_cloud=True)
            run_once.reset_mock()
            self.assertEqual(r.main(["platform-order-runner", "grant", ORDER_B, args["box"]]), 0)
            run_once.assert_called_once_with(args)

    def test_archive_uses_its_own_worker_mode(self):
        unit = (FILES / "platform-archive-runner.service").read_text()
        self.assertIn("ExecStart=/usr/local/libexec/platform-runner/platform-order-runner archive\n", unit)
        with (mock.patch.object(r, "preflight", return_value=[]),
              mock.patch.object(r.os, "geteuid", return_value=0),
              mock.patch.object(r, "run_once", return_value=0) as run_once):
            r.main(["platform-order-runner", "archive"])
            run_once.assert_called_once_with(archive_only=True)

    def test_archive_reads_the_persisted_halt_before_loading_requests(self):
        api = mock.Mock(latch=None)

        def load_halt():
            api.latch = {"reason": "manual"}

        api.orders.side_effect = load_halt
        self.assertEqual(r.archive_tick({"api": api}, INSTALLED_SHA), 0)
        api.orders.assert_called_once_with()
        api.archives.assert_not_called()

    def test_archive_checks_the_local_halt_again_after_the_api_read(self):
        with tempfile.TemporaryDirectory() as state:
            halt = Path(state, "HALT")
            api = mock.Mock(latch=None)
            api.orders.side_effect = halt.touch
            with mock.patch.object(r, "HALT", str(halt)):
                self.assertTrue(r.archive_halted(api))

    def test_timely_consent_is_accepted_even_after_the_last_sleep(self):
        import fcntl
        import threading
        from concurrent.futures import ThreadPoolExecutor
        from itertools import count

        with tempfile.TemporaryDirectory() as state, ThreadPoolExecutor(max_workers=1) as pool:
            approval = r.archive_approval_path(state, ORDER_B)
            binding = {"expires": 600.0, "source": INSTALLED_SHA, "nonce": "a" * 32}
            contended = threading.Event()
            publisher = threading.current_thread()
            publisher_time = count(599.0, 1.0)
            real_flock = fcntl.flock
            deps = {"state": state, "clock": mock.Mock(return_value=601.0), "sleep": mock.Mock(),
                    "archive_role_waiting": mock.Mock(return_value=False), "api": mock.Mock(latch=None)}
            workers = []

            def observe_lock(fd, operation):
                if threading.current_thread() is not publisher and operation == fcntl.LOCK_EX:
                    try:
                        return real_flock(fd, operation | fcntl.LOCK_NB)
                    except BlockingIOError:
                        contended.set()
                return real_flock(fd, operation)

            def confirm_offered(*args, **kwargs):
                workers.append(pool.submit(r.wait_for_archive_approval, deps, self.row("verified"), binding))
                self.assertTrue(contended.wait(2))
                return binding

            def clock():
                return next(publisher_time) if threading.current_thread() is publisher else 601.0

            with (mock.patch.object(r.time, "monotonic", side_effect=clock),
                  mock.patch.object(fcntl, "flock", side_effect=observe_lock),
                  mock.patch.object(r, "archive_plan_offered", side_effect=confirm_offered)):
                r.record_archive_approval(approval, binding, "plan")
                workers[0].result(timeout=2)
            deps["sleep"].assert_not_called()

    def test_operator_consent_cannot_resume_a_halted_archive(self):
        with tempfile.TemporaryDirectory() as state:
            approval = r.archive_approval_path(state, ORDER_B)
            binding = {"expires": 600.0, "source": INSTALLED_SHA, "nonce": "a" * 32}
            r.archive_write_json(approval, {**binding, "at": 100.0})
            deps = {"state": state, "clock": mock.Mock(return_value=101.0), "sleep": mock.Mock(),
                    "archive_role_waiting": mock.Mock(return_value=False),
                    "api": mock.Mock(latch={"reason": "manual"})}
            with mock.patch.object(r.time, "monotonic", return_value=101.0):
                with self.assertRaisesRegex(r.Wait, "order runner is halted"):
                    r.wait_for_archive_approval(deps, self.row("verified"), binding)
            self.assertFalse(os.path.exists(approval + ".accepted"))

    def test_an_update_queued_during_the_halt_read_withdraws_the_review(self):
        with tempfile.TemporaryDirectory() as state:
            approval = r.archive_approval_path(state, ORDER_B)
            binding = {"expires": 600.0, "source": INSTALLED_SHA, "nonce": "a" * 32}
            r.archive_write_json(approval, {**binding, "at": 100.0})
            waiting = False

            def queue_update():
                nonlocal waiting
                waiting = True

            api = mock.Mock(latch=None)
            api.orders.side_effect = queue_update
            deps = {"state": state, "clock": mock.Mock(return_value=101.0), "sleep": mock.Mock(),
                    "archive_role_waiting": lambda: waiting, "api": api}
            with mock.patch.object(r.time, "monotonic", return_value=101.0):
                with self.assertRaisesRegex(r.Wait, "gateway update is waiting"):
                    r.wait_for_archive_approval(deps, self.row("verified"), binding)
            self.assertFalse(os.path.exists(approval + ".accepted"))

    def test_operator_does_not_get_success_without_a_worker_receipt(self):
        with tempfile.TemporaryDirectory() as state:
            approval = r.archive_approval_path(state, ORDER_B)
            binding = {"expires": 110.0, "source": INSTALLED_SHA}
            with (mock.patch.object(r, "archive_plan_offered", return_value=binding),
                  mock.patch.object(r.time, "monotonic", side_effect=[100.0, 100.0, 111.0])):
                with self.assertRaisesRegex(r.Wait, "Could not confirm acceptance"):
                    r.record_archive_approval(approval, binding, "plan")

    def test_replacement_minter_probe_satisfies_the_installed_address_contract(self):
        minter = load("archive_fixture_minter", REPO / "scripts/cloudflare/mint-token")
        self.assertEqual(minter.host_addresses([r.ARCHIVE_PROBE_ADDRESS], 2), [r.ARCHIVE_PROBE_ADDRESS])

    def test_ordinary_apply_cannot_remove_archive_compute(self):
        host = self.host_change("delete")
        plan = {"resource_changes": [host], "planned_values": {
            "outputs": {"gateways": {"value": {self.BOX: {"server_id": None}}}}}}
        with mock.patch.object(r.json, "load", return_value=plan):
            with self.assertRaisesRegex(Refused, "approved Platform archive"):
                r.archive_plan_gate(["reject", f"box-{self.BOX}", "/root/tfplan", "", ""])

    def recovery_evidence(self, state, source=INSTALLED_SHA):
        plan = dict(namespace=f"archive-{ORDER_B}", account_id=self.ACCOUNT, box_id=self.BOX,
                    source_server_id=self.OLD, target_server_id=self.NEW, source=source,
                    job=ORDER_A, expires=int(time.time()) + 300)
        proof = dict(plan=plan, point=self.POINT, sha256=self.DIGEST, observed_server_id=self.NEW,
                     result="ok", inspection="independent-restore", files_verified=True,
                     worktrees_restored=True, isolated=True, private_reply=True)
        for kind, record in (("target", plan), ("restored", proof)):
            r.archive_write_json(os.path.join(state, f"archive-{ORDER_B}-{kind}.json"), record)
        return plan, proof

    def test_archive_recovery_requires_independent_exact_and_current_evidence(self):
        with tempfile.TemporaryDirectory() as state, mock.patch.object(r, "STATE", state):
            def check():
                r.require_archive_recovery(self.row("verified"), self.OLD, INSTALLED_SHA, self.POINT, self.DIGEST)

            with self.assertRaises(Refused):
                check()
            plan, proof = self.recovery_evidence(state)
            check()
            for field, value in (("source_server_id", self.NEW), ("target_server_id", self.OLD),
                                 ("expires", 0), ("account_id", "other"), ("source", "f" * 40)):
                with self.subTest(field=field), self.assertRaises(Refused):
                    bad = {**plan, field: value}
                    r.archive_write_json(os.path.join(state, f"archive-{ORDER_B}-target.json"), bad)
                    r.archive_write_json(os.path.join(state, f"archive-{ORDER_B}-restored.json"),
                                         dict(proof, plan=bad, observed_server_id=bad["target_server_id"]))
                    check()
            self.recovery_evidence(state)
            path = os.path.join(state, f"archive-{ORDER_B}-restored.json")
            for field, value in (("plan", dict(plan, job=ORDER_B)), ("point", "other"), ("sha256", "b" * 64),
                                 ("inspection", "storage"), ("observed_server_id", self.OLD),
                                 ("files_verified", 1), ("worktrees_restored", False),
                                 ("isolated", False), ("private_reply", False)):
                with self.subTest(field=field), self.assertRaises(Refused):
                    r.archive_write_json(path, {**proof, field: value})
                    check()
            self.recovery_evidence(state)
            os.chmod(path, 0o644)
            with self.assertRaises(Refused):
                check()

    def test_only_the_runners_saved_plan_can_be_approved(self):
        plan = {"resource_changes": [self.host_change("delete")], "planned_values": {
            "outputs": {"gateways": {"value": {self.BOX: {"server_id": None}}}}}}

        with (tempfile.TemporaryDirectory() as state,
              mock.patch.object(r, "STATE", state),
              mock.patch.object(r, "verified_archive_for_box", return_value=self.row("verified")),
              mock.patch.object(r, "read_archive_receipt", return_value=(self.POINT, self.DIGEST)),
              mock.patch.object(r.sys, "stdin", io.StringIO(json.dumps(plan)))):
            saved = os.path.join(state, f"archive-{ORDER_B}-delete.tfplan")
            approval = r.archive_approval_path(state, ORDER_B)
            stack = f"box-{self.BOX}"
            with self.assertRaisesRegex(Refused, "differs from the saved Archive"):
                r.archive_plan_gate(["approve", stack, os.path.join(state, "new.tfplan"), INSTALLED_SHA, ""])
            self.assertFalse(os.path.exists(approval))
            Path(saved).write_bytes(b"first generated plan")
            Path(saved).chmod(0o600)
            with r.archive_plan_offer(saved, INSTALLED_SHA) as first:
                with mock.patch.object(r.time, "monotonic", return_value=first["expires"]):
                    with self.assertRaisesRegex(Refused, "approval window ended"):
                        r.archive_plan_offered(saved, INSTALLED_SHA, reviewing=True)
                r.sys.stdin.seek(0)
                for action in ("preview", "approve", "check"):
                    with self.assertRaisesRegex(Refused, "independent"):
                        r.archive_plan_gate([action, stack, saved, INSTALLED_SHA, first["nonce"]])
                    r.sys.stdin.seek(0)
                self.recovery_evidence(state, "a" * 40)
                with self.assertRaisesRegex(Refused, "installed source differ"):
                    r.archive_plan_gate(["approve", stack, saved, "a" * 40, first["nonce"]])
                r.sys.stdin.seek(0)
                self.recovery_evidence(state)
                with self.assertRaisesRegex(Refused, "changed after the operator reviewed"):
                    r.archive_plan_gate(["approve", stack, saved, INSTALLED_SHA, "b" * 32])
                r.sys.stdin.seek(0)
                r.archive_write_json(approval + ".accepted", {**first, "at": r.time.monotonic()})
                r.archive_plan_gate(["approve", stack, saved, INSTALLED_SHA, first["nonce"]])
                submitted = r.read_archive_approval(approval, first)
                self.assertIsNotNone(submitted)
                r.sys.stdin.seek(0)
                r.archive_plan_gate(["approve", stack, saved, INSTALLED_SHA, first["nonce"]])
                self.assertEqual(r.read_archive_approval(approval, first), submitted)
                Path(saved).write_bytes(b"changed binary, same rendered plan")
                r.sys.stdin.seek(0)
                with self.assertRaisesRegex(Refused, "plan bytes"):
                    r.archive_plan_gate(["check", stack, saved, INSTALLED_SHA, ""])
            self.assertFalse(os.path.exists(saved + ".json"))
            Path(saved).write_bytes(b"first generated plan")
            with r.archive_plan_offer(saved, INSTALLED_SHA) as later:
                self.assertIsNone(r.read_archive_approval(approval + ".accepted", later))
            r.archive_write_json(saved + ".json", later)
            with self.assertRaisesRegex(Refused, "no longer has a live worker"):
                r.archive_plan_offered(saved, INSTALLED_SHA, reviewing=True)

    def test_rebuild_activates_the_archive_point_from_the_record(self):
        row = self.row("restoring")
        existing = valid_customer() + f'    order: "{ORDER_A}"\n    build: team-server\n    archive: "{ORDER_B}"\n'
        checkout = mock.MagicMock()
        checkout.return_value.__enter__.return_value = str(REPO)
        gateway, key, report = mock.Mock(), mock.Mock(), mock.Mock()
        deps = {"api": mock.Mock(report_archive=report), "owner": mock.Mock(return_value=True),
                "archive_source": mock.Mock(return_value=INSTALLED_SHA),
                "cut": mock.Mock(side_effect=AssertionError("Archive used the new-order cut")),
                "checkout": checkout, "gh": mock.Mock(),
                "archive_gateway": gateway, "archive_key": key}
        main, data = "a" * 40, "b" * 40
        with (mock.patch.object(r, "blob_at", return_value=existing.encode()),
              mock.patch.object(r, "approved_form_path", return_value=str(REPO / r.FORMS)),
              mock.patch.object(r, "pull_request", return_value=data),
              mock.patch.object(r, "archive_apply", return_value=self.NEW),
              mock.patch.object(r, "archive_journal", return_value=123, create=True),
              mock.patch.object(r, "comment")):
            r.archive_step(row, deps, main)
        self.assertEqual(checkout.call_args_list, [mock.call(INSTALLED_SHA, main), mock.call(INSTALLED_SHA, data)])
        key.assert_called_once_with(self.BOX, INSTALLED_SHA)
        gateway.assert_called_once_with("archive-restore", self.BOX, INSTALLED_SHA, data,
                                        f"archive-{ORDER_B}:{self.POINT}:{self.DIGEST}")
        report.assert_called_once_with(ORDER_B, "restoring", "restored", point=self.POINT)


class RemovalPlans(unittest.TestCase):
    def test_refuses_drift_extra_hosts_and_ambiguous_empty_state(self):
        plan = delete_plan(bucket=False)
        host = plan["resource_changes"][0]
        for bad in ({**plan, "resource_drift": [host]}, {**plan, "complete": False},
                    delete_plan(bucket=False, extra=[host]),
                    {"resource_changes": [{**host, "change": {"actions": ["no-op"]}}]},
                    delete_plan(bucket=False, identity=""), {}):
            with self.subTest(bad=bad), self.assertRaises(Refused):
                r.removal_host_id(bad, "c7k2mq", "team-cloud")

    def test_a_delete_of_the_box_only(self):
        gone = r.check_removal_plan(delete_plan(bucket=False), "c7k2mq", "team-cloud")
        self.assertEqual(len(gone), 3)

    def test_never_the_backup_bucket(self):
        with self.assertRaises(Refused):
            r.check_removal_plan(delete_plan(), "c7k2mq", "team-cloud")

    def test_nothing_of_another_box_and_no_create(self):
        for extra in (change('module.team_cloud["bzzzzz"].vultr_instance.gateway', ["delete"], "vultr_instance"),
                      change('module.team_cloud["c7k2mq"].vultr_instance.other', ["create"], "vultr_instance"),
                      change("cloudflare_zero_trust_access_group.support", ["update"])):
            with self.subTest(extra=extra["address"]), self.assertRaises(Refused):
                r.check_removal_plan(delete_plan(bucket=False, extra=[extra]), "c7k2mq", "team-cloud")

    def test_the_host_must_go(self):
        p = 'module.team_cloud["c7k2mq"].'
        plan = {"resource_changes": [change(p + "vultr_block_storage.worktrees", ["delete"], "vultr_block_storage")]}
        with self.assertRaises(Refused):
            r.check_removal_plan(plan, "c7k2mq", "team-cloud")

    def test_console_takes_out_only_the_box(self):
        a = {"name": "c7k2mq", "account": "c7k2mq"}
        b = {"name": "bzzzzz", "account": "c9other"}
        kv = lambda before, after: {"resource_changes": [change(
            r.CLAWS_KV, ["update"], "cloudflare_workers_kv", {"value": json.dumps(before)}, {"value": json.dumps(after)})]}
        self.assertTrue(r.check_console_unlist(kv([a, b], [b]), "c7k2mq", "c7k2mq"))
        for bad in (kv([a, b], []), kv([a], [b]), kv([b], [b, a])):
            with self.assertRaises(Refused):
                r.check_console_unlist(bad, "c7k2mq", "c7k2mq")
        empty = {"resource_changes": [change(r.CLAWS_KV, ["no-op"], "cloudflare_workers_kv",
                                             {"value": json.dumps([b])}, {"value": json.dumps([b])})]}
        self.assertFalse(r.check_console_unlist(empty, "c7k2mq", "c7k2mq"))


class RemovalAPI(FakeAPI):
    def __init__(self, removals=()):
        super().__init__()
        self.rows_removal = list(removals)
        self.removal_reports = []

    def removals(self):
        return self.rows_removal

    def report_removal(self, rid, state, stage):
        self.removal_reports.append((state, stage))


class SandboxWallet(unittest.TestCase):
    def setUp(self):
        import sqlite3
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.clock = mock.patch.object(time, "time", return_value=1100)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)
        self.auth = a = mock.Mock()
        a.pin = dict(account_id="cmanat", order_id=ORDER_A, buyer_uid=BUYER, sku="personal", candidate=LATER_CUT,
                     price="price_20", stripe_account="acct_test", start=1000, expires=1200,
                     hold=ORDER_B, hold_e8=90000000, metric=REMOVAL, usage_product=BUYER)
        def restart():
            a.db = sqlite3.connect(Path(self.dir.name, "trial.db"))
            self.addCleanup(a.db.close)
            return r.TrialWallet(a, lambda: self.dir.name, readers=a)
        self.restart = restart
        self.w = restart()
        self.ask = row(account_id="cmanat", funding="prepaid", sandbox=True)
        del self.ask["subscription_id"]
        self.box = "b4x9tz"
        metadata = dict(topup_id=ORDER_A, account_id="cmanat")
        money = dict(currency="aud", livemode=False)
        self.charge = dict(**money, id="ch_test", payment_intent="pi_test", paid=True, captured=True,
                           refunded=False, disputed=False, amount_refunded=0, amount_captured=2000)
        pi = dict(**money, metadata=metadata, id="pi_test", status="succeeded", latest_charge=self.charge,
                  amount_received=2000)
        item = dict(quantity=1, amount_total=2000, amount_tax=182, price=dict(id="price_20", tax_behavior="inclusive"))
        self.session = dict(**money, metadata=metadata, client_reference_id=ORDER_A,
                            mode="payment", payment_status="paid", status="complete", payment_intent=pi,
                            id="cs_test_trial", amount_total=2000, line_items=dict(has_more=False, data=[item]),
                            total_details=dict(amount_tax=182), automatic_tax=dict(status="complete"))
        a.stripe.side_effect = lambda path: {"id": "acct_test"} if path == "/v1/account" else self.session
        a.topup.return_value = dict(id=ORDER_A, account_id="cmanat", created_by=BUYER, price_id="price_20", paid_at=1050000,
                                   failed_at=None, session_id="cs_test_trial", customer_id=ORDER_B, contract_id=BUYER,
                                   commit_id=ORDER_A)
        a.topup.return_value["commit_cents"] = 1818
        self.commit = dict(id=ORDER_A, name="Top-up " + ORDER_A, type="PREPAID", balance="18.18",
                           product=dict(id="b846d824-874b-4071-93c5-d276fc168314"),
                           access_schedule=dict(credit_type_id="876f700e-bb2a-48d4-85e6-aa30f23fa150",
                                                schedule_items=[dict(amount=18.18)]))
        a.metronome.return_value = dict(data=dict(customer_id=ORDER_B, id=BUYER, commits=[self.commit],
            rate_card_id="cdf72c4a-ffd1-436c-8450-280717703301", has_more=dict(commits=False, credits=False), credits=[]))
        a.cleanup_ready.return_value = a.exclusive.return_value = True
        self.w.arm()
        self.assertRaises(Refused, self.admit, self.w)
        with self.assertRaises(InterruptedError):
            r.watch_prepaid_trial(self.restart(), {}, sleep=mock.Mock(side_effect=InterruptedError))

    def usage(self):
        self.admit(self.w, self.box)
        self.w.verify_stop(self.w.binding, ORDER_B, self.box, REMOVAL)
        self.auth._key.side_effect = lambda slot: slot
        self.events = {}
        self.attempts = []
        self.lost = False
        def post(method, url, headers, payload):
            if url.endswith("/search"):
                self.assertEqual(headers["Authorization"], "Bearer meter")
                return self.events.get(payload["transactionIds"][0], [])
            self.assertEqual(url, "https://api.metronome.com/v1/ingest")
            self.assertEqual(headers["Authorization"], "Bearer ingest")
            event, = payload
            tx = event["transaction_id"]
            self.attempts.append(tx)
            self.events[tx] = [dict(event, is_duplicate=False, id=tx, matched_customer={"id": ORDER_B},
                                    processed_at=event["timestamp"], matched_billable_metrics=[{"id": REMOVAL}])]
            if self.lost:
                self.lost = False
                raise TimeoutError
            return {}
        self.auth.call.side_effect = post
        self.evidence = mock.Mock()
        self.evidence.final.side_effect = lambda p, box, rid, service: dict(
            amount_e8=1000000, at=1080, source=("a" if service == "ai" else "b") * 64)
        self.evidence.authorized.return_value = self.evidence.reflected.return_value = True
        r.TrialUsage.prepare(self.w.db)
        return r.TrialUsage(self.w, self.evidence)

    def test_lost_ingest_verified_without_reissue_and_debit_must_match(self):
        meter = self.usage()
        self.lost = True
        self.assertRaises(TimeoutError, meter.settle, self.box, REMOVAL)
        self.assertEqual(len(self.attempts), 1)
        meter = r.TrialUsage(self.restart(), self.evidence)
        self.assertRaises(r.Wait, meter.settle, self.box, REMOVAL)
        self.assertEqual(len(self.attempts), 2)
        self.commit["balance"] = "18.16"
        self.assertTrue(meter.settle(self.box, REMOVAL))
        self.evidence.reflected.return_value = False
        self.assertFalse(meter.settle(self.box, REMOVAL))
        self.assertEqual(len(self.attempts), 2)

    def test_no_send_without_final_evidence_or_when_sender_reuses_reader(self):
        meter = self.usage()
        self.evidence.authorized.return_value = False
        self.assertRaises(Refused, meter.settle, self.box, REMOVAL)
        self.evidence.authorized.return_value = True
        self.auth._key.side_effect = lambda slot: "meter"
        self.assertRaises(Refused, meter.settle, self.box, REMOVAL)
        self.assertFalse(self.attempts)

    def test_attested_zero_has_no_ingestion_and_cannot_be_changed(self):
        meter = self.usage()
        before = self.evidence.final.side_effect
        self.evidence.final.side_effect = lambda *args: dict(before(*args), amount_e8=0)
        self.assertTrue(meter.settle(self.box, REMOVAL))
        self.assertEqual(self.evidence.reflected.call_args.args[-2:], ([], 0))
        self.assertFalse(self.attempts)
        self.evidence.final.side_effect = before
        self.assertRaises(Refused, meter.settle, self.box, REMOVAL)
        self.assertFalse(self.attempts)

    def test_unverified_metric_and_sender_fail_before_ingest(self):
        meter = self.usage()
        self.evidence.authorized.side_effect = lambda *args: args[-1] == ("other", "workspace")
        self.assertRaises(Refused, meter.settle, self.box, REMOVAL)
        meter.pin["metric"] = "invalid"
        self.assertRaises(Refused, meter.settle, self.box, REMOVAL)
        self.auth.call.assert_not_called()

    def test_missing_or_foreign_receipt_never_reposts(self):
        meter = self.usage()
        self.lost = True
        self.assertRaises(TimeoutError, meter.settle, self.box, REMOVAL)
        tx, = self.attempts
        receipt = self.events.pop(tx)
        self.assertRaises(r.Wait, meter.settle, self.box, REMOVAL)
        receipt[0]["matched_customer"]["id"] = BUYER
        self.events[tx] = receipt
        self.assertRaises(Refused, meter.settle, self.box, REMOVAL)
        self.assertEqual(self.attempts, [tx])

    def test_dead_watcher_blocks_before_provider_and_after_slow_read(self):
        self.now.return_value = 1130
        self.assertRaises(Refused, self.admit, self.w)
        self.auth.stripe.assert_not_called()
        self.now.return_value = 1101
        def slow(*args):
            self.now.return_value = 1131
            return True
        self.auth.exclusive.side_effect = slow
        self.assertRaises(Refused, self.admit, self.w)
        self.assertEqual(self.w._row(), (None, None, None, None))

    def test_lost_completion_ack_does_not_accelerate_expiry(self):
        self.partial()
        self.now.return_value = 1101
        for completed in (dict(stage=9), dict(done=[4, 5, 6, 7, 8, 9])):
            r.halt_order(dict(api=FakeAPI(), prepaid_trial=self.w), ORDER_A,
                         {**self.progress.load.return_value, **completed})
            self.w.expire()
            self.assertFalse(self.w.due())
            self.auth.ensure_removal.assert_not_called()

    def test_watch_detects_terminal_failure_on_another_connection(self):
        self.partial()
        self.now.return_value = 1101
        def step(seconds):
            self.assertEqual(seconds, 10)
            self.now.return_value += seconds
            self.assertLess(self.now.return_value, 1120)
            r.halt_order(dict(api=FakeAPI(), prepaid_trial=self.w), ORDER_A, self.progress.load.return_value)
        r.watch_prepaid_trial(self.restart(), self.deps, sleep=step)
        self.assertEqual(self.tofu.calls.count((self.stack, "apply")), 1)
        self.assertEqual(self.w._row()[3], 1)

    def admit(self, wallet, box=None):
        deps = dict(owner=lambda account, uid: True, candidate=lambda row: LATER_CUT, prepaid_trial=wallet)
        return r.prepaid_order(self.ask, deps, CATALOGUE, {"cmanat"}, box=box)

    def test_deadline_service_uses_only_stopped_buyer_and_original_removal(self):
        self.admit(self.w, self.box)
        row = dict(order_id=ORDER_A, account_id="cmanat", box_id=self.box, removal_id=ORDER_B,
                   requested_by="target2-expiry", requested_at=1200000)
        api = mock.Mock(base="https://platform.example")
        api.call.return_value = {"state": "recorded"}
        self.assertRaises(Refused, r.RunnerAPI.trial_expiry, api, self.auth.pin, self.box, ORDER_B)
        self.now.return_value = 1200
        self.assertRaises(Refused, self.w.expiry_owner, row)
        self.auth.ensure_removal.return_value = True
        self.w.expire()
        self.assertEqual(self.restart().expiry_owner(row), BUYER)
        for change in (dict(box_id="b11111"), dict(removal_id=REMOVAL), dict(requested_at=1199999),
                       dict(order_id=ORDER_B), dict(account_id="c2t2pv")):
            self.assertRaises(Refused, self.w.expiry_owner, {**row, **change})
        self.assertEqual(r.RunnerAPI.trial_expiry(api, self.auth.pin, self.box, ORDER_B), "recorded")
        api.call.assert_called_once_with("POST", api.base + "/api/runner/orders/" + ORDER_A + "/trial-expiry",
                                         api.headers, dict(box=self.box, removal=ORDER_B, candidate=LATER_CUT, expires=1200000))

    def test_claim_clock_stops_before_network_and_keeps_existing_owner(self):
        self.admit(self.w, self.box)
        self.assertEqual(r.trial_clock_tick(self.w.db, self.w.pin), ("watch", None))
        self.now.return_value = 1200
        self.assertEqual(r.trial_clock_tick(self.restart().db, self.w.pin), ("due", self.box))
        self.assertEqual(self.restart()._row()[2], ORDER_B)
        self.assertRaises(Refused, self.w.check_active, ORDER_B, self.box)
        self.auth.api.assert_not_called()
        self.auth.ensure_removal.assert_not_called()

    def test_clock_service_commits_before_locks_and_dispatches_same_hold(self):
        self.admit(self.w, self.box)
        self.now.return_value = 1200
        rs, api = mock.Mock(), mock.Mock()
        held = []
        def lock(name, **kwargs):
            self.assertEqual(self.restart()._row()[2], ORDER_B)
            fd = os.open(os.devnull, os.O_RDONLY)
            held.append(fd)
            return fd
        rs.host_lock.side_effect = lock
        rs.ROLE_LOCK = "role"
        def finish(seconds):
            for fd in held:
                self.assertRaises(OSError, os.fstat, fd)
            with self.w.db:
                self.w.db.execute("UPDATE trial SET settled=1")
        token = Path(self.dir.name, "auth.json")
        token.write_text("{}")
        with (mock.patch.object(r, "trial_database", return_value=(self.restart().db, self.w.pin)),
              mock.patch.object(r, "load_module", return_value=rs),
              mock.patch.object(r, "tools_moved", return_value=False),
              mock.patch.object(r, "RUNNER_API_TOKEN", str(token)),
              mock.patch.object(r, "RunnerAPI", return_value=api),
              mock.patch.object(r, "InstalledTrial") as runtime,
              mock.patch.object(time, "sleep", side_effect=finish)):
            self.assertEqual(r.run_trial_clock(), 0)
        self.assertEqual([call.args[0] for call in rs.host_lock.call_args_list],
                         ["role", "order-" + ORDER_A, "order-account-cmanat"])
        runtime.return_value.approved.assert_called_once_with()
        api.trial_expiry.assert_called_once_with(self.w.pin, self.box, ORDER_B)

    def test_clock_early_failure_only_dispatches_the_private_order_after_fence(self):
        self.admit(self.w, self.box)
        self.w.failed_build(ORDER_A, ORDER_B, self.box)
        def run(*, sweep_order):
            self.assertEqual(sweep_order, ORDER_A)
            self.assertEqual(self.restart()._row()[2], ORDER_B)
            with self.w.db:
                self.w.db.execute("UPDATE trial SET settled=1")
        with (mock.patch.object(r, "trial_database", return_value=(self.restart().db, self.w.pin)),
              mock.patch.object(r, "run_once", side_effect=run) as dispatch,
              mock.patch.object(r, "RunnerAPI") as api, mock.patch.object(time, "sleep")):
            self.assertEqual(r.run_trial_clock(), 0)
        dispatch.assert_called_once_with(sweep_order=ORDER_A)
        api.assert_not_called()

    def test_clock_failed_build_and_idle_deadline(self):
        self.admit(self.w, self.box)
        self.w.failed_build(ORDER_A, ORDER_B, self.box)
        self.assertEqual(r.trial_clock_tick(self.restart().db, self.w.pin), ("due", self.box))
        self.assertEqual(self.w._row()[2], ORDER_B)

    def test_clock_owner_wins(self):
        self.admit(self.w, self.box)
        self.w.verify_stop(self.w.binding, ORDER_B, self.box, REMOVAL)
        self.now.return_value = 1200
        self.assertEqual(r.trial_clock_tick(self.restart().db, self.w.pin), ("owner", self.box))
        self.assertEqual(self.restart()._row()[2], REMOVAL)

    def test_clock_closes_unused_slot(self):
        self.now.return_value = 1200
        self.assertEqual(r.trial_clock_tick(self.restart().db, self.w.pin), ("done", None))
        self.now.return_value = 1100
        self.assertRaises(Refused, self.admit, self.restart(), self.box)

    def runtime(self):
        import sqlite3
        work = Path(self.dir.name)
        db = sqlite3.connect(work / "private.sqlite")
        self.addCleanup(db.close)
        import hashlib
        pin = dict(self.w.pin, approval_source=MAIN, ai_project="proj_1b1wJsNyXWbtiw1oTSPvnDE8", ai_key_id="key_fixture", hourly_e8=3600000,
                   usage_product="eb4743f0-04e1-4d47-ad7b-97faa1aa9281", metric="78f6a7d5-1f23-4650-a768-9d2ed8c506e4")
        deps = dict(api=mock.Mock(), halt=str(work / "halt"))
        auth = r.InstalledTrial(deps, lambda: self.dir.name, db, pin)
        auth.prepare(db)

        digest = hashlib.sha256(" ".join([ORDER_A, BUYER, ORDER_B, auth.digest]).encode()).hexdigest()
        who = dict(operation="payg-trial-cleanup", journal="payg-trial-cleanup-814", target="prod-forge-gateway",
                   source=MAIN, job="fixture", staff_subject="staff", proof_sha256="a"*64)
        self.entries = [dict(who, event="start", command="payg-trial-cleanup " + MAIN + " " + digest),
                        dict(who, event="end", result="done", exit=0)]
        who.update(operation="payg-trial-owner", journal="payg-trial-owner-814", job="owner", key_expiry=1900000000)
        digest = hashlib.sha256(" ".join([ORDER_A, BUYER, ORDER_B, auth.digest, "1900000000"]).encode()).hexdigest()
        self.owner = [dict(who, event="start", command="payg-trial-owner " + MAIN + " " + digest),
                      dict(who, event="end", result="done", exit=0)]
        patch = mock.patch.object(r, "trial_cleanup_entries", side_effect=lambda *args: self.owner if args else self.entries)
        patch.start()
        self.addCleanup(patch.stop)
        observations = {}
        deps["trial_observer"] = lambda kind, pin: observations[kind]
        def observe(kind, values, **options):
            record = dict(kind=kind, scope=auth.digest, issued=1000, until=1300, data=values)
            record.update(options)
            observations[kind] = record
        self.observe = observe
        self.ready = dict(box="cmanat", until=1200, partial_authorized=True, expiry_enabled=True, exclusive_grant=True,
                          exclusive_sender=True, isolated_sandbox=True, receipts_enabled=True)
        observe("ready", self.ready)
        auth.wallet.arm()
        return auth

    def test_owner_requires_own_completed_receipt(self):
        auth = self.runtime()
        self.assertEqual(auth.owner_eligibility(), 1900000000)
        failed = [dict(self.owner[0], job="prior"), dict(self.owner[1], job="prior", result="evidence-unconfirmed", exit=1)]
        passed = self.owner
        newer = "f"*40
        self.owner = [dict(passed[0], source=newer, command=passed[0]["command"].replace(MAIN, newer)),
                      dict(passed[1], source=newer)]
        self.assertEqual(auth.owner_eligibility(), 1900000000)
        self.owner = failed + passed
        self.assertEqual(auth.owner_eligibility(), 1900000000)
        self.owner = passed
        for entries in (self.entries, self.owner[:1], failed, passed + passed,
                        [dict(failed[0], command="wrong"), failed[1]] + passed, [dict(row, key_expiry=1900000001) for row in self.owner],
                        [self.owner[0], dict(self.owner[1], job="different")]):
            self.owner = entries
            self.assertRaises(Refused, auth.owner_eligibility)

    def test_installed_reader_is_lazy_bound_and_requires_separate_proofs(self):
        a = self.runtime()
        with contextlib.ExitStack() as stack, mock.patch.object(r, "trial_database", return_value=(a.db, a.pin)) as load:
            self.assertRaises(Refused, r.installed_trial, stack, a.deps, None, ORDER_B)
            wallet = r.installed_trial(stack, a.deps, lambda: self.dir.name, ORDER_A)
            self.assertEqual(wallet.key, a.wallet.key)
            self.assertTrue(wallet.auth.cleanup_ready(a.pin))
            self.assertRaises(Refused, r.installed_trial, stack, a.deps, None, ORDER_B)
            self.assertEqual(load.call_count, 2)
            end = self.entries.pop()
            self.assertRaises(Refused, a.cleanup_ready, a.pin)
            self.entries.append(dict(end, job="different"))
            self.assertRaises(Refused, a.cleanup_ready, a.pin)
            self.entries[-1] = end
            command = self.entries[0]["command"]
            self.entries[0]["command"] = command + "other"
            self.assertRaises(Refused, a.cleanup_ready, a.pin)
            self.entries[0]["command"] = command
            with mock.patch.dict(a.deps, trial_observer=None):
                self.assertRaises(r.Wait, a.cleanup_ready, a.pin)
            self.observe("ready", self.ready, until=1000)
            self.assertRaises(Refused, a.cleanup_ready, a.pin)
            self.observe("ready", self.ready, scope="foreign")
            self.assertRaises(Refused, a.cleanup_ready, a.pin)
            self.observe("ready", self.ready, until=1100)
            self.assertRaises(Refused, a.cleanup_ready, a.pin)
            self.observe("ready", dict(self.ready, exclusive_sender=False))
            self.assertRaises(Refused, a.cleanup_ready, a.pin)

    def test_two_registered_jobs_choose_only_the_bound_build(self):
        jobs = {name: mock.Mock(source=name,sha=LATER_CUT) for name in ("catalogue","build")}
        self.assertIs(r.trial_checkout(jobs,"build",LATER_CUT), jobs["build"])
        self.assertRaises(Refused,r.trial_checkout,jobs,None,LATER_CUT)
        self.assertRaises(Refused,r.trial_checkout,jobs,"build","b"*40)
        jobs["build"].source = "catalogue"
        self.assertRaises(Refused,r.trial_checkout,jobs,"build",LATER_CUT)

    def test_delivery_rechecks_scope_and_never_copies_wallet_or_model_identity(self):
        a = self.runtime()
        with a.db:
            a.db.execute("UPDATE trial SET box='cmanat',watched=1100,grant_key=?", (json.dumps([BUYER]),))
        token = dict(order=ORDER_A, candidate=LATER_CUT, hold=ORDER_B,
                     client_id="fixture-client.access", client_secret="x"*48)
        def issue(digest=a.digest, **overrides):
            import sqlite3
            with mock.patch.object(r, "trial_database", side_effect=lambda:
                    (sqlite3.connect(Path(self.dir.name)/"private.sqlite"), a.pin)):
                return r.trial_box_lease(digest, LATER_CUT, lambda: dict(token, **overrides))
        first = issue()
        self.assertEqual(first,issue())
        self.assertNotEqual(first["bearer"],token["client_secret"])
        self.assertNotIn(a.pin["ai_key_id"], json.dumps(first))
        self.assertNotIn(BUYER, json.dumps(first))
        for change in (dict(order=ORDER_B), dict(hold=ORDER_A), dict(candidate="b"*40),
                       dict(digest="f"*64), dict(client_secret="short"), dict(extra=True)):
            self.assertRaises(Refused, issue, **change)
        self.entries.pop()
        self.assertRaises(Refused, issue)

    def test_client_modules_are_fixed_from_the_same_private_shelf(self):
        import sys
        import shutil
        import types
        dest=Path(self.dir.name)/"libexec/platform-runner"
        dest.mkdir(parents=True)
        for suffix, name in (("fx", "daily_fx"),("pair", "target2_pair"),("day", "target2_day")):
            path=dest/("platform-target2-"+suffix)
            shutil.copyfile(FILES.parents[3]/"scripts/billing"/(name+".py"),path)
            path.chmod(0o600)
        real=Path.lstat
        def owner(path):
            info = real(path)
            return types.SimpleNamespace(st_uid=0,st_nlink=info.st_nlink,st_mode=info.st_mode)
        with mock.patch.object(r,"TOOLS",self.dir.name), mock.patch.object(Path,"lstat",owner):
            pair, day = r.trial_client()
            self.assertEqual(pair.MODEL,day.MODEL)
            self.assertNotIn("target2_pair",sys.modules)
            self.assertNotIn("supplier_reader",sys.modules)
            path.chmod(0o644)
            self.assertRaises(Refused,r.trial_client)

    def test_exchange_requires_the_signed_completed_order_and_live_owner(self):
        a = self.runtime()
        with a.db:
            a.db.execute("UPDATE trial SET box='cmanat',watched=1100,grant_key=?", (json.dumps([BUYER]),))
        self.observe("installed", dict(account="cmanat", box="cmanat", grant=BUYER, order=ORDER_A, hold=ORDER_B,
                     project=a.pin["ai_project"], key_id=a.pin["ai_key_id"], candidate=LATER_CUT,
                     expires=1200, fallback=False, shared=False, responses_only=True, usage_recording=True,
                     runtime_verified=True, credential_on_box=False, stop=None))
        a.api.latch = None
        a.deps.update(progress=mock.Mock(key=KEY), candidate=lambda order:LATER_CUT, owner=lambda *args:True)
        record = dict(order=dict(a.wallet.binding,livemode=False), trial_hold=ORDER_B, box="cmanat",
                      stage=9,done=list(range(1,10)),build=r.STANDARD,cut=LATER_CUT,
                      test_candidate=LATER_CUT,gateway_sha=LATER_CUT)
        row = dict(order_id=ORDER_A,runner=dict(state="built",stage=9,box_id="cmanat"),
                   progress=r.seal(KEY,ORDER_A,record))
        a.api.order.return_value = row
        r.exchange_ready(a)
        for change in (dict(trial_hold=BUYER),dict(gateway_sha="b"*40),dict(box="c0test"),dict(stage=8)):
            with mock.patch.dict(row,progress=r.seal(KEY,ORDER_A,dict(record,**change))):
                self.assertRaises(Refused,r.exchange_ready,a)
        with mock.patch.dict(row,progress=r.seal(b"z"*32,ORDER_A,record)):
            self.assertRaises(Refused,r.exchange_ready,a)
        with mock.patch.dict(a.deps,owner=lambda *args:False):
            self.assertRaises(Refused,r.exchange_ready,a)
        with mock.patch.dict(row["runner"],stage=8):
            self.assertRaises(Refused,r.exchange_ready,a)
        a.api.latch = "manual"
        self.assertRaises(Refused,r.exchange_ready,a)

    def test_no_exchange_without_explicit_watch_or_after_dispatch(self):
        rs = mock.Mock()
        with mock.patch.object(r,"TRIAL_ARM",self.dir.name+"/absent"):
            r.trial_exchange({},None,rs)
        rs.host_lock.assert_not_called()
        a = self.runtime()
        with a.db:
            a.db.execute("UPDATE trial SET box='cmanat',watched=1100,grant_key=?", (json.dumps([BUYER]),))
            a.db.execute("CREATE TABLE target2_call(slot INTEGER PRIMARY KEY)")
            a.db.execute("INSERT INTO target2_call VALUES(1)")
        rs.host_lock.return_value=os.open(os.devnull,os.O_RDONLY)
        with mock.patch.object(r,"TRIAL_ARM",self.dir.name), mock.patch.object(r,"trial_client") as client, \
                mock.patch.object(r,"trial_database",return_value=(a.db,a.pin)):
            r.trial_exchange(a.deps,{},rs)
            rs.host_lock.assert_called_once_with("target2-exchange",wait=0)
            client.assert_not_called()
            a.api.order.assert_not_called()

    def test_closed_day_still_needs_its_receipt_and_exact_grant_and_dispatch(self):
        import hashlib
        a = self.runtime()
        del a.deps["trial_observer"]
        self.now.return_value = 86401
        with a.db:
            a.db.execute("UPDATE trial SET box='cmanat',stop=?,grant_key=?", (ORDER_B,json.dumps([BUYER])))
            a.db.execute("CREATE TABLE target2_day(slot,scope,source,evidence,nanos,amount_e8)")
            a.db.execute("INSERT INTO target2_day VALUES(1,?,?,?,?,?)", (a.digest,"a"*64,"b"*64,10000,1500))
            a.db.execute("""CREATE TABLE target2_call(slot,scope,grant_id,request_id,reservation,allocated_e8,
                       submitted,project,key_id,model,provider_request,generation,input_tokens,output_tokens,cached)""")
            a.db.execute("INSERT INTO target2_call VALUES(1,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (a.digest,BUYER,ORDER_A,REMOVAL,10000,1100,a.pin["ai_project"],a.pin["ai_key_id"],
                          "gpt-6-luna","req","resp",38,12,4))
        placements = {s:[2,i,4] for i,s in enumerate(("stripe","meter","ingest","inference"))}
        for row in self.owner:
            row["placements"] = placements
        suffix = hashlib.sha256(" ".join([ORDER_A,BUYER,ORDER_B,a.digest]).encode()).hexdigest()
        who = dict(operation="payg-trial-day",journal="payg-trial-day-814",target="prod-forge-gateway",
                   source=MAIN,job="day",staff_subject="staff",proof_sha256="a"*64)
        day = [dict(who,event="start",command=f"payg-trial-day {MAIN} {suffix}")]
        def read(kind="cleanup"):
            return {"owner":self.owner,"cleanup":self.entries,"day":day}[kind]
        with mock.patch.object(r,"trial_cleanup_entries",side_effect=read), mock.patch.object(
                r,"target2_placements",side_effect=lambda slots:{s:placements[s] for s in slots}):
            self.assertRaises(r.Wait,a.verified_day)
            day.append(dict(who,event="end",result="done",exit=0,day_sha256=a.matched_day()[0]))
            self.assertEqual(a.final(a.pin,"cmanat",ORDER_B,"ai"),dict(at=1100,amount_e8=1500,source="a"*64))
            self.assertRaises(r.Wait,a.final,a.pin,"cmanat",ORDER_B,"compute")
            for sql in ("UPDATE target2_day SET amount_e8=1501","UPDATE target2_call SET provider_request='other'",
                        "UPDATE trial SET stop=?", "UPDATE target2_call SET key_id='other'"):
                a.db.execute(sql, (REMOVAL,) if "?" in sql else ())
                self.assertRaises(Refused,a.verified_day)
                a.db.rollback()

    def test_real_route_requires_owner_placements_and_sealed_restore_then_drains(self):
        a = self.runtime()
        del a.deps["trial_observer"]
        a.deps.update(progress=mock.Mock(key=KEY), lease=mock.Mock(return_value=None), release=mock.Mock())
        with a.db:
            a.db.execute("UPDATE trial SET box='cmanat',watched=1100,grant_key=?", (json.dumps([BUYER]),))
            a.db.execute("CREATE TABLE target2_call(slot, request_id, provider_request)")
            a.db.execute("CREATE TABLE target2_day(slot, source)")
        record = dict(order=dict(a.wallet.binding,livemode=False), trial_hold=ORDER_B, box="cmanat",
                      stage=8,done=list(range(1,9)),build=r.STANDARD,cut=LATER_CUT,
                      test_candidate=LATER_CUT,gateway_sha=LATER_CUT)
        for row in self.owner:
            row["placements"] = {s: [2,i,4] for i,s in enumerate(("stripe","ingest","meter","inference"))}
        def route(phase):
            a.wallet.private_route(ORDER_B, "cmanat", phase)
        with mock.patch.object(r, "target2_placements", return_value=self.owner[-1]["placements"]) as slots:
            route("prepared")
            a.api.order.return_value = dict(progress=r.seal(KEY,ORDER_A,record))
            route("installed")
            for change in (dict(done=list(range(1,8))), dict(gateway_sha="b"*40), dict(trial_hold=BUYER)):
                a.api.order.return_value = dict(progress=r.seal(KEY,ORDER_A,dict(record,**change)))
                self.assertRaises(Refused,route,"installed")
            slots.return_value = {"inference":[2,3,5]}
            self.assertRaises(Refused,route,"prepared")
        with a.db:
            a.db.execute("UPDATE trial SET stop=?", (ORDER_B,))
        self.assertRaises(r.Wait,route,"retired")
        a.deps["lease"].return_value = 17
        route("retired")
        a.deps["lease"].assert_called_with("target2-exchange")
        a.deps["release"].assert_called_once_with(17)
        self.assertRaises(Refused,route,"installed")

    def test_route_binds_project_key_wallet_and_installed_runtime(self):
        a = self.runtime()
        with a.db:
            a.db.execute("UPDATE trial SET box='cmanat',watched=1100,grant_key=?", (json.dumps([BUYER]),))
        data = dict(account="cmanat", box="cmanat", grant=BUYER, order=ORDER_A, hold=ORDER_B,
                    project=a.pin["ai_project"], key_id=a.pin["ai_key_id"], candidate=LATER_CUT,
                    expires=1200, fallback=False, shared=False, responses_only=True, usage_recording=True,
                    runtime_verified=True, credential_on_box=False, stop=None)
        args = (ORDER_B, "cmanat", "installed")
        self.observe("installed", data)
        a.wallet.private_route(*args)
        for change in (dict(grant=ORDER_B), dict(key_id="key_other"), dict(project="proj_other"),
                       dict(runtime_verified=False), dict(credential_on_box=True), dict(fallback=True),
                       dict(shared=True), dict(responses_only=False), dict(usage_recording=False)):
            self.observe("installed", {**data, **change})
            self.assertRaises(Refused, a.wallet.private_route, *args)
        with a.db:
            a.db.execute("UPDATE trial SET stop=?", (REMOVAL,))
        self.observe("retired", dict(data, stop=REMOVAL, dispatch_disabled=True, drained=True))
        a.wallet.private_route(ORDER_B, "cmanat", "retired")
        self.assertRaises(Refused, a.wallet.private_route, *args)
        with a.db:
            a.db.execute("UPDATE trial SET settled=1")
        with mock.patch.dict(a.deps, trial_observer=None):
            a.wallet.private_route(ORDER_B, "cmanat", "retired")

    def test_expiry_refuses_lost_staff_receipt_after_local_stop(self):
        a = self.runtime()
        self.now.return_value = 1200
        with a.db:
            a.db.execute("UPDATE trial SET box='cmanat',stop=?,grant_key=?", (ORDER_B, json.dumps([ORDER_A])))
        row = dict(order_id=ORDER_A, account_id="cmanat", box_id="cmanat", removal_id=ORDER_B,
                   requested_by="target2-expiry", requested_at=1200000)
        self.assertEqual(a.wallet.expiry_owner(row), BUYER)
        self.entries.pop()
        self.assertRaises(Refused, a.wallet.expiry_owner, row)
        self.assertRaises(Refused, a.wallet.verify_stop, a.wallet.binding, ORDER_B, "cmanat", ORDER_B)
        self.assertEqual(a.wallet._row()[2], ORDER_B)

    def test_installed_partial_uses_signed_failed_order_and_one_reviewed_retirement(self):
        a = self.runtime()
        del a.deps["trial_observer"]
        oid, box, hold = ORDER_A, "cmanat", ORDER_B
        ask = dict(order_id=oid,account=box,box=box,build=r.STANDARD,removal_id=hold)
        body = r.emit(box,{box:dict(agent_name="Test",order=oid)})
        retired, _ = r.render_removal(body,box,box,oid,hold)
        state = dict(order=dict(a.wallet.binding,livemode=False),trial_hold=hold,box=box,
                     stage=8,done=[4,5,6,7],build=r.STANDARD,cut=LATER_CUT,halted=True,
                     test_candidate=LATER_CUT,gateway_sha=LATER_CUT,merge=MAIN,rendered=body)
        row = dict(order_id=oid,runner=dict(box_id=box,state="halted",stage=8),progress=r.seal(KEY,oid,state))
        a.api.order.return_value = row
        a.api.latch = None
        a.api.removals.return_value = []
        held = []
        a.deps.update(progress=mock.Mock(key=KEY),main=mock.Mock(return_value=MAIN),gh=mock.Mock(),
                      lease=mock.Mock(return_value=42),
                      removal_server=mock.Mock(return_value="123"),provider_witness=mock.Mock(return_value="seen"),
                      checkout=mock.MagicMock(),gateway=mock.Mock(return_value=1))
        with a.db:
            a.db.execute("UPDATE trial SET grant_key=?,box=?,stop=?,failed=1",(json.dumps([BUYER]),box,hold))
        def blob(gh,path,ref):
            return (body if ref == MAIN else retired).encode()
        with mock.patch.object(r,"blob_at",side_effect=blob), mock.patch.object(
                r,"pull_request",side_effect=[r.Soon("ci"), MERGE]) as pr:
            with mock.patch.dict(row["runner"],state="built"):
                self.assertRaises(Refused,r.prepare_partial,a,ask,state,held)
            with mock.patch.dict(row,progress=r.seal(b"x"*32,oid,state)):
                self.assertRaises(Refused,r.prepare_partial,a,ask,state,held)
            a.api.latch = "stop"
            self.assertRaises(Refused,r.prepare_partial,a,ask,state,held)
            a.api.latch = None
            a.deps["gateway"].assert_not_called()
            self.assertRaises(Refused,r.prepare_partial,a,ask,state,held)
            pr.assert_not_called()
            a.deps["gateway"].return_value = 0
            a.deps["lease"].return_value = None
            self.assertRaises(r.Wait,r.prepare_partial,a,ask,state,held)
            a.deps["lease"].assert_called_with("customer-cmanat")
            pr.assert_not_called()
            a.deps["lease"].return_value = 42
            self.assertRaises(r.Soon,r.prepare_partial,a,ask,state,held)
            self.assertEqual(held,[42])
            r.prepare_partial(a,ask,state,held)
            a.deps["main"].return_value = MERGE
            r.prepare_partial(a,ask,state,held)
            self.assertEqual(pr.call_count,2)
            self.assertEqual(a.deps["gateway"].call_count,2)
            self.assertEqual(pr.call_args.args[4],retired)
            self.assertEqual(a.partial(ask)["provider_id"],"123")
            claim = dict(provider_id="123",removal_id=hold,retired_commit=MERGE)
            row["progress"] = r.TRIAL_CLAIM_PREFIX + r.seal(KEY,oid,dict(state,trial_dispatch=claim))
            self.assertEqual(a.partial(ask)["retired_commit"],MERGE)
            r.record_partial_removal(a.wallet,json.dumps([BUYER]),box,hold,"123",MERGE)
            self.assertEqual(r.trial_clock_tick(a.db,a.pin),("removed-pending-reconciliation",box))
            self.assertIsNone(a.wallet._row()[3])
            with a.db:
                a.db.execute("UPDATE trial_retirement SET provider='124'")
            self.assertRaises(Refused,r.trial_clock_tick,a.db,a.pin)
            claim["provider_id"] = "124"
            row["progress"] = r.TRIAL_CLAIM_PREFIX + r.seal(KEY,oid,dict(state,trial_dispatch=claim))
            self.assertRaises(Refused,a.partial,ask)

    def test_installed_admission_needs_private_placements_watcher_and_isolated_meter(self):
        a = self.runtime()
        del a.deps["trial_observer"]
        a.api.latch = None
        a.deps.update({k:mock.Mock() for k in ("lease","release","checkout","removal_server","provider_witness","tofu","gateway")})
        a.deps.update(candidate=lambda row:LATER_CUT,owner=lambda *args:True)
        slots = {s:[3,i,7] for i,s in enumerate(("stripe","meter","ingest","inference"))}
        for entry in self.owner:
            entry["placements"] = slots
        with a.db:
            a.db.execute("CREATE TABLE target2_day(slot)")
            a.db.execute("CREATE TABLE target2_call(slot)")
            a.db.execute("UPDATE trial SET watched=1100")
        billing = mock.Mock()
        billing.daily_fx.aud_e8.return_value = 10000
        with mock.patch.object(r,"trial_client",return_value=(None,billing)), mock.patch.object(
                r,"target2_placements",return_value=slots), mock.patch.object(a.wallet.readers,"_key",side_effect=lambda k:k) as key:
            self.assertTrue(a.cleanup_ready(a.pin))
            key.side_effect = lambda k:"same"
            self.assertRaises(Refused,a.cleanup_ready,a.pin)
            key.side_effect = lambda k:k
            a.api.latch = "halt"
            self.assertRaises(Refused,a.cleanup_ready,a.pin)
            a.api.latch = None
            self.now.return_value = 1131
            self.assertRaises(Refused,a.cleanup_ready,a.pin)

    def test_partial_requires_unchanged_retirement_and_fresh_halt_status(self):
        a = self.runtime()
        a.deps.update(main=lambda: MAIN, gh=mock.Mock(return_value=dict(status="ahead")), retire_router=mock.Mock())
        a.api.latch = None
        self.now.return_value = 1200
        ask = dict(account="cmanat", box="cmanat", build=r.STANDARD, order_id=ORDER_A, removal_id=ORDER_B)
        proof = dict(target=ask, retired_commit=MERGE)
        self.observe("partial", proof)
        tombstone = r.emit("cmanat", {}, removed={"cmanat": dict(order=ORDER_A, removal=ORDER_B)}).encode()
        with mock.patch.object(r, "blob_at", return_value=tombstone) as read:
            self.assertEqual(a.partial(ask), proof)
            read.side_effect = [tombstone, b"changed"]
            self.assertRaises(Refused, a.partial, ask)
            read.side_effect = None
            a.deps["gh"].return_value = dict(status="diverged")
            self.assertRaises(Refused, a.partial, ask)
            a.deps["gh"].return_value = dict(status="ahead")
            a.api.latch = "manual"
            self.assertRaises(Refused, a.partial, ask)
            self.assertRaises(Refused, a.finish_partial, ask, "123", MERGE)
            a.deps["retire_router"].assert_not_called()

    def test_installed_compute_and_model_receipts_match_provider_assignment_and_stop(self):
        a = self.runtime()
        a.removed = "123"
        with a.db:
            a.db.execute("UPDATE trial SET box='cmanat',stop=?,grant_key=?", (REMOVAL, json.dumps([ORDER_A])))
        common = dict(box="cmanat", removal=REMOVAL, grant=ORDER_A, final=True, reconciled=True, at=1010,
                      sender_reader=["sender", "reader"])
        vm = dict(id=123, label="prod-gw-cmanat-01", created="1970-01-01T00:16:50")
        get = mock.Mock(return_value=(200, vm))
        reader = mock.Mock(return_value="fixture")
        self.assertRaises(r.Wait, a.final, a.pin, "cmanat", REMOVAL, "compute")
        self.assertRaises(Refused, a.capture_compute, "124", REMOVAL, get=get, reader=reader)
        self.now.return_value = 1070
        a.capture_compute("123", REMOVAL, get=get, reader=reader)
        get.assert_called_with("api.linode.com", "/v4/linode/instances/123", "fixture")
        self.now.return_value = 1100
        a.capture_compute("123", REMOVAL, get=get, reader=reader)
        a.removed = "456"
        self.assertRaises(Refused, a.final, a.pin, "cmanat", REMOVAL, "compute")
        a.removed = "123"
        ai = dict(common, project=a.pin["ai_project"], key_id=a.pin["ai_key_id"], source="b"*64, policy="box_cmanat", drained=True, requests=1, currency="AUD",
                  exclusive=True, final_aud_e8=300)
        self.observe("ai", ai)
        scope = (a.pin, "cmanat", REMOVAL)
        self.assertEqual(a.final(*scope, "compute")["amount_e8"], 60000)
        self.assertEqual(a.final(*scope, "ai")["amount_e8"], 300)
        self.assertRaises(Refused, a.final, a.pin, "b12345", REMOVAL, "ai")
        for kind, row in [("ai", dict(ai, project="proj_foreign")), ("ai", dict(ai, grant=ORDER_B)), ("ai", dict(ai, policy="box_b12345")),
                          ("ai", dict(ai, requests=0)), ("ai", dict(ai, drained=False)),
                          ("ai", dict(ai, currency="USD"))]:
            self.observe(kind, row)
            self.assertRaises(Refused, a.final, *scope, kind)
        self.assertRaises(Refused, a.reflected, *scope, ORDER_A, ["vm", "ai"], 60300)
        with a.db:
            for service, tx, value in [("compute", "vm", "60000"), ("ai", "ai", "300")]:
                body = json.dumps(dict(transaction_id=tx, properties=dict(service=service, amount_aud_1e8=value)))
                a.db.execute("INSERT INTO trial_usage VALUES(?,?,?,?,?)", (service, tx, body, tx, tx))
        self.assertTrue(a.reflected(*scope, ORDER_A, ["vm", "ai"], 60300))
        self.assertRaises(Refused, a.reflected, *scope, ORDER_A, ["vm", "ai"], 60301)
        self.assertRaises(Refused, a.reflected, *scope, ORDER_A, ["vm"], 60300)

    def test_watch_matches_console_and_never_resets_a_started_trial(self):
        import sqlite3
        folder = Path(self.dir.name)
        ledger = folder / "trial.sqlite"
        candidate = folder / "candidate"
        candidate.write_text(ORDER_A + " cmanat " + LATER_CUT + "\n")
        candidate.chmod(0o600)
        p = self.w.pin
        offer = dict(account="cmanat", uid=BUYER, order=ORDER_A, candidate=LATER_CUT,
                     start=1000000, expires=4600000, stripeAccount=p["stripe_account"], price=p["price"],
                     usageProduct="eb4743f0-04e1-4d47-ad7b-97faa1aa9281", hourlyE8=3600000,
                     holdE8=p["hold_e8"], database=REMOVAL)
        config = dict(offer=offer, source=MAIN, hold=ORDER_B, key_id="key_fixture")
        pin = r.trial_configuration(**config)
        self.assertEqual((pin["start"], pin["expires"]), (1000, 4600))
        import hashlib
        import sys
        result = subprocess.run([sys.executable, "-I", r.__file__, "target2-digest"],
                                input=json.dumps(config), text=True, capture_output=True, check=True)
        expected = hashlib.sha256(json.dumps(pin, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(result.stdout, expected + "\n")
        for invalid in (dict(start=1000001), dict(expires=4601000), dict(extra=True)):
            self.assertRaises(Refused, r.trial_configuration, **dict(config, offer={**offer, **invalid}))
        def prepare(c=config):
            return r.prepare_trial_watch(c, folder=folder, trusted_uid=os.getuid(), candidate=candidate)
        with contextlib.closing(sqlite3.connect(ledger)) as db:
            ledger.chmod(0o600)
            db.execute("CREATE TABLE target2_store(slot,order_id,buyer,phase,store_id,orders_db)")
            db.execute("INSERT INTO target2_store VALUES(1,?,?,?,?,?)", (ORDER_A, BUYER, "ready", REMOVAL, ORDER_A))
            db.commit()
            with mock.patch.object(r, "trial_cleanup_entries", return_value=[]):
                self.assertRaises(Refused, prepare)
                self.assertFalse((folder / "watch.json").exists())
            with mock.patch.object(r.InstalledTrial, "approved"):
                self.assertTrue(prepare())
                db.execute("UPDATE trial SET watched=1100")
                db.commit()
                self.assertFalse(prepare())
                self.assertRaises(Refused, prepare, dict(config, key_id="key_changed"))
                self.assertEqual(db.execute("SELECT watched FROM trial").fetchone(), (1100,))
                (folder / "watch.json").unlink()
                self.assertRaises(Refused, prepare)

    def test_clock_opens_exact_existing_private_store_only(self):
        folder = Path(self.dir.name)
        path = folder / "trial.sqlite"
        pin = dict(self.w.pin, database=REMOVAL)
        watch = folder / "watch.json"
        text = json.dumps(pin, sort_keys=True, separators=(",", ":"))
        watch.write_text(text)
        watch.chmod(0o600)
        self.assertRaises(FileNotFoundError, r.trial_database, folder, trusted_uid=os.getuid())
        self.assertFalse(path.exists())
        import sqlite3
        with contextlib.closing(sqlite3.connect(path)) as db:
            self.w.db.backup(db)
            with db:
                db.execute("CREATE TABLE target2_store(slot,order_id,buyer,phase,store_id)")
                db.execute("INSERT INTO target2_store VALUES(1,?,?,'ready',?)", (ORDER_A, BUYER, REMOVAL))
                db.execute("UPDATE trial SET pin=?", (text,))
        path.chmod(0o600)
        readonly, _ = r.trial_database(folder, trusted_uid=os.getuid(), readonly=True)
        with contextlib.closing(readonly):
            self.assertRaises(sqlite3.OperationalError, readonly.execute, "UPDATE trial SET watched=0")
        db, opened = r.trial_database(folder, trusted_uid=os.getuid())
        db.close()
        self.assertEqual(opened, pin)
        watch.write_text(json.dumps(dict(pin, hold=ORDER_A)))
        self.assertRaises(Refused, r.trial_database, folder, trusted_uid=os.getuid())
        watch.write_text(text)
        path.chmod(0o644)
        self.assertRaises(Refused, r.trial_database, folder, trusted_uid=os.getuid())
        self.assertEqual(r.main(["runner", "target2-clock", "other"]), 2)

    def test_independent_effective_contract_before_build(self):
        product = "eb4743f0-04e1-4d47-ad7b-97faa1aa9281"
        pin = dict(self.w.pin, usage_product=product, metric="78f6a7d5-1f23-4650-a768-9d2ed8c506e4")
        call = mock.Mock()
        reader = r.TrialReaders(self.auth.api, pin, call)
        query = dict(customer_id=ORDER_B, contract_id=BUYER, include_balance=True)
        data = self.auth.metronome.return_value["data"]
        start = "1970-01-01T00:00:00Z"
        data.update(starting_at=start, scheduled_charges=[], transitions=[], usage_filter=[],
                    usage_statement_schedule=dict(frequency="MONTHLY", billing_anchor_date=start))
        rate = dict(rate_type="FLAT", price=1,
                    credit_type=dict(name="AUD", id="876f700e-bb2a-48d4-85e6-aa30f23fa150"))
        active = dict(product_id=product, rate_card_id=reader.CARD, entitled=True, starting_at=start, list_rate=rate)
        response = dict(data=[active])
        def read():
            call.side_effect = [dict(data=dict(id=reader.CARD)), dict(data=data), response]
            with mock.patch.object(reader, "_key", return_value="synthetic"):
                return reader.metronome("/v2/contracts/get", query)
        self.assertEqual(read()["data"], data)
        self.assertEqual(call.call_args.args[-1]["selectors"], [{"product_id": product}])
        with mock.patch.dict(query, customer_id=BUYER), mock.patch.dict(data, customer_id=BUYER):
            self.assertRaises(Refused, read)
        for obj, change in [(data["usage_statement_schedule"], dict(frequency="Monthly")),
                            (data["usage_statement_schedule"], dict(billing_anchor_date="2026-13-01T00:00:00Z")),
                            (reader.pin, dict(metric=BUYER)), (data, dict(customer_id=BUYER)),
                            (data, dict(recurring_credits=[{}])), (data, dict(usage_filter=[{}])),
                            (self.commit, dict(invoice_contract=BUYER)), (rate, dict(price=True)),
                            (rate, dict(price=2)), (active, dict(entitled=False)), (response, dict(cursor="more")),
                            (active, dict(override_rate=dict(rate, price=2))),
                            (active, dict(ending_before="1970-01-01T00:19:59Z"))]:
            with self.subTest(field=list(change)), mock.patch.dict(obj, change):
                self.assertRaises(Refused, read)

    def test_meter_reservation_is_exact(self):
        r.verify_trial_box("cmanat", "cmanat", True)
        r.verify_trial_box("cmanat", "b12345", False)
        self.assertRaises(Refused, r.verify_trial_box, "cmanat", "b12345", True)
        self.assertRaises(Refused, r.verify_trial_box, "cmanat", "cmanat", False)
        self.assertRaises(Refused, r.verify_trial_box, "c2t2pv", "cmanat", True)

    def test_same_hold_after_restart_and_no_rebinding(self):
        self.assertEqual(self.admit(self.w)[2], ORDER_B)
        self.assertEqual(self.admit(self.restart(), self.box)[2], ORDER_B)
        self.assertRaises(Refused, self.admit, self.w, "b11111")
        self.charge["id"] = "ch_other"
        self.assertRaises(Refused, self.admit, self.w, self.box)
        self.auth.pin["hold_e8"] = 1818000001
        self.assertRaises(Refused, self.restart)

    def test_no_grant_on_unverified_or_insufficient_receipt(self):
        for obj, key, bad in ((self.charge, "disputed", True), (self.charge, "refunded", True),
                              (self.session, "livemode", True), (self.commit, "balance", "0.89"),
                              (self.commit, "name", "other"), (self.commit, "type", "POSTPAID")):
            with mock.patch.dict(obj, {key: bad}):
                self.assertRaises(Refused, self.admit, self.w, self.box)
        self.auth.cleanup_ready.return_value = False
        self.assertRaises(Refused, self.admit, self.w, self.box)
        self.assertEqual(self.w._row(), (None, None, None, None))

    def test_unfinished_build_expires_without_order_progress_or_billing_apis(self):
        self.admit(self.w, self.box)
        self.auth.stripe.side_effect = TimeoutError
        self.w.expire()
        self.auth.ensure_removal.assert_not_called()
        self.now.return_value = 1200
        self.auth.ensure_removal.side_effect = [TimeoutError(), False, True]
        self.assertRaises(TimeoutError, self.restart().expire)
        self.assertRaises(Refused, self.restart().expire)
        self.restart().expire()
        self.assertEqual(self.auth.ensure_removal.call_args_list, [mock.call(self.w.binding, self.box, ORDER_B)] * 3)
        self.now.return_value = 1199
        self.assertRaises(Refused, self.w.check_active, ORDER_B, self.box)

    def test_owner_removal_wins_unique_row_before_deadline_fence(self):
        self.admit(self.w, self.box)
        self.now.return_value = 1200
        self.auth.ensure_removal.return_value = True
        self.w.expire()
        winner = dict(removal_id=REMOVAL, account_id="cmanat", order_id=ORDER_A, requested_by=BUYER,
                      box_id=self.box, sku="personal", sandbox=True, funding="prepaid", state="requested")
        for bad in ([], [winner, winner], [{**winner, "requested_by": "target2-expiry"}],
                    [{**winner, "account_id": "c2t2pv"}], [{**winner, "order_id": ORDER_B}]):
            self.auth.api.removals.return_value = bad
            self.assertRaises(Refused, self.w.verify_stop, self.w.binding, ORDER_B, self.box, REMOVAL)
            self.assertEqual(self.w._row()[2], ORDER_B)
        self.auth.api.removals.return_value = [winner]
        self.assertTrue(self.w.verify_stop(self.w.binding, ORDER_B, self.box, REMOVAL))
        self.assertEqual(self.restart()._row()[2], REMOVAL)
        self.assertRaises(Refused, self.w.verify_stop, self.w.binding, ORDER_B, self.box, ORDER_B)

    def test_no_second_removal_after_owner_stop_or_uncertain_settlement(self):
        self.admit(self.w, self.box)
        self.assertTrue(self.w.verify_stop(self.w.binding, ORDER_B, self.box, REMOVAL))
        self.assertRaises(Refused, self.admit, self.w, self.box)
        self.now.return_value = 1200
        self.auth.ensure_removal.return_value = True
        self.w.expire()
        self.auth.ensure_removal.assert_called_once_with(self.w.binding, self.box, REMOVAL)
        self.auth.reconciled.side_effect = [False, True]
        self.assertRaises(Refused, self.w.settle_stop, ORDER_A, self.box, REMOVAL)
        self.assertTrue(self.restart().settle_stop(ORDER_A, self.box, REMOVAL))
        self.restart().expire()
        self.assertEqual(self.auth.ensure_removal.call_count, 1)


    def partial(self):
        self.admit(self.w, self.box)
        self.now.return_value = 1200
        a = self.auth
        a.ensure_removal.return_value = True
        a.finish_partial.return_value = a.reconciled.return_value = True
        self.ask_delete = dict(account="cmanat", order_id=ORDER_A, removal_id=ORDER_B, build=r.STANDARD, box=self.box)
        self.approval = dict(target=self.ask_delete, provider_id="123", retired_commit=MERGE, authorized=True,
                             retired=True, writer_fenced=True, create_reconciled=True, backup_preserved=True,
                             no_assignment=True, no_hold=True, halt_clear=True, provider_bound=True, exclusive=True)
        a.partial.return_value = self.approval
        prefix = 'module.gateway["b4x9tz"].'
        target = {**change(prefix + "module.host.linode_instance.gateway", ["delete"], "linode_instance",
                           {"id": "123", "label": "prod-gw-b4x9tz-01"}), "mode": "managed"}
        bucket = change(r.bucket_address(self.box, r.STANDARD), ["delete"], r.BUCKET, {"name": "b4x9tz-gw-backups"})
        self.stack = r.box_state(self.box)
        self.tofu = FakeTofu({self.stack: [{"resource_changes": [target, bucket]}, {"resource_changes": [target]}]})
        self.progress = mock.Mock()
        self.progress.trial_claim.return_value = True
        self.progress.load.return_value = dict(order=order(livemode=False, account_id="cmanat"), build=r.STANDARD,
            box=self.box, cut=LATER_CUT, test_candidate=LATER_CUT, trial_hold=ORDER_B, stage=6, done=[4, 5])
        self.deps = dict(state=self.dir.name, progress=self.progress, lease=lambda name: name,
                         release=mock.Mock(), provider_witness=mock.Mock(return_value="verified"),
                         checkout=lambda sha, data: contextlib.nullcontext(self.dir.name), tofu=self.tofu)

    def test_single_remote_dispatch_survives_lost_ack_and_fresh_runner(self):
        self.partial()
        ask = dict(self.ask_delete, box="cmanat")
        state = dict(self.progress.load.return_value, box="cmanat", halted=True)
        row = dict(order_id=ORDER_A, runner=dict(box_id="cmanat", stage=6, state="halted"),
                   progress=r.seal(KEY, ORDER_A, state))
        api = mock.Mock(base="https://platform.example")
        api.order.return_value = row
        def commit(method, url, headers, payload):
            self.assertEqual(payload["previous"], row["progress"])
            row["progress"] = r.TRIAL_CLAIM_PREFIX + payload["next"]
            raise TimeoutError
        api.call.side_effect = commit
        def claim(dispatch=True, provider="123"):
            return r.Progress(api, KEY).trial_claim(ask, provider, MERGE, state, dispatch=dispatch)
        self.assertRaises(TimeoutError, claim)
        self.assertRaises(Refused, claim)
        self.assertTrue(claim(False))
        self.assertRaises(Refused, claim, False, "456")
        api.call.assert_called_once()
        sealed = row["progress"]
        self.assertRaises(Refused, r.unseal, KEY, ORDER_A, sealed[len(r.TRIAL_CLAIM_PREFIX):], True)
        self.assertRaises(Refused, r.unseal, KEY, ORDER_A, sealed.replace('"123"', '"456"'), True)

    def test_missing_built_receipt_never_falls_through_to_partial_removal(self):
        self.partial()
        self.progress.load.return_value.update(stage=9)
        api = self.deps["api"] = mock.Mock()
        api.trial_expiry.side_effect = ["not-built", "recorded"]
        self.assertRaises(r.Wait, r.sweep_prepaid_trial, self.restart(), self.deps)
        r.sweep_prepaid_trial(self.restart(), self.deps)
        self.assertEqual(api.trial_expiry.call_args_list, [mock.call(self.auth.pin, self.box, ORDER_B)] * 2)
        self.auth.partial.assert_not_called()
        self.progress.trial_claim.assert_not_called()

    def test_partial_expiry_retains_bucket_and_confirms_absence_before_settlement(self):
        self.partial()
        r.sweep_prepaid_trial(self.restart(), self.deps)
        r.sweep_prepaid_trial(self.restart(), self.deps)
        self.assertEqual(self.tofu.calls.count((self.stack, "state")), 1)
        self.assertEqual(self.tofu.calls.count((self.stack, "apply")), 1)
        self.assertEqual(self.progress.trial_claim.call_args_list, [
            mock.call(self.ask_delete, "123", MERGE, self.progress.load.return_value, dispatch=dispatch)
            for dispatch in (True, False)])
        self.deps["provider_witness"].assert_called_with(dict(self.ask_delete, trial_retirement=MERGE), "123", gone=True)
        self.assertEqual(self.w._row()[3], 1)

    def test_expiry_fences_before_waiting_for_build_and_excludes_completed_orders(self):
        self.partial()
        self.assertRaises(r.Wait, r.sweep_prepaid_trial, self.w, dict(self.deps, lease=lambda key: None))
        self.assertEqual(self.w._row()[2], ORDER_B)
        self.progress.load.return_value["done"].append(9)
        self.deps["api"] = mock.Mock()
        self.deps["api"].trial_expiry.return_value = "recorded"
        r.sweep_prepaid_trial(self.w, self.deps)
        self.assertFalse(self.tofu.calls)

    def test_expiry_rejects_changed_host_and_unverified_partial_state(self):
        self.partial()
        for k in ("authorized", "retired", "writer_fenced", "create_reconciled", "backup_preserved",
                  "no_assignment", "no_hold", "halt_clear", "provider_bound", "exclusive"):
            with mock.patch.dict(self.approval, {k: False}):
                self.assertRaises(Refused, r.sweep_prepaid_trial, self.w, self.deps)
        self.approval["provider_id"] = "456"
        self.assertRaises(Refused, r.sweep_prepaid_trial, self.w, self.deps)
        self.assertNotIn((self.stack, "state"), self.tofu.calls)
        self.assertNotIn((self.stack, "apply"), self.tofu.calls)

    def test_uncertain_partial_apply_requires_absence_without_reapply(self):
        self.partial()
        def lost(*args, **kw):
            result = self.tofu(*args, **kw)
            if args[2] == "apply":
                raise TimeoutError
            return result
        self.assertRaises(TimeoutError, r.sweep_prepaid_trial, self.w, dict(self.deps, tofu=lost))
        self.auth.reconciled.assert_not_called()
        for field, changed in (("provider_id", "456"), ("retired_commit", LATER_CUT)):
            with mock.patch.dict(self.approval, {field: changed}):
                self.assertRaises(Refused, r.sweep_prepaid_trial, self.restart(), self.deps)
                self.auth.finish_partial.assert_not_called()
        self.deps["provider_witness"].side_effect = Refused()
        self.assertRaises(Refused, r.sweep_prepaid_trial, self.restart(), self.deps)
        self.auth.reconciled.assert_not_called()
        self.deps["provider_witness"].side_effect = None
        r.sweep_prepaid_trial(self.restart(), self.deps)
        self.assertEqual(self.tofu.calls.count((self.stack, "apply")), 1)
        self.assertEqual(self.w._row()[3], 1)


class RetentionReview(unittest.TestCase):
    def test_gateway_replacement_and_failed_journal_do_not_lose_review(self):
        self.assertEqual(r.PREPAID_RETENTION_MS, 2592000000)
        row = dict(removal_id=REMOVAL, order_id=ORDER_A, account_id="cmanat", box_id="b4x9tz", removed_at=1000)
        issue = dict(number=17, title="Deploy: order runner — delete box b4x9tz of account cmanat",
                     body=r.removal_marker(REMOVAL), state="open")
        broken = dict(number=18, title="unrelated", body=r.removal_marker(ORDER_B), state="closed")
        writes = []

        def gh(method, path, payload=None):
            if "labels=" in path:
                return [broken, issue]
            if method == "GET":
                return dict(issue if path.endswith("/17") else broken)
            self.assertEqual((method, path), ("PATCH", f"/repos/{r.TRACKER}/issues/17"))
            writes.append(payload)
            issue.update(payload)
            raise TimeoutError("lost reply")

        api = mock.Mock(retention_reviews=[{**row, "removal_id": ORDER_B}, row])
        due = (1000 + 2592000000) * 1000000
        with mock.patch.object(time, "time_ns", return_value=due - 1):
            r.retention_tick({"gh": gh, "api": api})
            self.assertEqual(writes, [])
        with mock.patch.object(time, "time_ns", return_value=due):
            r.retention_tick({"gh": gh, "api": api})
            api.report_removal.assert_not_called()
            self.assertEqual(len(writes), 1)
            self.assertTrue(issue["title"].startswith("Review retained backup"))
            self.assertEqual(issue["state"], "open")
        # A replacement gateway starts with no local files and finds the same durable receipt.
        issue["state"] = "closed"
        other = mock.Mock(retention_reviews=[row])
        with mock.patch.object(time, "time_ns", return_value=due + 86400000000000):
            r.retention_tick({"gh": gh, "api": other})
        other.report_removal.assert_called_once_with(REMOVAL, "removed", 9)
        self.assertEqual(len(writes), 1)
        self.assertEqual(issue["state"], "closed")


class RemoveBox(unittest.TestCase):
    def test_require_provider_404_and_complete_inventory(self):
        for build, identity, field in [(r.STANDARD, "42", "data"), ("team-cloud", ORDER_B, "instances"),
                                       ("team-server", ORDER_B, "bare_metals")]:
            ask = dict(build=build, box="c7k2mq", removal_id=REMOVAL)
            row = dict(id=42 if field == "data" else identity, label="prod-gw-c7k2mq-01")
            detail = row if field == "data" else {field[:-1]: row}
            missing = (404, {"errors": [{"reason": "Not found"}]} if field == "data" else {"error": "not found"})
            listing = {field: [], "meta": {"links": {"next": ""}, "total": 0}, "results": 0, "page": 1, "pages": 1}
            def proof(*replies, gone=True):
                return r.provider_witness(ask, identity, gone=gone, get=mock.Mock(side_effect=replies),
                                          reader=lambda _: "fixture")
            self.assertEqual(proof((200, detail), gone=False), proof(missing, (200, listing)))
            for replies in [((200, detail),), ((403, {}),), (TimeoutError(),), ((404, {}),),
                            ((404, {"errors": True, "error": "access denied"}), (200, listing)),
                            (missing, (200, dict(listing, pages=2, meta={"links": {"next": "more"}, "total": 0}))),
                            (missing, (200, dict(listing, **{field: [row]}, results=1, meta={"links": {"next": ""}, "total": 1})))]:
                with self.assertRaises(Refused):
                    proof(*replies)

    def deps(self, gh, tofu, api, sub=None, owner=True):
        self.cancelled, self.ran = [], []
        sub = {"id": "sub_12345678", **(sub or {"status": "active", "metadata": {"order_id": ORDER_A}})}

        def cancel(sid):
            self.cancelled.append(sid)
            sub["status"] = "canceled"

        def checkout(sha):
            import contextlib

            @contextlib.contextmanager
            def tree():
                yield f"/tree/{sha}"
            return tree()

        return {"api": api, "gh": gh, "tofu": tofu, "state": tempfile.mkdtemp(),
                "retire_router": mock.Mock(),
                "provider_witness": mock.Mock(return_value="fixture"),
                "stripe": lambda path: sub, "owner": lambda account, uid: owner and (account, uid) == ("c7k2mq", OWNER_UID),
                "cancel": cancel,
                "gateway": lambda mode, box, sha: self.ran.append((mode, box, sha)),
                "checkout": checkout}

    def test_prepaid_removal_rechecks_scope_and_never_cancels_a_subscription(self):
        gh = FakeGitHub()
        box = "c7k2mq"
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = r.emit(box, {box: {"agent_name": "Acme", "order": ORDER_A}})
        console = {"resource_changes": [change(r.CLAWS_KV, ["update"], "cloudflare_workers_kv",
                    {"value": json.dumps([{"name": box, "account": box}])}, {"value": "[]"})]}
        host = {**change('module.gateway["c7k2mq"].module.host.linode_instance.gateway', ["delete"],
                         "linode_instance", {"id": "12345", "label": "prod-gw-c7k2mq-01"}), "mode": "managed"}
        tofu = FakeTofu({"tofu/customers@box-c7k2mq": [{"resource_changes": [host]}], "tofu/console": [console]})
        deps = self.deps(gh, tofu, RemovalAPI())
        trial = mock.Mock()
        trial.pin = dict(hold=ORDER_B)
        deps["retire_router"] = lambda *args: self.fail("retired the shared router")
        trial.verify_stop.return_value = trial.settle_stop.return_value = True
        original = deps["checkout"]
        deps.update(prepaid_trial=trial, candidate=lambda o: LATER_CUT, progress=mock.Mock(), gateway=mock.Mock(),
                    main=lambda: MERGE if gh.merged else MAIN, removal_server=lambda *args: "12345",
                    stripe=mock.Mock(side_effect=AssertionError), sandbox_cancel=mock.Mock(side_effect=AssertionError),
                    checkout=mock.Mock(side_effect=lambda code, data=None: original(code)))
        state = {"order": order(livemode=False, buyer_uid=OWNER_UID), "test_candidate": LATER_CUT, "cut": LATER_CUT,
                 "trial_hold": ORDER_B, "box": box, "build": "standard", "done": [9]}
        pending = removal_row(sandbox=True, sku="personal", funding="prepaid")
        del pending["subscription_id"]
        for bad in ({"box": "b4x9tz"}, {"done": [4]}, {"cut": CUT}, {"test_subscription": SUB}):
            deps["progress"].load.return_value = {**state, **bad}
            self.assertRaises(Refused, r.remove_box, dict(pending), deps, MAIN)
        deps["progress"].load.return_value = state
        trial.verify_stop.return_value = False
        self.assertRaises(Refused, r.remove_box, dict(pending), deps, MAIN)
        deps["gateway"].assert_not_called()
        trial.verify_stop.return_value = True
        r.remove_box(pending, deps, MAIN)
        deps["gateway"].assert_called_once_with("backup-now", box, LATER_CUT, MAIN)
        trial.settle_stop.assert_called_once_with(ORDER_A, box, REMOVAL)
        trial.private_route.assert_called_once_with(ORDER_B, box, "retired")
        deps["sandbox_cancel"].assert_not_called()
        deps["stripe"].assert_not_called()
        self.assertEqual(self.cancelled, [])

    def test_sandbox_delete_retries_use_the_build_cut_and_never_live_billing(self):
        for status in ("active", "canceled"):
            gh = FakeGitHub()
            gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
            before = [{"name": "c7k2mq", "account": "c7k2mq"}, {"name": "b4x9tz", "account": "c7k2mq"}]
            console = {"resource_changes": [change(r.CLAWS_KV, ["update"], "cloudflare_workers_kv",
                                                   {"value": json.dumps(before)}, {"value": json.dumps(before[1:])})]}
            tofu = FakeTofu({"tofu/customers@box-c7k2mq": [delete_plan(bucket=False)],
                             "tofu/console": [console]})
            deps = self.deps(gh, tofu, RemovalAPI())
            sub = subscription(id=SUB, livemode=False, status=status)
            def cancel(sid):
                self.assertEqual(sid, SUB)
                sub["status"] = "canceled"
                return sub
            state = {"order": order(livemode=False), "test_candidate": LATER_CUT, "cut": LATER_CUT,
                     "test_subscription": SUB, "box": "c7k2mq", "done": [9]}
            original = deps["checkout"]
            deps.update(candidate=lambda o: LATER_CUT, progress=mock.Mock(), gateway=mock.Mock(),
                        main=lambda: MERGE if gh.merged else MAIN, removal_server=lambda *args: "original",
                        stripe=lambda path: self.fail("sandbox recheck reached live Stripe"),
                        sandbox_reader=lambda path: sub, sandbox_cancel=mock.Mock(side_effect=cancel),
                        checkout=mock.Mock(side_effect=lambda code, data=None: original(code)))
            deps["progress"].load.return_value = state
            r.remove_box(removal_row(sandbox=True, sku="personal", subscription_id=SUB), deps, MAIN)
            deps["gateway"].assert_called_once_with("backup-now", "c7k2mq", LATER_CUT, MAIN)
            self.assertEqual(deps["checkout"].call_args_list[:2],
                             [mock.call(LATER_CUT, data=MAIN), mock.call(LATER_CUT, data=MERGE)])
            deps["retire_router"].assert_called_once_with("c7k2mq", "c7k2mq")
            self.assertEqual(deps["sandbox_cancel"].call_count, int(status == "active"))
            self.assertEqual(self.cancelled, [])

    def test_impossible_progress_never_skips_backup(self):
        for pending in (removal_row(stage=5), removal_row(state="removing", stage=5),
                        removal_row(state="removing", stage=0)):
            gh = FakeGitHub()
            gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
            deps = self.deps(gh, FakeTofu({}), RemovalAPI())
            with self.assertRaises(Refused):
                r.remove_box(pending, deps, MAIN)
            self.assertEqual((self.ran, self.cancelled, gh.pr), ([], [], None))

    def test_rechecks_after_backup_and_review_before_effects(self):
        for phase in ("backup", "review", "owner", "withdrawn", "provider"):
            gh = FakeGitHub()
            gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
            stack = "tofu/customers@box-c7k2mq"
            tofu = FakeTofu({stack: [delete_plan(), delete_plan(bucket=False)]})
            pending = removal_row()
            api = RemovalAPI([pending])
            deps = self.deps(gh, tofu, api)
            deps.update(lease=lambda key: key, halt=os.path.join(deps["state"], "HALT"),
                        main=lambda: MERGE if gh.merged else MAIN)
            if phase == "backup":
                deps["gateway"] = lambda *args: setattr(api, "latch", "manual")
            elif phase == "owner":
                deps["gateway"] = lambda *args: deps.update(owner=lambda *args: False)
            elif phase == "withdrawn":
                deps["gateway"] = lambda *args: api.rows_removal.clear()
            elif phase == "provider":
                def witness(*args, **kwargs):
                    api.latch = "manual"
                    return "fixture"
                deps["provider_witness"] = witness
            else:
                def plan(*args, **kwargs):
                    api.latch = "manual"
                    return tofu(*args, **kwargs)
                deps["tofu"] = plan
            with self.subTest(phase=phase), self.assertRaises(Refused):
                r.remove_box(pending, deps, MAIN)
            self.assertEqual(self.cancelled, ["sub_12345678"] if phase in ("review", "provider") else [])
            self.assertFalse(any(op in ("apply", "state") for _, op in tofu.calls))

    def test_pre_backup_provider_identity_must_match_plan(self):
        self.assertEqual(r.removal_provider_id({"linode_id": 42}, r.STANDARD), "42")
        self.assertEqual(r.removal_provider_id({"server_id": ORDER_B}, "team-cloud"), ORDER_B)
        for bad in ({}, {"server_id": ORDER_B, "linode_id": 42}, {"server_id": "unknown"}):
            with self.assertRaises(Refused):
                r.removal_provider_id(bad, "team-cloud")
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
        stack = "tofu/customers@box-c7k2mq"
        tofu = FakeTofu({stack: [delete_plan(identity="replacement")]})
        deps = self.deps(gh, tofu, RemovalAPI())
        deps["removal_server"] = lambda *args: "original"
        with self.assertRaisesRegex(Refused, "original removal target"):
            r.remove_box(removal_row(), deps, MAIN)
        self.assertFalse(any(op in ("apply", "state") for _, op in tofu.calls))

    def test_pool_prioritises_removal_after_both_halt_checks(self):
        api = RemovalAPI([removal_row()])
        api.rows = [row()]
        with tempfile.TemporaryDirectory() as state, mock.patch.object(r, "remove_box") as remove:
            halt = Path(state, "HALT")
            deps = {"api": api, "halt": halt}
            api.latch = "manual"
            self.assertEqual(r.tick(deps, None, MAIN, pool=True), 1)
            api.latch = None
            halt.touch()
            self.assertEqual(r.tick(deps, None, MAIN, pool=True), 1)
            remove.assert_not_called()
            halt.unlink()
            self.assertEqual(r.tick(deps, None, MAIN, pool=True), 0)
            remove.assert_called_once()

    def test_waiting_removal_does_not_starve_orders(self):
        api = RemovalAPI([removal_row()])
        seen = mock.Mock()
        deps = {"api": api, "halt": "/unused", "progress": seen}
        with mock.patch.object(r, "remove_box", side_effect=r.Wait("pending")), \
                mock.patch.object(r, "resize_tick", return_value=0):
            self.assertEqual(r.tick(deps, None, MAIN, pool=True), 0)
        seen.seen.assert_called_once_with([])

    def test_uncertain_apply_never_repeats_even_with_a_fresh_worker(self):
        moved, _ = r.render_removal(team_file(), "c7k2mq", "c7k2mq", ORDER_A, REMOVAL)
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = moved
        stack = "tofu/customers@box-c7k2mq"
        tofu = FakeTofu({stack: [delete_plan(bucket=False), delete_plan(bucket=False)]})
        calls = []

        def lost(dest, name, *args, **kwargs):
            if args[0] == "apply":
                calls.append(name)
                raise TimeoutError()
            return tofu(dest, name, *args, **kwargs)

        with tempfile.TemporaryDirectory() as folder:
            for expected in (TimeoutError, Refused):
                deps = self.deps(gh, lost, RemovalAPI(), sub={"status": "canceled", "metadata": {"order_id": ORDER_A}})
                deps["state"] = folder
                with self.assertRaises(expected):
                    r.remove_box(removal_row(stage=5, state="removing"), deps, MAIN)
            self.assertEqual(calls, [stack])

    def test_before_dispatch_retries_must_keep_the_original_target(self):
        ask = {"account": "c7k2mq", "box": "c7k2mq", "order_id": ORDER_A,
               "removal_id": REMOVAL, "build": "team-cloud"}
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(Refused, "missing original"):
                r.removal_fence(folder, ask, "original", resume=True)
            r.removal_fence(folder, ask, "original")
            r.removal_fence(folder, ask, "original", resume=True)
            for other, identity in ((ask, "replacement"), (dict(ask, order_id=ORDER_B), "original")):
                with self.assertRaises(Refused):
                    r.removal_fence(folder, other, identity)

    def test_agent_shared_or_payg_asks_cannot_enter_subscription_removal(self):
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
        for extra in ({"agent_id": "only-agent"}, {"shared": True}, {"generation": 2},
                      {"billing": "payg"}, {"subscription_id": None}, {"state": "removed"}):
            deps = self.deps(gh, FakeTofu({}), RemovalAPI())
            with self.subTest(extra=extra), self.assertRaises(Refused):
                r.remove_box(removal_row(**extra), deps, MAIN)
            self.assertEqual((self.ran, self.cancelled, gh.pr), ([], [], None))

    def test_stale_lease_and_failed_read_never_dispatch(self):
        for result in ([], [removal_row(state="halted")], TimeoutError()):
            api = RemovalAPI()
            api.removals = mock.Mock(side_effect=[[removal_row()], result])
            released = []
            deps = {"api": api, "lease": lambda key: key, "release": released.append}
            with mock.patch.object(r, "remove_box") as dispatch:
                r.removal_tick(deps, MAIN)
                dispatch.assert_not_called()
            self.assertEqual(len(released), 2)
            self.assertEqual(api.removal_reports, [])

    def test_failed_journal_does_not_lose_the_stop_or_last_completed_stage(self):
        api = RemovalAPI([removal_row()])
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
        deps = self.deps(gh, FakeTofu({}), api)
        with mock.patch.object(r, "comment", side_effect=TimeoutError()):
            self.assertEqual(r.removal_tick(deps, MAIN), 1)
        self.assertEqual(api.removal_reports[-1], ("halted", 3))

    def test_ambiguous_empty_state_and_host_after_stage_six_require_reconciliation(self):
        moved, _ = r.render_removal(team_file(), "c7k2mq", "c7k2mq", ORDER_A, REMOVAL)
        for stage, plans in ((5, []), (6, [delete_plan()])):
            gh = FakeGitHub()
            gh.files[(MAIN, "customers/c7k2mq.yaml")] = moved
            tofu = FakeTofu({"tofu/customers@box-c7k2mq": plans})
            api = RemovalAPI()
            deps = self.deps(gh, tofu, api, sub={"status": "canceled", "metadata": {"order_id": ORDER_A}})
            with self.assertRaisesRegex(Refused, "reconcile"):
                r.remove_box(removal_row(stage=stage, state="removing"), deps, MAIN)
            self.assertFalse(any(op in ("apply", "state") for _, op in tofu.calls))
            self.assertEqual(api.removal_reports, [("removing", stage)])

    def test_unconfirmed_cancellation_and_replacement_block_apply(self):
        for unconfirmed in (True, False):
            gh = FakeGitHub()
            gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
            stack = "tofu/customers@box-c7k2mq"
            tofu = FakeTofu({stack: [delete_plan(), delete_plan(bucket=False, identity="replacement")]})
            api = RemovalAPI()
            deps = self.deps(gh, tofu, api)
            if unconfirmed:
                deps["cancel"] = lambda sid: {"id": sid, "status": "canceled"}
            with self.assertRaisesRegex(Refused, "not confirmed" if unconfirmed else "host changed"):
                r.remove_box(removal_row(), deps, MAIN)
            if unconfirmed:
                self.assertEqual((tofu.calls, gh.pr), ([], None))
            self.assertNotIn((stack, "apply"), tofu.calls)
            self.assertNotIn(("removed", 8), api.removal_reports)

    def test_the_whole_delete(self):
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
        before = [{"name": "c7k2mq", "account": "c7k2mq"}, {"name": "b4x9tz", "account": "c7k2mq"}]
        console = {"resource_changes": [change(r.CLAWS_KV, ["update"], "cloudflare_workers_kv",
                                               {"value": json.dumps(before)}, {"value": json.dumps(before[1:])})]}
        tofu = FakeTofu({"tofu/customers@box-c7k2mq": [delete_plan(), delete_plan(bucket=False)],
                         "tofu/console": [console]})
        pending = removal_row()
        api = RemovalAPI([dict(pending)])
        deps = self.deps(gh, tofu, api)
        slept = []
        deps.update(soon_for=60, sleep=slept.append, lease=lambda name: name,
                    halt=os.path.join(deps["state"], "HALT"), main=lambda: MERGE if gh.merged else MAIN,
                    removal_server=lambda *args: "original")
        report = api.report_removal

        def update(rid, state, stage):
            report(rid, state, stage)
            api.rows_removal[0].update(state=state, stage=stage)

        api.report_removal = update
        pull = r.pull_request

        def pending_once(*args, **kwargs):
            if not slept:
                raise r.Soon("CI pending")
            return pull(*args, **kwargs)

        with mock.patch.object(r, "pull_request", side_effect=pending_once):
            r.remove_box(pending, deps, MAIN)
        deps["retire_router"].assert_called_once_with("c7k2mq", "c7k2mq")
        self.assertEqual([call.kwargs["gone"] for call in deps["provider_witness"].call_args_list], [False, True])
        self.assertEqual(slept, [10])
        self.assertEqual(self.ran, [("backup-now", "c7k2mq", MAIN)])
        self.assertEqual(self.cancelled, ["sub_12345678"])
        self.assertTrue(gh.merged)
        merged = gh.files[(MERGE, "customers/c7k2mq.yaml")]
        self.assertEqual(list(r.parse_full(merged, "c7k2mq")[1]), ["c7k2mq"])
        self.assertEqual(gh.pr["branch"], f"order-runner/removal-{REMOVAL}")
        cmds = [c for c in tofu.calls if c[0] == "tofu/customers@box-c7k2mq"]
        # The bucket leaves the state before the only apply.
        self.assertLess(cmds.index(("tofu/customers@box-c7k2mq", "state")),
                        cmds.index(("tofu/customers@box-c7k2mq", "apply")))
        self.assertEqual(sum(1 for c in cmds if c[1] == "apply"), 1)
        self.assertIn(("tofu/console", "apply"), tofu.calls)
        self.assertEqual(api.removal_reports[-1], ("removed", 8))
        # Nothing else of the box is touched after the delete: the order's commit in each tree.
        self.assertTrue(all(d == f"/tree/{MERGE}" for s, a, d in tofu.trees))

    def test_a_replay_after_the_merge_takes_no_second_backup_or_cancel(self):
        moved, _ = r.render_removal(team_file(), "c7k2mq", "c7k2mq", ORDER_A, REMOVAL)
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = moved
        tofu = FakeTofu({"tofu/customers@box-c7k2mq": [], "tofu/console": []},
                        listed=[{"name": "b4x9tz", "account": "c7k2mq"}])
        api = RemovalAPI()
        deps = self.deps(gh, tofu, api, sub={"status": "canceled", "metadata": {"order_id": ORDER_A}})
        deps["retire_router"].side_effect = [Refused("readback lost"), None]
        ask = dict(account="c7k2mq", box="c7k2mq", build="team-cloud", order_id=ORDER_A, removal_id=REMOVAL)
        for stage in (6, 7):
            with self.assertRaises(Refused):
                r.remove_box(removal_row(stage=stage, state="removing"), deps, MAIN)
        r.removal_fence(deps["state"], ask, ORDER_B)
        r.removal_fence(deps["state"], ask, ORDER_B, dispatch=True, witness="fixture")
        deps["provider_witness"].return_value = "changed"
        for stage in (6, 7):
            with self.assertRaises(Refused):
                r.remove_box(removal_row(stage=stage, state="removing"), deps, MAIN)
        deps["retire_router"].assert_not_called()
        deps["provider_witness"].return_value = "fixture"
        with self.assertRaises(Refused):
            r.remove_box(removal_row(stage=6, state="removing"), deps, MAIN)
        self.assertNotIn(("removed", 8), api.removal_reports)
        r.remove_box(removal_row(stage=6, state="removing"), deps, MAIN)
        self.assertEqual(deps["retire_router"].call_count, 2)
        self.assertEqual((self.ran, self.cancelled, gh.pr), ([], [], None))
        self.assertNotIn(("tofu/customers@box-c7k2mq", "apply"), tofu.calls)
        self.assertEqual(api.removal_reports[-1], ("removed", 8))

    def test_refuses_before_any_change(self):
        cases = {
            "not an Owner now": dict(owner=False),
            "another order in Stripe": dict(sub={"status": "active", "metadata": {"order_id": ORDER_B}}),
        }
        for name, kw in cases.items():
            with self.subTest(name):
                gh = FakeGitHub()
                gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
                tofu, api = FakeTofu({}), RemovalAPI()
                with self.assertRaises(Refused):
                    r.remove_box(removal_row(), self.deps(gh, tofu, api, **kw), MAIN)
                self.assertEqual((self.ran, self.cancelled, tofu.calls, gh.pr), ([], [], [], None))
        for name, row in {"a box of another order": removal_row(order_id=ORDER_B),
                          "a person-written file": removal_row(account_id="c0test", box_id="c0test")}.items():
            with self.subTest(name):
                gh = FakeGitHub()
                gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
                gh.files[(MAIN, "customers/c0test.yaml")] = "id: c0test\n"
                tofu, api = FakeTofu({}), RemovalAPI()
                with self.assertRaises(Refused):
                    r.remove_box(row, self.deps(gh, tofu, api), MAIN)
                self.assertEqual((self.ran, self.cancelled, tofu.calls), ([], [], []))

    def test_a_stop_is_reported_halted_and_other_work_goes_on(self):
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
        api = RemovalAPI([removal_row(requested_by="66666666-6666-4666-8666-666666666666"),
                          removal_row(removal_id="77777777-7777-4777-8777-777777777777", state="halted")])
        deps = self.deps(gh, FakeTofu({}), api)
        self.assertEqual(r.removal_tick(deps, MAIN), 1)
        self.assertEqual(api.removal_reports, [("halted", 1)])


class TofuAdmitsTheBucketStateRemove(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        PlatformTofuAdmitsOnlyTheRunnersCommands.setUpClass.__func__(cls)

    def allowed(self, *args):
        return PlatformTofuAdmitsOnlyTheRunnersCommands.allowed(self, *args)

    def test_only_the_own_box_bucket_in_its_own_state(self):
        ok = 'module.team_cloud["b4x9tz"].module.edge.cloudflare_r2_bucket.backups'
        self.assertTrue(self.allowed("tofu/customers@box-b4x9tz", "state", "rm", ok))
        for stack, address in (
                ("tofu/customers@box-b4x9tz", 'module.team_cloud["bzzzzz"].module.edge.cloudflare_r2_bucket.backups'),
                ("tofu/customers@box-b4x9tz", 'module.team_cloud["b4x9tz"].vultr_instance.gateway'),
                ("tofu/console", ok)):
            with self.subTest(stack=stack, address=address):
                self.assertFalse(self.allowed(stack, "state", "rm", address))
        self.assertFalse(self.allowed("tofu/customers@box-b4x9tz", "state", "mv", ok, ok))


RESIZE = "88888888-8888-4888-8888-888888888888"
SIZES = {
    "team": {"label": "Team", "build": "team-cloud", "price_state": "locked"},
    "team-plus": {"label": "Team Plus", "build": "team-cloud", "plan": "vx1-g-4c-16g-240s",
                  "grows_from": ["team"], "price_state": "locked"},
    "team-max": {"label": "Team Max", "build": "team-cloud", "plan": "vx1-m-4c-32g-240s",
                 "grows_from": ["team", "team-plus"], "price_state": "draft"},
}


def resize_row(**kw):
    row = {"resize_id": RESIZE, "account_id": "c7k2mq", "box_id": "c7k2mq", "order_id": ORDER_A,
           "to_sku": "team-plus", "subscription_id": "sub_12345678", "requested_by": OWNER_UID,
           "requested_at": 1, "state": "requested", "stage": 0}
    row.update(kw)
    return row


def team_sub(sku="team", **kw):
    sub = {"status": "active", "livemode": True, "metadata": {"order_id": ORDER_A}, "discounts": [],
           "items": {"data": [{"id": "si_12345678", "quantity": 1,
                               "price": {"id": "price_team0001", "lookup_key": sku, "metadata": {"sku": sku}}}]}}
    sub.update(kw)
    return sub


def plus_price(**kw):
    price = {"id": "price_plus0001", "lookup_key": "team-plus", "metadata": {"sku": "team-plus"},
             "livemode": True, "recurring": {"interval": "month"}}
    price.update(kw)
    return {"data": [price]}


def resize_plan(box="c7k2mq", before="vx1-m-2c-16g-120s", after="vx1-g-4c-16g-240s", extra=(), **more):
    host = {"plan": before, "region": "syd", "label": f"prod-gw-{box}-01", "ram": "16384 MB"}
    moved = dict(host, plan=after, **more)
    del moved["ram"]
    c = change(f'module.team_cloud["{box}"].vultr_instance.gateway', ["update"], "vultr_instance", host, moved)
    c["change"]["after_unknown"] = {"ram": True}
    return {"resource_changes": [c, *extra]}


class CatalogueSizes(unittest.TestCase):
    def test_the_catalogue_on_main_has_two_draft_team_sizes(self):
        catalogue = json.loads((REPO / r.CATALOGUE).read_text())
        for sku in ("team-plus", "team-max"):
            self.assertEqual(catalogue[sku]["price_state"], "draft")
            self.assertEqual(r.build_of(sku, catalogue), "team-cloud")
        self.assertEqual(r.plan_of("team", catalogue), "vx1-g-2c-8g-120s")
        self.assertEqual(r.plan_of("team-max", catalogue), "vx1-m-4c-32g-240s")
        with tempfile.TemporaryDirectory() as d:
            checkout(d, catalogue)
            r.load_catalogue(d)

    def test_a_size_grows_only_from_a_smaller_size_of_its_build(self):
        bad = {
            "down": dict(SIZES, team={**SIZES["team"], "grows_from": ["team-plus"]}),
            "other build": dict(SIZES, **{"team-plus": {**SIZES["team-plus"], "grows_from": ["personal"]}},
                                personal={"price_state": "locked"}),
            "unknown plan": dict(SIZES, **{"team-plus": {**SIZES["team-plus"], "plan": "vx1-huge"}}),
            "plan on a build with none": dict(SIZES, personal={"price_state": "locked", "plan": "vx1-g-4c-16g-240s"}),
        }
        for name, catalogue in bad.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as d:
                checkout(d, catalogue)
                with self.assertRaises(Refused):
                    r.load_catalogue(d)

    def test_a_new_order_of_a_bigger_size_writes_its_plan_line(self):
        _, text, _ = r.render_file(order(sku="team-plus"), None, set(), lambda: "aaaaa", "team-cloud",
                                   r.plan_of("team-plus", SIZES))
        self.assertIn('    build: "team-cloud"\n    plan: "vx1-g-4c-16g-240s"\n', text)
        self.assertEqual(r.parse(text, "c7k2mq")["c7k2mq"]["plan"], "vx1-g-4c-16g-240s")
        # The first size has no plan line: its file is byte for byte as before.
        _, small, _ = r.render_file(order(sku="team"), None, set(), lambda: "aaaaa", "team-cloud",
                                    r.plan_of("team", SIZES))
        self.assertNotIn("plan:", small)

    def test_the_parser_refuses_a_plan_line_the_build_does_not_have(self):
        good = team_file({"c7k2mq": {"agent_name": "Acme", "order": ORDER_A, "build": "team-cloud",
                                     "plan": "vx1-m-4c-32g-240s"}})
        for bad in (good.replace("vx1-m-4c-32g-240s", "vx1-g-2c-8g-120s"),
                    good.replace("vx1-m-4c-32g-240s", "vx1-huge"),
                    team_file({"c7k2mq": {"agent_name": "Acme", "order": ORDER_A, "plan": "vx1-g-4c-16g-240s"}})):
            with self.subTest(bad=bad), self.assertRaises(Refused):
                r.parse(bad, "c7k2mq")


class ResizePlans(unittest.TestCase):
    def test_one_in_place_update_of_the_host_plan(self):
        self.assertEqual(r.check_resize_plan(resize_plan(), "c7k2mq", "team-cloud", "vx1-g-4c-16g-240s"),
                         'module.team_cloud["c7k2mq"].vultr_instance.gateway')

    def test_refuses_down_another_value_or_another_change(self):
        cases = {
            "down": resize_plan(before="vx1-m-4c-32g-240s", after="vx1-g-4c-16g-240s"),
            "another value": resize_plan(region="ewr"),
            "a replace": {"resource_changes": [dict(resize_plan()["resource_changes"][0],
                                                    change={**resize_plan()["resource_changes"][0]["change"],
                                                            "actions": ["delete", "create"]})]},
            "another change": resize_plan(extra=[change('module.team_cloud["c7k2mq"].vultr_block_storage.worktrees',
                                                        ["update"], "vultr_block_storage", {}, {})]),
            "another box": resize_plan(box="bzzzzz"),
        }
        for name, plan in cases.items():
            with self.subTest(name), self.assertRaises(Refused):
                r.check_resize_plan(plan, "c7k2mq", "team-cloud", "vx1-g-4c-16g-240s")


class ResizeAPI(FakeAPI):
    def __init__(self, resizes=()):
        super().__init__()
        self.rows_resize = list(resizes)
        self.resize_reports = []

    def removals(self):
        return []

    def resizes(self):
        return self.rows_resize

    def report_resize(self, rid, state, stage):
        self.resize_reports.append((state, stage))


class ResizeBox(unittest.TestCase):
    def deps(self, gh, tofu, api, sub=None, owner=True, price=None, catalogue=None):
        self.changed, self.asked = [], []
        sub = sub or team_sub()
        root = tempfile.mkdtemp()
        checkout(root, catalogue or SIZES)

        def stripe(path):
            self.asked.append(path)
            return price or plus_price() if path.startswith("/v1/prices") else sub

        def tree(sha):
            import contextlib

            @contextlib.contextmanager
            def at():
                yield f"/tree/{sha}"
            return at()

        return {"api": api, "gh": gh, "tofu": tofu, "state": tempfile.mkdtemp(), "stripe": stripe,
                "owner": lambda account, uid: owner and (account, uid) == ("c7k2mq", OWNER_UID),
                "resize": lambda *a: self.changed.append(a), "checkout": tree, "root": lambda: root}

    def run_resize(self, row, deps):
        r.resize_box(row, deps, MAIN, deps["root"])

    def test_the_whole_resize(self):
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
        tofu = FakeTofu({"tofu/customers@box-c7k2mq": [resize_plan()]})
        api = ResizeAPI()
        self.run_resize(resize_row(), self.deps(gh, tofu, api))
        self.assertEqual(self.changed, [("sub_12345678", "si_12345678", "price_plus0001", RESIZE)])
        self.assertEqual(gh.pr["branch"], f"order-runner/resize-{RESIZE}")
        merged = gh.files[(MERGE, "customers/c7k2mq.yaml")]
        self.assertEqual(r.parse(merged, "c7k2mq")["c7k2mq"]["plan"], "vx1-g-4c-16g-240s")
        self.assertEqual(r.parse(merged, "c7k2mq")["b4x9tz"], {"agent_name": "Sales", "order": ORDER_B})
        self.assertEqual(sum(1 for c in tofu.calls if c[1] == "apply"), 1)
        self.assertNotIn("tofu/console", [c[0] for c in tofu.calls])
        self.assertEqual(api.resize_reports[-1], ("resized", 6))

    def test_a_replay_after_the_merge_charges_and_merges_nothing_again(self):
        grown = team_file({"c7k2mq": {"agent_name": "Acme", "order": ORDER_A, "build": "team-cloud",
                                      "plan": "vx1-g-4c-16g-240s"}})
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = grown
        tofu = FakeTofu({"tofu/customers@box-c7k2mq": []})
        api = ResizeAPI()
        self.run_resize(resize_row(stage=5), self.deps(gh, tofu, api, sub=team_sub("team-plus")))
        self.assertEqual((self.changed, gh.pr), ([], None))
        self.assertNotIn(("tofu/customers@box-c7k2mq", "apply"), tofu.calls)
        self.assertEqual(api.resize_reports[-1], ("resized", 6))

    def test_refuses_before_any_change(self):
        cases = {
            "not an Owner now": dict(owner=False),
            "another order in Stripe": dict(sub=team_sub(metadata={"order_id": ORDER_B})),
            "ends at the month end": dict(sub=team_sub(cancel_at_period_end=True)),
            "a staff grant's coupon": dict(sub=team_sub(discounts=[{"coupon": "free"}])),
            "a draft price in live mode": dict(catalogue=dict(SIZES, **{"team-plus": {**SIZES["team-plus"], "price_state": "draft"}})),
            "no one price of the size": dict(price={"data": []}),
            "a test price for a live box": dict(price=plus_price(livemode=False)),
        }
        for name, kw in cases.items():
            with self.subTest(name):
                gh = FakeGitHub()
                gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
                tofu, api = FakeTofu({}), ResizeAPI()
                with self.assertRaises(Refused):
                    self.run_resize(resize_row(), self.deps(gh, tofu, api, **kw))
                self.assertEqual((self.changed, tofu.calls, gh.pr), ([], [], None))
        rows = {"down": (resize_row(to_sku="team"), team_sub()),
                "a standard box": (resize_row(box_id="b4x9tz", order_id=ORDER_B), team_sub()),
                "a size the paid product does not grow to": (resize_row(to_sku="team-plus"), team_sub("team-max"))}
        for name, (row, sub) in rows.items():
            with self.subTest(name):
                gh = FakeGitHub()
                gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
                tofu, api = FakeTofu({}), ResizeAPI()
                with self.assertRaises(Refused):
                    self.run_resize(row, self.deps(gh, tofu, api, sub=sub))
                self.assertEqual((self.changed, tofu.calls), ([], []))

    def test_a_plan_that_is_not_the_resize_stops_after_the_merge(self):
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
        tofu = FakeTofu({"tofu/customers@box-c7k2mq": [resize_plan(region="ewr")]})
        with self.assertRaises(Refused):
            self.run_resize(resize_row(), self.deps(gh, tofu, ResizeAPI()))
        self.assertNotIn(("tofu/customers@box-c7k2mq", "apply"), tofu.calls)

    def test_a_stop_is_reported_halted_and_resume_lifts_it(self):
        gh = FakeGitHub()
        gh.files[(MAIN, "customers/c7k2mq.yaml")] = team_file()
        api = ResizeAPI([resize_row(requested_by="66666666-6666-4666-8666-666666666666")])
        deps = self.deps(gh, FakeTofu({}), api)
        self.assertEqual(r.resize_tick(deps, MAIN, deps["root"]), 1)
        self.assertEqual(api.resize_reports, [("halted", 1)])
        api.rows_resize = [resize_row(state="halted", stage=3)]

        def missing(order_id):
            raise r.HTTPError(404)
        api.order = missing
        self.assertIn("goes on", r.resume(deps, RESIZE))
        self.assertEqual(api.resize_reports[-1], ("resizing", 3))


class StripeResizer(unittest.TestCase):
    def test_one_item_moves_with_the_prorated_part_charged_now(self):
        calls = []
        change = r.stripe_resizer("rk_x", call=lambda *a, **k: calls.append((a, k)) or {})
        change("sub_12345678", "si_12345678", "price_plus0001", RESIZE)
        (method, url, headers, body), kw = calls[0]
        self.assertEqual((method, url, kw), ("POST", f"{r.STRIPE}/v1/subscriptions/sub_12345678", {"form": True}))
        self.assertEqual(body["proration_behavior"], "always_invoice")
        self.assertEqual(body["payment_behavior"], "error_if_incomplete")
        self.assertEqual(headers["Idempotency-Key"], f"order-runner-resize-{RESIZE}")

    def test_a_read_only_key_or_a_declined_card_stops_with_a_reason(self):
        for status, words in ((403, "Subscriptions write"), (402, "could not charge")):
            def refuse(*a, **k):
                raise r.HTTPError(status)
            with self.subTest(status), self.assertRaisesRegex(Refused, words):
                r.stripe_resizer("rk_x", call=refuse)("sub_12345678", "si_12345678", "price_plus0001", RESIZE)

if __name__ == "__main__":
    unittest.main()
