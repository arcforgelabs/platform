"""Offline policy and order tests. No deployment authority."""
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import replace
import io
import json
from pathlib import Path
import runpy
import tarfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

operator_host = runpy.run_path(str(Path(__file__).resolve().parents[2] / "ansible/roles/gateway-runner/tests/fixtures/operator-host.py"))
TEAM_BOX = operator_host["roboforge_box"]()
REHEARSAL_BOX = operator_host["rehearsal_box"]()

r = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("console_route.py"))))


def resource(address, before, after=None):
    return dict(address=address, mode="managed", type=address.split(".")[0],
                change=dict(before=before, after=deepcopy(before) if after is None else after,
                            actions=["no-op" if after is None else "update"]))


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as tar:
            for path in ("dist-worker/index.js", "dist/index.html"):
                entry = tarfile.TarInfo("tofu/console/bundle/" + path)
                entry.size = 1
                tar.addfile(entry, io.BytesIO(b"x"))
        archive = stream.getvalue()
        record = dict(target=r.TARGET, bundle_sha256=r.digest(archive), source_sha="a"*40,
                      reviewer="owner", channel="dev", run_id=42)
        new = r.artifacts(archive, record)
        old = r.Artifacts("b"*40, "c"*64, "d"*64, "e"*64)
        self.order = r.Order("fixture", old, new, r.digest(b"private"), r.digest(r.canonical(record)),
                             42, "00000000-0000-0000-0000-000000000001", "0"*64, "1"*64,
                             "00000000-0000-0000-0000-000000000003", 3)
        listing = dict(account_id=r.ACCOUNT, key_name="claws", namespace_id="kv", id="listing",
                       value=json.dumps([dict(name=REHEARSAL_BOX, account=TEAM_BOX)]))
        db = dict(id="db", name="arcforge-console-orders", account_id=r.ACCOUNT)
        worker = dict(account_id=r.ACCOUNT, script_name="arcforge-console",
                      content_file="bundle/dist-worker/index.js", content_sha256=old.worker,
                      assets=dict(directory="bundle/dist", asset_manifest_sha256=old.ui),
                      bindings=[dict(name="CHECKOUT_DB", type="d1", id="db"),
                                dict(name="CLAWS", type="kv_namespace", namespace_id="kv")] +
                               [dict(name=k, type="secret_text", text="private-fixture")
                                for k in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET")])
        after = deepcopy(worker)
        after["content_sha256"] = new.worker
        after["assets"]["asset_manifest_sha256"] = new.ui
        self.plan = dict(resource_changes=[resource(r.WORKER, worker, after),
                                           resource(r.DB, db), resource(r.KV, listing)],
                         configuration={}, checks=[dict(status="pass")])
        self.engine = e = Mock()
        e.exclusive.side_effect = lambda _: nullcontext()
        e.archive.return_value = archive
        e.confirmation.return_value = record
        e.backend.return_value = r.BACKEND
        e.identity.return_value = self.order.engine
        e.state_digest.return_value = self.order.state
        e.saved_plan.return_value = b"private"
        e.show.return_value = self.plan
        e.verified.return_value = True
        e.consume_and_start.return_value = True
        e.journal.prepare_once.return_value = True
        e.journal.started.return_value = True
        e.journal.record_exit.return_value = True
        e.journal.observe.return_value = True
        e.apply_saved.return_value = 0
        version = "00000000-0000-0000-0000-000000000002"
        e.verify_completion.return_value = True
        e.proof_verified.return_value = True
        e.independent_readback.return_value = r.Observation(
            key=r.attempt(self.order), state_before=self.order.state, state_after="2"*64,
            evidence={k: r.digest(k.encode()) for k in ("provider", "state", "signout", "cumulative-audit",
                                                       "credential-retirement", "cleanup")},
            artifacts=new, version=version, traffic={version: 100}, checks=dict.fromkeys(r.POSTCHECKS, True))

    def test_prepaid_comparison_is_separate_and_exact(self):
        packs = [dict(sku="credits-50", label="Credits", price_cents=5000, commit_cents=4545, price_id="price_fixture")]
        catalogue = {key: "00000000-0000-0000-0000-000000000001"
                     for key in ("rate_card_id", "credit_product_id", "credit_type_id", "usage_product_id")}
        catalogue["usage_product_id"] = "00000000-0000-0000-0000-000000000002"
        body = self.plan["resource_changes"][0]["change"]
        for side in ("before", "after"):
            bindings = body[side]["bindings"]
            bindings[2]["text"] = "rk_live_fixture"
            bindings.append(dict(name="CHECKOUT_ORIGIN", type="plain_text", text="https://platform.arcforge.au"))
            bindings.append(dict(name="STRIPE_TAX", type="plain_text", text="automatic"))
        for name, value in (("CREDITS_MODE", "live"), ("CREDIT_PACKS", json.dumps(packs)),
                            ("METRONOME_CONFIG", json.dumps(catalogue)), ("METRONOME_API_KEY", "private-fixture")):
            bindings.append(dict(name=name, text=value,
                                 type="secret_text" if name == "METRONOME_API_KEY" else "plain_text"))

        def check(plan):
            r.compare_prepaid(plan, self.order.prior, self.order.desired, stripe_packs=packs,
                              catalogue=catalogue, writer="private-fixture")

        original = deepcopy(self.plan)
        check(self.plan)
        self.assertEqual(original, self.plan)
        with self.assertRaises(r.Refused):
            r.compare(self.plan, self.order.prior, self.order.desired)
        for mutate in (lambda b: b.pop(), lambda b: b.append(b[-1]), lambda b: b[-1].update(type="plain_text"),
                       lambda b: b[-1].update(text="other"), lambda b: b[-2].update(text="{}"),
                       lambda b: b[-3].update(text="[]"), lambda b: b[-4].update(text="sandbox"),
                       lambda b: b[0].update(id="other"), lambda b: b.append(dict(name="PAYG_TEST_DB"))):
            changed = deepcopy(self.plan)
            mutate(changed["resource_changes"][0]["change"]["after"]["bindings"])
            with self.assertRaisesRegex(r.Refused, "^prepaid plan comparison failed$"):
                check(changed)
        for side in ("before", "after"):
            body[side]["bindings"][-6 if side == "after" else -2]["text"] = "http://platform.arcforge.au"
        with self.assertRaises(r.Refused):
            check(self.plan)
        self.plan = original
        catalogue["usage_product_id"] = catalogue["credit_product_id"]
        bindings = original["resource_changes"][0]["change"]["after"]["bindings"]
        bindings[-2]["text"] = json.dumps(catalogue)
        with self.assertRaises(r.Refused):
            check(original)
        catalogue["usage_product_id"] = "00000000-0000-0000-0000-000000000002"
        bindings[-2]["text"] = json.dumps(catalogue)
        packs[0].pop("label")
        bindings[-3]["text"] = json.dumps(packs)
        with self.assertRaises(r.Refused):
            check(original)

    def test_artifact_only(self):
        self.assertEqual(r.prepare(self.engine, self.order), self.order.scope)
        self.assertEqual(r.apply(self.engine, self.order), "verified")
        self.engine.apply_saved.assert_called_once_with(r.attempt(self.order), b"private")
        self.assertNotEqual(self.order.scope, replace(self.order, recovery_of="a"*64).scope)

    def test_refuse_other_effects(self):
        for mutate in (
            lambda p, w: w["before"].pop("content_sha256"),
            lambda p, w: w["after"]["assets"].update(asset_manifest_sha256="a"*64),
            lambda p, w: w["before"]["assets"].update(asset_manifest_sha256="f"*64),
            lambda p, w: w.update(after_unknown={"assets": True}),
            lambda p, w: w["after"]["bindings"][-1].update(text="different"),
            lambda p, w: w.update(actions=["no-op"]),
            lambda p, w: p["resource_changes"][1]["change"].update(actions=["delete"]),
            lambda p, w: p["resource_changes"][2]["change"]["after"].update(value="[]"),
            lambda p, w: p.update(resource_drift=[{}]),
            lambda p, w: p.update(checks=[dict(status="unknown")]),
            lambda p, w: p.update(output_changes={"x": {"actions": ["update"]}}),
        ):
            plan = deepcopy(self.plan)
            mutate(plan, plan["resource_changes"][0]["change"])
            with self.assertRaises(r.Refused) as caught:
                r.compare(plan, self.order.prior, self.order.desired)
            self.assertNotIn("private-fixture", str(caught.exception))

    def test_no_approval_or_replay(self):
        e = self.engine
        for gate in (*r.GATES, "independent-saved-plan"):
            e.verified.side_effect = lambda key, order: key != gate
            with self.assertRaises(r.Refused):
                r.apply(e, self.order)
        e.verified.side_effect = None
        e.consume_and_start.return_value = False
        with self.assertRaises(r.Refused):
            r.apply(e, self.order)
        e.apply_saved.assert_not_called()

    def test_tampering_stops_before_consume(self):
        for method in ("archive", "saved_plan", "identity", "backend", "state_digest"):
            m = getattr(self.engine, method)
            original = m.return_value
            m.return_value = b"changed"
            with self.assertRaises(r.Refused):
                r.apply(self.engine, self.order)
            m.return_value = original
        self.engine.consume_and_start.assert_not_called()

    def test_fence_and_independent_retirement(self):
        e, order = self.engine, self.order
        key = r.attempt(order)
        e.journal.record_exit.return_value = False
        with self.assertRaises(r.Refused):
            r.apply(e, order)
        e.consume_and_start.assert_called_once_with(order, key)
        e.journal.observe.assert_not_called()
        e.journal.started.return_value = False
        with self.assertRaises(r.Refused):
            r.reconcile(e, order)
        e.journal.started.return_value = True
        with self.assertRaises(r.Refused):
            r.reconcile(e, replace(order, generation=4))
        probe = e.independent_readback.return_value
        for kind in probe.evidence:
            missing = dict(probe.evidence)
            del missing[kind]
            e.independent_readback.return_value = replace(probe, evidence=missing)
            self.assertEqual(r.reconcile(e, order), "held")
            self.assertEqual(e.journal.observe.call_args.args[:2], (key, "held"))
        e.independent_readback.return_value = replace(probe, state_before="a"*64)
        self.assertEqual(r.reconcile(e, order), "held")
        e.independent_readback.return_value = probe
        e.proof_verified.return_value = False
        self.assertEqual(r.reconcile(e, order), "held")
        e.apply_saved.assert_called_once()

    def test_lost_exit_and_incomplete_observation(self):
        e = self.engine
        e.apply_saved.side_effect = TimeoutError()
        probe = e.independent_readback.return_value
        probe.traffic[probe.version] = 50
        self.assertEqual(r.apply(e, self.order), "held")
        e.journal.record_exit.assert_called_once_with(r.attempt(self.order), "uncertain")
        probe.traffic[probe.version] = 100
        probe.checks["session-denials"] = False
        self.assertEqual(r.reconcile(e, self.order), "held")
        probe.checks["session-denials"] = True
        self.assertEqual(r.reconcile(e, self.order), "verified")
        e.apply_saved.assert_called_once()


if __name__ == "__main__":
    unittest.main()
