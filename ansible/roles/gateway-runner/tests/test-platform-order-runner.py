#!/usr/bin/env python3
"""Offline tests for platform-order-runner (account model 3.6). No credentials or provider.

Gate: an order builds at most one box, the runner writes and reads only its
own canonical file, a plan that changes anything but the new box is refused,
and the runner does not run while any gate is missing.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

FILES = Path(__file__).resolve().parent.parent / "files"
REPO = Path(__file__).resolve().parents[4]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


r = load("order_runner", FILES / "platform-order-runner")
Refused = r.Refused

ORDER_A = "11111111-1111-4111-8111-111111111111"
ORDER_B = "22222222-2222-4222-8222-222222222222"
BUYER = "33333333-3333-4333-8333-333333333333"
CATALOGUE = {"personal": {"price_state": "locked"}, "team-server": {"build": "team-server", "price_state": "locked"}}
TEAM = "team-server"


def order(**kw):
    base = {
        "order_id": ORDER_A, "account_id": "c7k2mq", "buyer_uid": BUYER, "sku": "personal",
        "agent_name": "Acme", "paid": True, "livemode": True,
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
            order(buyer_uid=None),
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

    def test_the_repository_catalogue_loads(self):
        catalogue, accounts = r.load_catalogue(str(REPO))
        self.assertIn("c0test", accounts)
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
        for catalogue, accounts in cases:
            with self.subTest(catalogue=catalogue, accounts=accounts), tempfile.TemporaryDirectory() as root:
                os.makedirs(os.path.join(root, "catalogue"))
                Path(root, r.CATALOGUE).write_text(json.dumps(catalogue))
                Path(root, r.TEST_ACCOUNTS).write_text(json.dumps(accounts))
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
        own = (REPO / "customers" / "c0test.yaml").read_text()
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
        refused = [
            (team_plan("b4x9tz"), "standard"),
            (box_plan("b4x9tz"), TEAM),
            (team_plan("b4x9tz", module="gateway"), TEAM),
            (team_plan("b4x9tz", [change('module.team_server["b4x9tz"].module.host.linode_instance.gateway', ["create"], "linode_instance")]), TEAM),
            (box_plan("b4x9tz", [change('module.gateway["b4x9tz"].vultr_bare_metal_server.gateway', ["create"], "vultr_bare_metal_server")]), "standard"),
            (team_plan("b4x9tz", [change('module.team_server["b4x9tz"].vultr_instance.x', ["create"], "vultr_instance")]), TEAM),
            (team_plan("b4x9tz"), "metal"),
        ]
        for plan, build in refused:
            with self.subTest(build=build), self.assertRaises(Refused):
                r.check_customers_plan(plan, "b4x9tz", build)

    def console(self, before, after, extra=()):
        return {"resource_changes": [
            change(r.CLAWS_KV, ["update"], "cloudflare_workers_kv", {"value": json.dumps(before)}, {"value": json.dumps(after)}),
            *extra,
        ]}

    def test_the_console_plan_adds_exactly_the_box(self):
        old = [{"name": "c0test", "hostname": "c0test.arcforge.space"}]
        new = {"name": "b4x9tz", "account": "c7k2mq", "hostname": "b4x9tz.arcforge.space"}
        r.check_console_plan(self.console(old, old + [new]), "b4x9tz", "c7k2mq")
        bad = [
            self.console(old, [new]),
            self.console(old, old + [new, {**new, "name": "b5y0v1"}]),
            self.console(old, old + [{**new, "account": "czzzzz"}]),
            self.console(old, old + [new], [change("cloudflare_workers_script.console", ["update"])]),
        ]
        for plan in bad:
            with self.subTest(plan=plan), self.assertRaises(Refused):
                r.check_console_plan(plan, "b4x9tz", "c7k2mq")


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
            self.assertTrue(any("backup-key minter" in x for x in reasons))
            for path in (r.ENABLED, r.RUNNER_API_TOKEN, r.STRIPE_KEY, r.TOFU):
                full = Path(root, path.lstrip("/"))
                full.parent.mkdir(parents=True, exist_ok=True)
                full.write_text("PLATFORM_TOFU_JOB=order-runner\n")
            reasons = r.preflight(root)
            self.assertFalse(any("not enabled" in x or "Stripe" in x or "platform-tofu" in x for x in reasons))
            # Not built yet: the preflight never passes in this version.
            self.assertTrue(reasons)
            halt = Path(root, r.HALT.lstrip("/"))
            halt.parent.mkdir(parents=True, exist_ok=True)
            halt.write_text("")
            self.assertTrue(any("halted" in x for x in r.preflight(root)))

    def test_no_argument_but_the_four_modes(self):
        self.assertEqual(r.main(["platform-order-runner"]), 2)
        self.assertEqual(r.main(["platform-order-runner", "run", "--order", ORDER_A]), 2)
        self.assertEqual(r.main(["platform-order-runner", "build"]), 2)

    def test_not_installed_until_activation(self):
        defaults = (FILES.parent / "defaults" / "main.yml").read_text()
        self.assertNotIn("platform-order-runner", defaults)


class PlatformTofuAdmitsOnlyTheRunnersCommands(unittest.TestCase):
    """platform-tofu's order-runner gate: four tofu commands, two stacks."""

    @classmethod
    def setUpClass(cls):
        text = (FILES / "platform-tofu").read_text()
        cls.fn = text.split("# >>> order-runner-args\n")[1].split("# <<< order-runner-args")[0]

    def allowed(self, *args):
        return subprocess.run(["bash", "-c", self.fn + 'order_runner_args "$@"', "x", *args]).returncode == 0

    def test_the_four_commands_on_the_two_stacks(self):
        plan = "/var/lib/platform-order-runner/order-1.tfplan"
        for stack in ("tofu/customers", "tofu/console"):
            for args in (["init", "-input=false", "-lockfile=readonly"],
                         ["init", "-input=false", "-lockfile=readonly", "-no-color"],
                         ["plan", "-input=false", "-out=" + plan],
                         ["show", "-json", plan],
                         ["apply", "-input=false", plan],
                         ["apply", "-input=false", "-no-color", plan]):
                with self.subTest(stack=stack, args=args):
                    self.assertTrue(self.allowed(stack, *args))

    def test_everything_else_is_refused(self):
        plan = "/var/lib/platform-order-runner/order-1.tfplan"
        cases = [
            ["tofu/estate", "show", "-json", plan],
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


if __name__ == "__main__":
    unittest.main()
