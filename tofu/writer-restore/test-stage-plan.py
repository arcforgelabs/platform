"""Private reader contract only. No credentials or provider."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import stage_plan as gate


class Plan(unittest.TestCase):
    def setUp(self):
        self.attempt = SimpleNamespace(source="a"*40, digest="b"*64, nonce="c"*64, host=gate.HOST,
                                       path=gate.PREFIX + "b"*64 + ".json")
        self.reader = Mock()
        self.reader.current.return_value = True
        self.enterContext(patch.multiple(gate, SOURCE=self.attempt.source, DIGEST=self.attempt.digest,
                                         READER=self.reader))
        self.ticket = dict(digest=self.attempt.digest, signature="d"*64, key_id="synthetic-reader",
                           session_token="synthetic-ticket", issued=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        conf, values, self.rows = [], [], []
        for address, fixed in gate.FIXED.items():
            kind, name = address.split(".")
            vendor = kind.split("_")[0]
            row = dict(mode="managed", type=kind, name=name, address=address)
            profile = dict(row, provider_name="registry.opentofu.org/" + vendor + "/" + vendor)
            after = deepcopy(fixed)
            unknown = dict(id=True)
            expressions = {k:dict(constant_value=v) for k,v in fixed.items()}
            if address == gate.JOIN:
                unknown.update(key=True)
            if address == gate.BOX:
                after.update(metadata=[{}])
                expressions["tags"] = dict(constant_value=["prod", "writer-restore", "platform"])
                unknown.update(metadata=[dict(user_data=True)], firewall_id=True)
                expressions.update(firewall_id=dict(references=[gate.FW+".id",gate.FW]),
                                   metadata=[dict(user_data=dict(references=["path.module","local.recovery_inputs"]))])
            conf.append(dict(row, provider_config_key=vendor, expressions=expressions))
            values.append(dict(profile, values=deepcopy(after)))
            self.rows.append(dict(profile, change=dict(actions=["create"], before=None, after=after, after_unknown=unknown)))
        self.doc = dict(format_version="1.2", terraform_version="1.13.1",
                        planned_values=dict(root_module=dict(resources=values)),
                        configuration=dict(root_module=dict(resources=conf)),
                        resource_changes=self.rows,
                        variables=dict(boot_ticket=dict(value=deepcopy(self.ticket))))
        self.saved = b"opaque-private-ciphertext"

        config = self.doc["configuration"]
        config["root_module"]["variables"] = {k:dict(sensitive=True) for k in self.doc["variables"]}
        for name in ("state_passphrase", "linode_token"):
            config["root_module"]["variables"][name] = dict(sensitive=True, ephemeral=True)
        config["provider_config"] = {
            v: dict(name=v, full_name="registry.opentofu.org/" + v + "/" + v, expressions=e)
            for v,e in (("tailscale", dict(tailnet=dict(constant_value="-"))),
                        ("linode", dict(token=dict(references=["var.linode_token"]))))
        }

    def review(self):
        self.reader.show.return_value = gate.encode(self.doc)
        return gate.review(self.attempt, self.ticket, self.saved)

    def test_review(self):
        receipt = self.review()
        self.assertEqual(receipt["saved_plan_sha256"], sha256(self.saved).hexdigest())
        self.reader.show.assert_called_once_with(self.saved)
        self.assertEqual(self.reader.current.call_count, 2)
        self.assertNotIn("synthetic", json.dumps(receipt))
        self.assertNotIn("fixture", json.dumps(receipt))

    def test_explicit_denials(self):
        original = self.doc
        for mutate in (
            lambda d: d["variables"].update(linode_token=dict(value="fixture")),
            lambda d: d["variables"].update(state_passphrase=dict(value="fixture")),
            lambda d: d["configuration"]["root_module"]["variables"]["state_passphrase"].update(ephemeral=False),
            lambda d: d["configuration"]["root_module"]["variables"]["linode_token"].pop("ephemeral"),
            lambda d: d.update(resource_drift=[{}]),
            lambda d: d["resource_changes"].append(self.rows[1]),
            lambda d: d["resource_changes"][1]["change"].update(actions=["delete", "create"]),
            lambda d: d["resource_changes"][0]["change"]["after"].update(reusable=True),
            lambda d: d["resource_changes"][1]["change"]["after"].update(inbound=[dict(action="ACCEPT")]),
            lambda d: d["resource_changes"][2]["change"]["after"].update(backups_enabled=0),
            lambda d: d["resource_changes"][2]["change"]["after_unknown"].update(root_pass=True),
            lambda d: d["configuration"]["root_module"]["resources"][2]["expressions"].update(firewall_id={}),
            lambda d: d["variables"]["boot_ticket"]["value"].update(signature="f"*64),
            lambda d: d.update(prior_state=dict(values=dict(root_module=dict(resources=[{}])))),
        ):
            self.doc = deepcopy(original)
            mutate(self.doc)
            with self.assertRaisesRegex(RuntimeError, "^Private recovery plan refused$"):
                self.review()

    def test_installation_swap_during_callbacks(self):
        for field, changed in (("SOURCE", "e"*40), ("DIGEST", "f"*64), ("READER", Mock())):
            for phase in ("before", "show", "after"):
                with self.subTest(field=field, phase=phase), patch.object(gate, field, getattr(gate, field)):
                    stages = iter(["before", "after"])

                    def swap(stage):
                        if stage == phase:
                            setattr(gate, field, changed)
                        return True

                    def show(saved):
                        swap("show")
                        return gate.encode(self.doc)

                    self.reader.current.side_effect = lambda *args: swap(next(stages))
                    self.reader.show.side_effect = show
                    with self.assertRaisesRegex(RuntimeError, "^Private recovery plan refused$"):
                        self.review()
                    self.assertEqual(next(stages, None), None if phase == "after" else "after")

    def test_pin_and_loss(self):
        with patch.object(gate, "SOURCE", "e"*40), self.assertRaises(RuntimeError):
            self.review()
        self.reader.show.assert_not_called()
        self.reader.current.side_effect = [True, False]
        with self.assertRaises(RuntimeError):
            self.review()


if __name__ == "__main__":
    unittest.main()
