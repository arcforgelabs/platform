"""Offline #814 switch tests. No token, provider or operator."""
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
import importlib.util
import unittest
from unittest.mock import Mock
from uuid import uuid4


spec = importlib.util.spec_from_file_location("payg_switch", Path(__file__).with_name("payg_switch.py"))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def item(address, action, before, after, mask=None):
    return dict(address=address, mode="managed",
                change=dict(actions=[action], before=deepcopy(before), after=deepcopy(after),
                            after_unknown=mask or {}))


class Switch(unittest.TestCase):
    def setup_plan(self, phase="connect"):
        self.phase = phase
        q = dict(account="cmanat", uid=str(uuid4()), order=str(uuid4()), database=str(uuid4()),
                 candidate="c"*40, stripeAccount="acct_fixture", price="price_trial",
                 usageProduct="eb4743f0-04e1-4d47-ad7b-97faa1aa9281", start=86400000,
                 expires=90000000, hourlyE8=10000000, holdE8=20000000)
        self.db = dict(id=str(uuid4()), account_id=s.ACCOUNT, name="arcforge-console-orders")
        kv = dict(namespace_id="production", key_name="claws", value="[]", account_id=s.ACCOUNT)
        base = [dict(name="CHECKOUT_DB", type="d1", id=self.db["id"]),
                dict(name="CLAWS", type="kv_namespace", namespace_id="production")]
        scope = self.scope = dict(source="b"*40, offer=q, hold=str(uuid4()), orders=self.db["id"],
                                  worker="a"*64, assets="b"*64, listing="production", baseline=s.digest(base),
                                  placement={key: s.digest("fixture-"+key) for key in s.PRIVATE})
        pair = dict(order=q["order"], candidate=q["candidate"], hold=scope["hold"])
        active = phase == "connect"
        extra = [dict(name="PAYG_TEST_DB", type="d1", id=q["database"]),
                 dict(name="PAYG_TEST_SETTINGS", type="plain_text",
                      text=s.encode({k: v for k, v in q.items() if k != "database"})),
                 dict(name="TARGET2_HOLD", type="secret_text", text=scope["hold"]),
                 dict(name="TARGET2_PAIR", type="durable_object_namespace", class_name="Target2Pair"),
                 dict(name="TARGET2_BOX_CLIENT", type="secret_text"),
                 dict(name="TARGET2_BOX_AUD", type="plain_text")]
        extra.extend(dict(name=k, type="secret_text", text="fixture-"+k) for k in sorted(s.PRIVATE))
        before = dict(account_id=s.ACCOUNT, script_name="arcforge-console", bindings=base,
                      content_file="bundle/dist-worker/index.js", content_sha256=scope["worker"],
                      assets=dict(directory="bundle/dist", asset_manifest_sha256=scope["assets"]))
        after = deepcopy(before)
        on = dict(new_tag="target2-v1", new_sqlite_classes=["Target2Pair"])
        off = dict(new_tag="target2-v1")
        mask = {}
        if active:
            after.update(bindings=base+extra, migrations=on)
            mask = dict(bindings=[dict(text=True) if b["name"] in ("TARGET2_BOX_AUD", "TARGET2_BOX_CLIENT")
                                  else {} for b in after["bindings"]])
        elif phase == "disconnect":
            extra[4]["text"], extra[5]["text"] = "client", "aud"
            before.update(bindings=base+extra, migrations=on)
            after.update(migrations=off)
        else:
            before.update(migrations=off)
            after.update(migrations=dict(old_tag="target2-v1", new_tag="target2-retired", deleted_classes=["Target2Pair"]))
        if phase != "connect":
            before["migration_tag"] = "target2-retired" if phase == "reset" else "target2-v1"
        mask["migration_tag"] = True
        if phase == "reset":
            before["migrations"] = after.pop("migrations")
        identity = dict(input=[q["order"], scope["hold"], q["candidate"]])
        rows = [item(s.WORKER, "update", before, after, mask), item(s.DB, "no-op", self.db, self.db),
                item(s.LISTING, "no-op", kv, kv), item(s.IDENTITY, "create" if active else "no-op",
                                                      None if active else identity, identity)]
        if phase == "reset":
            rows[-1] = item(s.IDENTITY, "delete", identity, None)
        outputs = {}
        if phase in ("connect", "disconnect"):
            token = dict(account_id=s.ACCOUNT, duration="1h", name="Target 2 Test cmanat to Console pair only")
            policy = dict(account_id=s.ACCOUNT, decision="non_identity", name="Target 2 Test box only",
                          include=[dict(service_token={})])
            path = "platform.arcforge.au/api/target2/box-pair"
            app = dict(account_id=s.ACCOUNT, name="Target 2 Test pair", type="self_hosted", domain=path,
                       app_launcher_visible=False, session_duration="1h", destinations=[dict(type="public", uri=path)],
                       policies=[dict(precedence=1)])
            if not active:
                token.update(id="token", client_id="client", client_secret="fixture")
                policy.update(id="policy", include=[dict(service_token=dict(token_id="token"))])
                app.update(aud="aud", policies=[dict(precedence=1, id="policy")])
            for key, obj, unknown in ((s.TOKEN, token, dict(id=True, client_id=True, client_secret=True)),
                                      (s.POLICY, policy, dict(id=True, include=[dict(service_token=dict(token_id=True))])),
                                      (s.APP, app, dict(aud=True, policies=[dict(id=True)]))):
                rows.append(item(key, "create", None, obj, unknown) if active else item(key, "delete", obj, None))
            access = dict(pair, client_id="client", client_secret="fixture")
            outputs[s.OUTPUT] = (dict(actions=["create"], after=pair, before=None, after_sensitive=True,
                                      after_unknown=dict(client_id=True, client_secret=True)) if active else
                                 dict(actions=["delete"], before=access, before_sensitive=True, after=None))
        self.plan = dict(resource_changes=rows, checks=[dict(status="pass")], output_changes=outputs,
                         variables=dict(payg_test=dict(value=q if active else None),
                                        target2_pair=dict(value=None if phase == "reset" else dict(pair, phase=phase))))
        self.owner, self.saved = Mock(), Mock()
        self.owner.exclusive_console.return_value = nullcontext()
        self.owner.reviewed_scope.return_value = scope
        self.owner.saved_plan.return_value = nullcontext(self.saved)
        self.saved.sha256 = "f"*64
        self.saved.private_show.return_value = self.plan
        self.saved.apply_exact.return_value = True
        for name in ("verify_baseline", "independent_review", "verify_owner_clock_cleanup", "verify_stopped",
                     "verified_empty_namespace", "reconciled", "consume_staff_approval_once", "independent_readback", "close_verified"):
            getattr(self.owner, name).return_value = True
        return [row["change"] for row in rows]

    def denied(self):
        self.assertRaises(s.Held, s.execute, self.owner, self.phase)
        self.saved.apply_exact.assert_not_called()

    def test_separate_transitions(self):
        for phase, result in (("connect", "connected"), ("disconnect", "disconnected"), ("retire", "retired"), ("reset", "off")):
            self.setup_plan(phase)
            self.assertEqual(s.execute(self.owner, phase), result)
            self.saved.apply_exact.assert_called_once_with("f"*64)
            self.owner.independent_readback.assert_called_once_with(s.digest(self.scope), result)

    def test_reject_unrelated_effects(self):
        for change in (
            lambda c: c[0]["after"].update(content_sha256="d"*64),
            lambda c: c[0]["after"]["assets"].update(directory="other"),
            lambda c: c[0]["after"]["bindings"][0].update(id="other"),
            lambda c: c[0]["after"]["bindings"][2].update(id=self.db["id"]),
            lambda c: c[0]["after"]["bindings"][-1].update(text="replacement"),
            lambda c: c[0]["after"]["bindings"].append(dict(name="DEV_CREDIT_DB")),
            lambda c: c[0]["after_unknown"].update(assets=True),
            lambda c: c[0]["after_unknown"]["bindings"][6].update(text=False),
            lambda c: c[0]["after"]["bindings"][6].update(text="wrong"),
            lambda c: c[5]["after_unknown"].update(include=[]),
            lambda c: c[1].update(actions=["delete"]),
            lambda c: c[2]["after"].update(value="other"),
            lambda c: c[3]["after"]["input"].reverse(),
            lambda c: c[4]["after"].update(duration="24h"),
            lambda c: c[5]["after"].update(include=[dict(everyone={})]),
            lambda c: c[6]["after"].update(domain="other"),
            lambda c: self.plan["output_changes"][s.OUTPUT].update(after_sensitive=False),
            lambda c: self.plan.update(resource_drift=[{}]),
            lambda c: self.plan["variables"]["payg_test"].update(value=None),
            lambda c: self.scope["offer"].update(account="other"),
        ):
            changes = self.setup_plan()
            change(changes)
            self.denied()

    def test_disconnect_and_retire(self):
        self.setup_plan("disconnect")
        self.plan["variables"]["payg_test"]["value"] = self.scope["offer"]
        self.denied()
        self.setup_plan("disconnect")[5]["before"]["include"][0]["service_token"]["token_id"] = "wrong"
        self.denied()
        self.setup_plan("retire")[0]["after"]["migrations"]["deleted_classes"].append("other")
        self.denied()
        self.setup_plan("retire")
        self.owner.verify_stopped.return_value = False
        self.denied()

    def test_approval_and_lost_receipt(self):
        for gate in ("verify_baseline", "independent_review", "verify_owner_clock_cleanup",
                     "consume_staff_approval_once"):
            self.setup_plan()
            getattr(self.owner, gate).return_value = False
            self.denied()
        self.setup_plan()
        self.owner.consume_staff_approval_once.side_effect = [True, False]
        self.owner.independent_readback.return_value = False
        for _ in range(2):
            self.assertRaises(s.Held, s.execute, self.owner, "connect")
        self.saved.apply_exact.assert_called_once()
        self.owner.close_verified.assert_not_called()

    def test_stale_after_approval(self):
        self.setup_plan()
        self.owner.verify_owner_clock_cleanup.side_effect = [True, False]
        self.denied()
        self.setup_plan("disconnect")[6]["before"]["aud"] = "different"
        self.denied()
        self.setup_plan("retire")
        self.owner.verified_empty_namespace.return_value = False
        self.denied()
        self.setup_plan("reset")
        self.owner.reconciled.return_value = False
        self.denied()


if __name__ == "__main__":
    unittest.main()
