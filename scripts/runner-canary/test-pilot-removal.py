"""Private fake inputs only. Never execute OpenTofu."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import pilot_removal as guard


class Removal(unittest.TestCase):
    def setUp(self):
        access = dict(account="cggeyr", slot="bgav8q", grant="a12170db-2a1a-414b-8b88-96a48d72b2c1")
        root = 'module.gateway["bgav8q"]'
        box = root + ".module.host.linode_instance.gateway"
        token = root + ".cloudflare_zero_trust_access_service_token.runner_canary[0]"
        lineage, effect = str(uuid4()), str(uuid4())
        self.created = access | dict(plan_sha256="a"*64, state_endpoint="example.invalid",
            configuration_sha256="b"*64, backend_sha256="c"*64, resource_changes_sha256="d"*64,
            creates=sorted([box, token]), state_lineage=lineage, linode_label="pilot",
            linode_region="sydney", linode_size="small")
        attrs = dict(id=7, label="pilot", region="sydney", type="small")
        secret = dict(id="access", name="Arc Forge runner canary bgav8q", duration="24h")
        kind = "cloudflare_zero_trust_access_service_token"
        self.state = dict(lineage=lineage, serial=2, version=4, resources=[
            dict(module=root+".module.host", mode="managed", type="linode_instance",
                 name="gateway", instances=[dict(attributes=attrs.copy())]),
            dict(module=root, mode="managed", type=kind, name="runner_canary",
                 instances=[dict(index_key=0, attributes=secret.copy())])])
        self.plan = dict(variables=dict(runner_canary_access=dict(value=access)),
            configuration=dict(root_module=dict(variables={k:dict(ephemeral=True) for k in guard.PROVIDER_SECRETS})),
            resource_changes=[dict(address=a, mode="managed", type=t,
                change=dict(actions=["delete"], before=b, after=None))
                for a,t,b in [(box,"linode_instance",attrs), (token,kind,secret)]])
        row = dict(grant_id=access["grant"], account_id="cggeyr", slot="bgav8q",
                   plan_sha256="a"*64, effect_id=effect, create_exited=True, holder="b", runner_b="b",
                   intent_generation=1, completion_generation=2, generation=2, provider_id=7,
                   provider_receipt_id=7, expected_state_lineage=lineage, state_lineage=lineage)
        self.live = dict(create_receipt=guard.digest(self.created), status="completed", retired=True,
            grant=access["grant"], provider_id=7, state_lineage=lineage, serial=2,
            state_digest=guard.digest(self.state), ids={box:7, token:"access"}, admission=row,
            staff_request=self.created | dict(effect=effect), effect=effect, run="42", delegation="e"*64,
            lookup=dict(page=1, pages=1, results=1, data=[attrs | dict(status="running")]))
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name)
        saved = path / "saved"
        saved.write_bytes(b"saved")
        self.request = dict(operation="remove", grant=access["grant"], observed=guard.digest(self.live),
            expires=200, run="43", delegation="e"*64, plan_sha256=guard.sha256(b"saved").hexdigest(),
            footprint=guard.footprint(self.created, self.live, self.state, self.plan))
        keys = guard.PROVIDER_ENV | {guard.LINODE_INPUT, guard.TAILSCALE_INPUT}
        common = dict(HOME=str(path), PATH="/usr/bin:/bin", TF_IN_AUTOMATION="1", TF_WORKSPACE="box-bgav8q",
                      TF_VAR_runner_canary_access=json.dumps(access), AWS_EC2_METADATA_DISABLED="true")
        self.used = set()
        self.applies = 0
        self.options = dict(workspace=path, tofu=Path("/usr/bin/tofu"), saved=saved,
            read_env=common | dict.fromkeys(keys, "read"), write_env=common | dict.fromkeys(keys, "write"),
            authorize=lambda _:True, reserve=self.reserve, observe=lambda:(self.live,self.state),
            retired=lambda _:True, confirm_absent=lambda _:True)
        self.now = 100

    def reserve(self, once, approval):
        if once in self.used:
            return False
        self.used.add(once)
        return True

    def execute(self):
        def fake(args, **kw):
            if args[1] == "apply":
                self.applies += 1
            return SimpleNamespace(stdout=json.dumps(self.plan))
        with patch.object(guard.time,"time",side_effect=lambda:self.now), \
                patch.object(guard.subprocess,"run",side_effect=fake), \
                patch.object(guard,"backend_fingerprint",return_value="c"*64), \
                patch.object(guard,"configuration_fingerprint",return_value="b"*64):
            return guard.run(self.created,self.live,self.request,**self.options)

    def test_exact(self):
        self.assertEqual(self.execute(), "removed")
        self.assertEqual(self.applies, 1)

    def test_uncertain(self):
        self.options["confirm_absent"] = lambda _:False
        self.assertEqual(self.execute(), "reconcile")
        self.request["run"] = "44"
        self.assertEqual(self.execute(), "reconcile")
        self.assertEqual(self.applies, 1)

    def test_wait(self):
        def wait(*args):
            self.now = 200
            return True
        self.options["reserve"] = wait
        self.assertEqual(self.execute(), "reconcile")
        self.assertEqual(self.applies, 0)

    def test_missing_effect(self):
        del self.live["staff_request"]["effect"]
        self.request["observed"] = guard.digest(self.live)
        self.assertEqual(self.execute(), "hold")
        self.assertEqual(self.applies, 0)

    def test_drift(self):
        for obj,key,value in [(self.live["admission"],"provider_receipt_id",8),
                              (self.live["staff_request"],"creates",[]),
                              (self.live["staff_request"],"effect",str(uuid4())),
                              (self.live["lookup"]["data"][0],"region","other"),
                              (self.state["resources"][0]["instances"][0]["attributes"],"label","other"),
                              (self.plan["resource_changes"][1]["change"]["before"],"duration","48h"),
                              (self.plan["resource_changes"][0]["change"],"actions",["delete","create"])]:
            with self.subTest(field=key), patch.dict(obj,{key:value}), self.assertRaises(guard.Refused):
                self.live["state_digest"] = guard.digest(self.state)
                guard.footprint(self.created,self.live,self.state,self.plan)


if __name__ == "__main__":
    unittest.main()
