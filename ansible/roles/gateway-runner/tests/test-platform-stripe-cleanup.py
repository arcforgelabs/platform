#!/usr/bin/env python3
"""Offline owner proof. Synthetic Stripe HTTPS boundary; no live key or provider.

The unchanged run() validates a source manifest, reads its credential via the
custody boundary and writes real fsynced uncertainty records in a temp folder.
"""
import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
FILES = ROOT / "ansible/roles/gateway-runner/files"
SHA = "d" * 40


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


sc = load("stripe_cleanup", FILES / "platform-stripe-cleanup")
forced = load("stripe_forced", FILES / "platform-operator-command")
client = load("stripe_client", ROOT / "scripts/gateway/operator-client.py")


def row(kind, ident, **expected):
    return {"kind": kind, "id": ident, "expect": expected}


def fixture():
    protected = [row("product", "prod_new" + str(n)) for n in range(3)]
    protected += [row("coupon", "own-team"), row("webhook_endpoint", "we_new", url=sc.NEW_URL)]
    targets = [row("product", "prod_legacy", name="Legacy tool pack")]
    targets += [row("product", "prod_inactive" + str(n), name="Archived legacy " + str(n)) for n in range(9)]
    targets += [row("coupon", "legacy-" + str(n), name="Legacy coupon " + str(n)) for n in range(4)]
    targets += [row("webhook_endpoint", "we_legacy", url=sc.OLD_URL)]
    return {"deploy": 1266, "ready": True, "account": "acct_fixture", "targets": targets, "protected": protected, "protected_price_ids": ["price_new" + str(n) for n in range(6)]}


class StripeFixture:
    """Wire contract, not an owner mock. Records actual request effects."""
    def __init__(self, data):
        self.objects = {sc.path_of(r): {"id": r["id"], "object": r["kind"], "livemode": True,
                       **r["expect"], **({"active": True} if r["kind"] in ("price", "product") else {})}
                        for r in data["targets"] + data["protected"]}
        for n, name in enumerate(("Personal claw", "Team server", "Arc Forge credits")):
            self.objects["products/prod_new" + str(n)]["name"] = name
        for n in range(6):
            self.objects["prices/price_new" + str(n)] = {"id": "price_new" + str(n), "object": "price",
                "livemode": True, "active": True, "product": "prod_new" + str(n // 2)}
        for path, obj in self.objects.items():
            if path.startswith("products/prod_inactive"):
                obj["active"] = False
        self.objects["prices/price_legacy"] = {"id": "price_legacy", "object": "price", "product": "prod_legacy",
                                                   "livemode": True, "active": True}
        self.calls, self.writes = [], []
        self.fail_write = None
        self.bad_reply = False
        self.extra_price = False
        self.paginate = False

    def open(self, request, timeout):
        method = request.method
        path = request.full_url.removeprefix("https://api.stripe.com/v1/")
        assert request.full_url.startswith("https://api.stripe.com/v1/")
        self.calls.append((method, path))
        if method == "GET":
            if path.startswith("prices?"):
                query = sc.urllib.parse.parse_qs(sc.urllib.parse.urlsplit("/" + path).query)
                product = query["product"][0]
                active = query.get("active", ["true"])[0] == "true"
                matches = [o for o in self.objects.values() if o and o.get("product") == product and o.get("active") is active]
                if self.paginate:
                    cursor = query.get("starting_after", [None])[0]
                    start = next((i + 1 for i, o in enumerate(matches) if o["id"] == cursor), 0)
                    obj = {"data": matches[start:start + 1], "has_more": len(matches) > start + 1}
                else:
                    obj = {"data": matches, "has_more": False}
                if self.extra_price and product == "prod_legacy":
                    obj["data"].append({"id": "price_unreviewed", "product": "prod_wrong", "active": active})
            else:
                obj = self.objects[path]
        else:
            self.writes.append((method, path, request.data))
            if self.fail_write == "before":
                raise OSError("SENSITIVE provider text must not escape")
            if method == "POST":
                assert request.data == b"active=false"
                assert path.startswith(("prices/", "products/"))
                self.objects[path]["active"] = False
                obj = self.objects[path]
            else:
                assert method == "DELETE" and path.startswith(("coupons/", "webhook_endpoints/"))
                obj = {"id": self.objects[path]["id"], "deleted": True}
                self.objects[path] = obj
            if self.fail_write == "after":
                raise OSError("SENSITIVE lost successful reply")
            if self.bad_reply:
                obj = {"id": "wrong", "deleted": True}
        return contextlib.closing(io.BytesIO(json.dumps(obj).encode()))


class Owner(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dest = Path(self.temp.name)
        owner = self.dest / sc.OWNER
        owner.parent.mkdir(parents=True)
        owner.write_bytes(Path(sc.__file__).read_bytes())
        self.data = fixture()
        self.api = StripeFixture(self.data)
        self.output = io.StringIO()
        self.install_manifest()
        for p in (patch.object(sc, "JOURNAL", self.dest / "journal"),
                  patch.object(sc, "credential", return_value="synthetic-not-a-key"),
                  patch.object(sc.urllib.request, "build_opener", return_value=self.api),
                  contextlib.redirect_stdout(self.output)):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)
        # Root ownership is a filesystem custody boundary; fixtures run unprivileged.
        original = Path.lstat
        def observed(path):
            st = original(path)
            values = list(st)
            values[4] = 0
            return os.stat_result(values)
        p = patch.object(Path, "lstat", observed)
        p.start()
        self.addCleanup(p.stop)

    def install_manifest(self):
        (self.dest / sc.MANIFEST).write_text(json.dumps(self.data))

    def run_owner(self, mode="apply"):
        sc.run(mode, SHA, self.dest, claim=lambda: None)

    def test_check_never_reads_apply_slot_and_http_guard_rejects_write(self):
        with patch.object(sc, "credential", return_value="synthetic") as key:
            sc.run("check", SHA, self.dest, claim=lambda: self.fail("read claimed approval"))
            key.assert_called_once_with("check")
        with self.assertRaises(sc.Refused):
            sc.Stripe("synthetic").call("POST", "products/prod_legacy", {"active": "false"})
        self.assertFalse(self.api.writes)

    def test_apply_claim_follows_get_preflight_and_precedes_write_key(self):
        def refused():
            self.assertTrue(self.api.calls)
            self.assertTrue(all(method == "GET" for method, path in self.api.calls))
            raise sc.Refused("no exact grant")
        with patch.object(sc, "credential", return_value="synthetic") as key:
            with self.assertRaises(sc.Refused):
                sc.run("apply", SHA, self.dest, claim=refused)
            key.assert_called_once_with("check")
        self.assertFalse(self.api.writes)
        self.assertFalse((sc.JOURNAL / "started.json").exists())

    def test_credential_contract_selects_distinct_existing_slots(self):
        reader = load("stripe_credential_contract", FILES / "platform-stripe-cleanup")
        with patch.object(reader, "private", return_value=b"TF_VAR_stripe_api_key=rk_live_syntheticfixture00") as read:
            reader.credential("check"); self.assertEqual(read.call_args.args, (reader.READ_KEY,))
            reader.credential("apply"); self.assertEqual(read.call_args.args, (reader.KEY,))
        self.assertNotEqual(sc.KEY, sc.READ_KEY)

    def test_check_reads_every_target_and_inventory_but_never_writes(self):
        self.run_owner("check")
        self.assertEqual(self.api.writes, [])
        self.assertFalse((sc.JOURNAL / "started.json").exists())
        report = json.loads(self.output.getvalue())
        self.assertEqual(len(report["changes"]), 7)
        self.assertEqual((report["products_total"], report["products_active"], report["prices_total"], report["prices_active"]), (10, 1, 1, 1))

    def test_exact_retirement_preserves_new_objects_and_second_apply_is_noop(self):
        before = copy.deepcopy(self.api.objects)
        self.run_owner()
        self.assertEqual([m for m, _, _ in self.api.writes], ["POST", "POST"] + ["DELETE"] * 5)
        for path in [sc.path_of(r) for r in self.data["protected"]] + ["prices/price_new" + str(n) for n in range(6)]:
            self.assertEqual(before[path], self.api.objects[path])
        self.assertTrue((sc.JOURNAL / "complete.json").exists())
        count = len(self.api.writes)
        self.run_owner()
        self.assertEqual(len(self.api.writes), count)
        self.assertEqual(json.loads(self.output.getvalue().splitlines()[-1])["status"], "no-op")

    def test_entire_preflight_finishes_before_first_write(self):
        self.run_owner()
        first = next(i for i, c in enumerate(self.api.calls) if c[0] != "GET")
        read = {p for _, p in self.api.calls[:first]}
        self.assertTrue({sc.path_of(r) for r in self.data["targets"] + self.data["protected"]} <= read)
        self.assertTrue(any(p.startswith("prices?") for p in read))

    def test_last_target_name_mismatch_or_unreviewed_price_prevents_all_writes(self):
        self.api.objects["webhook_endpoints/we_legacy"]["url"] = sc.NEW_URL
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])
        self.api.objects["webhook_endpoints/we_legacy"]["url"] = sc.OLD_URL
        self.api.extra_price = True
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])

    def test_overlap_and_missing_protection_prevent_even_credential_read(self):
        for change in (lambda: self.data["targets"].append(self.data["protected"][0]),
                       lambda: self.data["protected"].pop()):
            self.data = fixture()
            change()
            self.install_manifest()
            with patch.object(sc, "credential") as key, self.assertRaises(sc.Refused):
                self.run_owner()
            key.assert_not_called()
        self.assertEqual(self.api.writes, [])

    def test_discovered_price_must_retrieve_with_the_same_product(self):
        original = self.api.open
        def wrong(request, timeout):
            if request.method == "GET" and request.full_url.endswith("prices/price_legacy"):
                obj = dict(self.api.objects["prices/price_legacy"], product="prod_new0")
                return contextlib.closing(io.BytesIO(json.dumps(obj).encode()))
            return original(request, timeout)
        self.api.open = wrong
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])

    def test_unready_manifest_stops_before_credentials_or_requests(self):
        self.data["ready"] = False
        self.install_manifest()
        with patch.object(sc, "credential") as key, self.assertRaises(sc.Refused):
            self.run_owner()
        key.assert_not_called()
        self.assertEqual(self.api.calls, [])

    def test_source_mismatch_fails_closed(self):
        (self.dest / sc.OWNER).write_text("different installed owner")
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.calls, [])

    def test_moving_install_link_cannot_validate_new_source_for_old_process(self):
        old = self.dest / "old-shelf/sbin/platform-stripe-cleanup"
        new = self.dest / "new-shelf/sbin/platform-stripe-cleanup"
        for path, suffix in ((old, b""), (new, b"\n# newer installed source\n")):
            path.parent.mkdir(parents=True)
            path.write_bytes(Path(sc.__file__).read_bytes() + suffix)
        link = self.dest / "platform-stripe-cleanup"
        link.symlink_to(old)
        running = load("stripe_cleanup_running", link)
        link.unlink()
        link.symlink_to(new)
        (self.dest / sc.OWNER).write_bytes(new.read_bytes())
        with patch.object(running, "journal_dir"), patch.object(running, "JOURNAL", self.dest / "unused"), \
                patch.object(running, "credential") as key, self.assertRaises(running.Refused):
            running.run("check", SHA, self.dest)
        key.assert_not_called()
        # The old process still accepts only its own shelf, not current.
        (self.dest / sc.OWNER).write_bytes(old.read_bytes())
        class CredentialBoundary(Exception):
            pass
        with patch.object(running, "journal_dir"), patch.object(running, "JOURNAL", self.dest / "unused"), \
                patch.object(running, "credential", side_effect=CredentialBoundary), self.assertRaises(CredentialBoundary):
            running.run("check", SHA, self.dest)

    def test_error_or_lost_success_stops_and_blocks_next_apply(self):
        for failure in ("before", "after"):
            with self.subTest(failure=failure):
                # A distinct real journal per scenario, not clearing a pending run.
                with patch.object(sc, "JOURNAL", self.dest / failure):
                    self.api.fail_write = failure
                    n = len(self.api.writes)
                    with self.assertRaises(sc.Refused):
                        self.run_owner()
                    self.assertEqual(len(self.api.writes), n + 1)
                    self.assertTrue((sc.JOURNAL / "started.json").exists())
                    self.api.fail_write = None
                    with self.assertRaisesRegex(sc.Refused, "no repeat"):
                        self.run_owner()
                    self.assertEqual(len(self.api.writes), n + 1)
                    self.run_owner("check")
                    self.assertEqual(json.loads(self.output.getvalue().splitlines()[-1])["status"], "reconcile")
        self.assertNotIn("SENSITIVE", self.output.getvalue())

    def test_unconfirmed_reply_stops_before_next_target(self):
        self.api.bad_reply = True
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(len(self.api.writes), 1)
        self.assertFalse((sc.JOURNAL / "complete.json").exists())

    def test_complete_paginated_protected_prices_are_read_before_any_write(self):
        self.api.paginate = True
        self.run_owner()
        first = next(i for i, c in enumerate(self.api.calls) if c[0] != "GET")
        reads = {path for _, path in self.api.calls[:first]}
        self.assertTrue({"prices/price_new" + str(n) for n in range(6)} <= reads)
        self.assertTrue(any("starting_after=" in path for path in reads))

    def test_both_price_states_paginate_and_remain_in_totals_after_apply(self):
        self.api.paginate = True
        for ident, active in (("price_second", True), ("price_old1", False), ("price_old2", False)):
            self.api.objects["prices/" + ident] = dict(self.api.objects["prices/price_legacy"], id=ident, active=active)
        self.run_owner("check")
        report = json.loads(self.output.getvalue().splitlines()[-1])
        self.assertEqual((report["prices_total"], report["prices_active"]), (4, 2))
        queries = [sc.urllib.parse.parse_qs(sc.urllib.parse.urlsplit("/" + p).query)
                   for _, p in self.api.calls if p.startswith("prices?") and "prod_legacy" in p]
        self.assertEqual([(q["active"][0], "starting_after" in q) for q in queries],
                         [("true", False), ("true", True), ("false", False), ("false", True)])
        self.run_owner()
        self.assertFalse(any("price_old" in path for _, path, _ in self.api.writes))
        self.run_owner("check")
        report = json.loads(self.output.getvalue().splitlines()[-1])
        self.assertEqual((report["prices_total"], report["prices_active"]), (4, 0))

    def test_price_list_must_match_requested_state(self):
        original = self.api.open
        def wrong(request, timeout):
            response = original(request, timeout)
            if request.method == "GET" and "prices?" in request.full_url and "prod_legacy" in request.full_url:
                with response as stream:
                    obj = json.load(stream)
                obj["data"][0]["active"] = False
                return contextlib.closing(io.BytesIO(json.dumps(obj).encode()))
            return response
        self.api.open = wrong
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])

    def test_six_price_preservation_count_and_active_status_fail_closed(self):
        self.api.objects["prices/price_new0"]["active"] = False
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])
        self.api.objects["prices/price_new0"]["active"] = True
        self.api.objects["prices/price_extra"] = dict(self.api.objects["prices/price_new0"], id="price_extra", active=False)
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])
        del self.api.objects["prices/price_extra"]
        del self.api.objects["prices/price_new0"]
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])

    def test_protected_price_replacement_is_refused_even_with_six_active_prices(self):
        obj = self.api.objects.pop("prices/price_new0")
        obj["id"] = "price_replacement"
        self.api.objects["prices/price_replacement"] = obj
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])

    def test_missing_protected_object_stops_before_any_write(self):
        self.api.objects["coupons/own-team"] = None
        with self.assertRaises(sc.Refused):
            self.run_owner()
        self.assertEqual(self.api.writes, [])


class Route(unittest.TestCase):
    def test_only_exact_modes_sha_and_haven_reach_owner(self):
        sudoers = (FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text()
        rule = next(line for line in sudoers.splitlines() if line.startswith("arc-operator ALL=(root) NOPASSWD: /usr/local/sbin/platform-stripe-cleanup "))
        pattern = rule.split("platform-stripe-cleanup ")[1]
        for mode in ("check", "apply"):
            wire = "1266 stripe-cleanup-" + mode + " " + SHA
            rows = forced.commands(wire)
            self.assertEqual(rows, [("/usr/local/sbin/platform-stripe-cleanup", mode, SHA)])
            self.assertTrue(forced.admitted(rows, "arc-operator"))
            self.assertFalse(forced.admitted(rows, "aegis-operator"))
            self.assertTrue(re.fullmatch(pattern, mode + " " + SHA))
            class CredentialBoundary(Exception):
                pass
            cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
                   "known_hosts": "/unused-fixture", "machine_token_file": "/unused-token"}
            for prefix in ("", "admit ", "job-start "):
                with patch.object(client, "trusted_file", side_effect=CredentialBoundary), self.assertRaises(CredentialBoundary):
                    client.request(prefix + wire, cfg)
            with self.assertRaisesRegex(client.Refused, "Arc and RoboForge only"):
                client.request(wire, {"machine_identity": "prod-arc-maint-01"})
        for wire in ("1266 stripe-cleanup-delete " + SHA, "1266 stripe-cleanup-apply main",
                     "1266 stripe-cleanup-apply " + SHA + " we_other", "1266 stripe-cleanup-check " + SHA + ";id"):
            with self.assertRaises(ValueError):
                forced.commands(wire)
            with self.assertRaises(client.Refused):
                client.request(wire, {})


if __name__ == "__main__":
    unittest.main()
