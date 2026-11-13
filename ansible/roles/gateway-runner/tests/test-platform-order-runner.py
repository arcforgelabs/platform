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
        service = (FILES / "platform-order-runner.service").read_text()
        self.assertIn(f"ConditionPathExists={r.ENABLED}", service)
        self.assertIn("platform-order-runner run\n", service)
        tasks = (FILES.parent / "tasks" / "order-runner.yml").read_text()
        self.assertIn("enabled: \"{{ platform_order_runner_enabled }}\"", tasks)
        # Root only: never in an operator's sudo list.
        self.assertNotIn("platform-order-runner", (FILES.parent / "defaults" / "main.yml").read_text().split("platform_mint_scripts:")[1].split("\n\n")[0])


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

    def __call__(self, method, path, body=None):
        self.calls.append((method, path))
        if method == "GET" and "/issues?labels=order-runner" in path:
            return self.issues
        if method == "POST" and path.endswith("/issues"):
            self.issues.append({"number": 900 + len(self.issues), "body": body["body"], "labels": body["labels"]})
            return {"number": self.issues[-1]["number"]}
        if method == "POST" and path.endswith("/comments"):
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
        if method == "GET" and path.startswith(f"/repos/{r.REPO}/pulls/77/files"):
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


class FakeAPI:
    def __init__(self, rows=()):
        self.rows, self.reports = list(rows), []

    def orders(self):
        return self.rows

    def report(self, order_id, state, stage, box=None):
        self.reports.append((order_id, state, stage, box))


def checkout(root, catalogue=None, files=None):
    Path(root, "catalogue").mkdir()
    Path(root, "catalogue/boxes.json").write_text(json.dumps(catalogue or CATALOGUE))
    Path(root, "catalogue/test-accounts.json").write_text(json.dumps(["c0test"]))
    Path(root, "catalogue/promotions.json").write_text(json.dumps({}))
    Path(root, "customers").mkdir()
    for name, text in (files or {}).items():
        Path(root, "customers", name).write_text(text)


def OWNER(account, uid):
    return (account, uid) == ("c7k2mq", BUYER)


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

    def test_the_stripe_path_names_only_the_subscription(self):
        seen = []
        r.verify_order(row(), lambda path: seen.append(path) or subscription(), OWNER, CATALOGUE, set())
        self.assertEqual(seen, [f"/v1/subscriptions/{SUB}?expand[]=latest_invoice&expand[]=discounts"])


class RunnerAPIClient(unittest.TestCase):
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


class ToMerge(unittest.TestCase):
    def deps(self, state, gh, api):
        picks = iter(["x4k9t"])
        return {"api": api, "gh": gh, "state": state, "stripe": lambda path: subscription(), "owner": OWNER,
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

    def test_an_order_already_on_main_needs_no_pull_request(self):
        account = r.emit("c7k2mq", {"c7k2mq": {"agent_name": "Acme", "order": ORDER_A}})
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root, files={"c7k2mq.yaml": account})
            gh = FakeGitHub()
            done = r.to_merge(row(), root, MAIN, self.deps(state, gh, FakeAPI()))
            self.assertEqual((done["box"], done["merge"]), ("c7k2mq", MAIN))
            self.assertFalse(any(p.endswith("/pulls") and m == "POST" for m, p in gh.calls))


class Tick(unittest.TestCase):
    def test_a_surprise_sets_the_halt_latch_and_reports_halted(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as state:
            checkout(root)
            api = FakeAPI([row()])
            deps = {"api": api, "gh": FakeGitHub(), "state": state, "halt": os.path.join(state, "HALT"),
                    "stripe": lambda path: subscription(status="canceled"), "owner": OWNER, "choose": lambda: "x4k9t"}
            self.assertEqual(r.tick(deps, root, MAIN), 1)
            self.assertTrue(os.path.exists(deps["halt"]))
            self.assertEqual(Path(deps["halt"]).read_text(), ORDER_A + "\n")
            self.assertEqual(api.reports[-1][:2], (ORDER_A, "halted"))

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
            deps = {"api": FakeAPI([row()]), "gh": FakeGitHub(ci="running"), "state": state,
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
    """Plans per stack: the first plan of each stack, then empty ones."""

    def __init__(self, plans):
        self.plans = {k: list(v) for k, v in plans.items()}
        self.saved, self.calls = {}, []

    def __call__(self, dest, stack, *args, out=False):
        self.calls.append((stack, args[0]))
        if args[0] == "plan":
            path = args[-1].removeprefix("-out=")
            queue = self.plans[stack]
            self.saved[path] = queue.pop(0) if queue else {"resource_changes": []}
        if args[0] == "show":
            return json.dumps(self.saved[args[-1]]).encode()
        return b""


class BuildBox(unittest.TestCase):
    BOX = "bx4k9t"

    def run_build(self, state_dir, tofu, gateway=lambda mode, box, sha: 0, backup=lambda box, dest: None, state=None):
        gh, api, kc = FakeGitHub(), FakeAPI(), []
        gh.issues.append({"number": 901, "body": r.record_marker(ORDER_A)})
        state = state or {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901}

        @contextlib.contextmanager
        def checkout(sha):
            self.assertEqual(sha, MERGE, "stages 4 and 5 plan at the merge commit")
            yield state_dir

        deps = {"api": api, "gh": gh, "state": state_dir, "checkout": checkout, "tofu": tofu,
                "keycloak_new_box": lambda *a: kc.append(a), "backup_key": backup, "gateway": gateway}
        return r.build_box(state, deps), gh, api, kc

    def test_every_stage_once_then_the_record_closes(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            ran = []
            state, gh, api, kc = self.run_build(d, tofu, gateway=lambda mode, box, sha: ran.append((mode, box, sha)) or 0)
            self.assertEqual(state["done"], [4, 5, 6, 7, 8, 9])
            self.assertEqual(kc, [("c7k2mq", self.BOX, BUYER)])
            self.assertEqual(ran, [("apply", self.BOX, MERGE), ("restore-test", self.BOX, MERGE)])
            self.assertEqual([c for c in tofu.calls if c[1] == "apply"], [(BOX_STATE, "apply"), ("tofu/console", "apply")])
            self.assertIn(("PATCH", f"/repos/{r.REPO}/issues/901"), gh.calls)
            self.assertEqual(api.reports[-1], (ORDER_A, "built", 9, self.BOX))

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
            # Stage 5 was applied but not recorded: its first plan is empty.
            tofu = FakeTofu({BOX_STATE: [], "tofu/console": []})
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
            saved = r.load_state(d, ORDER_A)
            self.assertEqual(saved["stage"], 8)
            self.assertNotIn(8, saved["done"])

    def test_stage_7_waits_for_an_attended_mint_then_goes_on(self):
        with tempfile.TemporaryDirectory() as d:
            key = os.path.join(d, "{box}-backup.env")
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            backup = lambda box, dest: r.attended_backup_key(box, dest, key)
            with self.assertRaises(r.Wait):
                _, gh, _, _ = self.run_build(d, tofu, backup=backup)
            saved = r.load_state(d, ORDER_A)
            self.assertEqual((saved["stage"], saved["done"]), (7, [4, 5, 6]))
            self.assertTrue(saved["asked_backup_key"])
            # A second tick asks no second time; then the operator mints the key.
            with self.assertRaises(r.Wait):
                self.run_build(d, tofu, backup=backup, state=saved)
            Path(key.format(box=self.BOX)).write_text("")
            state, gh, api, _ = self.run_build(d, tofu, backup=backup, state=r.load_state(d, ORDER_A))
            self.assertEqual(state["done"], [4, 5, 6, 7, 8, 9])
            self.assertEqual(api.reports[-1], (ORDER_A, "built", 9, self.BOX))

    def test_stage_8_sets_the_router_policy_once_before_the_role_run(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            order_seen, ran = [], []
            gh, api = FakeGitHub(), FakeAPI()
            gh.issues.append({"number": 901, "body": r.record_marker(ORDER_A)})

            @contextlib.contextmanager
            def checkout(sha):
                yield d

            deps = {"api": api, "gh": gh, "state": d, "checkout": checkout, "tofu": tofu,
                    "keycloak_new_box": lambda *a: None, "backup_key": lambda box, dest: None,
                    "router": lambda box, account, sku, dest: order_seen.append((box, account, sku)) or "policy set",
                    "gateway": lambda mode, box, sha: ran.append(mode) or 0}
            state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901}
            done = r.build_box(state, deps)
            self.assertEqual(order_seen, [(self.BOX, "c7k2mq", order()["sku"])])
            self.assertTrue(done["router_noted"])
            self.assertEqual(ran, ["apply", "restore-test"])

    def test_the_mint_ask_names_only_the_box_and_no_value(self):
        ask = r.mint_ask(self.BOX)
        self.assertIn(f"sudo mint-token mint {self.BOX}-gw-backups", ask)
        self.assertIn(f"/etc/arcforge/secrets/customers/{self.BOX}-backup.env", ask)
        self.assertIn("--bucket " + self.BOX + "-gw-backups", ask)

    def test_the_closing_record_gives_the_time_of_each_stage(self):
        with tempfile.TemporaryDirectory() as d:
            tofu = FakeTofu({BOX_STATE: [box_plan(self.BOX)], "tofu/console": [console_plan(self.BOX, "c7k2mq")]})
            clock = iter(range(1_800_000_600, 1_800_090_000, 600))
            state = {"order": order(), "box": self.BOX, "build": "standard", "merge": MERGE, "record": 901,
                     "times": {"paid": 1_800_000_000, "1": 1_800_000_060, "3": 1_800_000_300}}
            gh, api = FakeGitHub(), FakeAPI()
            gh.issues.append({"number": 901, "body": r.record_marker(ORDER_A)})

            @contextlib.contextmanager
            def checkout(sha):
                yield d

            deps = {"api": api, "gh": gh, "state": d, "checkout": checkout, "tofu": tofu, "now": lambda: next(clock),
                    "keycloak_new_box": lambda *a: None, "backup_key": lambda box, dest: None, "gateway": lambda *a: 0}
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


if __name__ == "__main__":
    unittest.main()
