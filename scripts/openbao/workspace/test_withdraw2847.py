import json
import time
import unittest
from unittest.mock import patch

import attended
import audit2847
import private2847 as private
import withdraw2847


class Withdrawal(unittest.TestCase):
    def setUp(self):
        now = int(time.time())
        original = dict(issue=2847, action="install", source="a"*40, start=now-600,
                        end=now-300, cluster=private.digest("fixture"), node=2,
                        review="a"*64, group_record=private.digest(["id","name"]),
                        pins="b"*64, package="c"*64)
        digest = private.digest(original)
        self.args = dict(original=original, installation=digest,
                         receipt=[digest, private.digest(["accessor","uuid"])],
                         cluster_id="fixture", group_id="id", group="name",
                         accessor="accessor", uuid="uuid", source="d"*40,
                         node=3, review="e"*64, start=now-1, end=now+120)

    def test_exact_withdrawal(self):
        packet = withdraw2847.prepare(**self.args)
        envelope = json.loads(packet._body)
        self.assertIsNone(envelope["inputs"])
        attended.check(envelope["order"], None, packet.source, packet.approval, "withdraw")
        self.assertEqual(private.operation(packet, "withdraw", packet.approval, packet.source)[0],
                         "workspace-withdraw")
        for action, approval, source in [("install",packet.approval,packet.source),
                                         ("withdraw",self.args["installation"],packet.source),
                                         ("withdraw",packet.approval,"e"*40)]:
            with self.assertRaises(ValueError):
                private.operation(packet, action, approval, source)
        packet.close()
        with self.assertRaises(ValueError):
            private.operation(packet, "withdraw", packet.approval, packet.source)

    def test_no_provider_no_launch(self):
        packet = withdraw2847.prepare(**self.args)
        with patch.object(private.subprocess, "Popen") as launch, self.assertRaises(ValueError):
            private.send_once(packet, approved=packet.approval, release=packet.source,
                              owner_continuation=None, action="withdraw")
        launch.assert_not_called()
        self.assertFalse(packet._body)

    def test_changed_identity_or_order(self):
        for field, value in dict(installation="f"*64, receipt=["a"*64,"b"*64],
                cluster_id="other",group="other",group_id="other",accessor="other",
                uuid="other",source="main",node=True,review="a"*64,
                end=self.args["start"],start=self.args["end"],
                original=dict(self.args["original"],action="withdraw")).items():
            with self.subTest(field=field), self.assertRaises(ValueError):
                withdraw2847.prepare(**{**self.args,field:value})

    def test_distinct_audit(self):
        now = int(time.time())
        query = audit2847.checks(now-300,now,3,action="withdraw")["queries"]["closure"]
        self.assertIn('op=~"delete"', query)
        self.assertNotIn('create|update',query)
        self.assertNotIn('/config',query)
        self.assertIn('auth/token/revoke-self',query)
        self.assertIn('auth/token/lookup-self',query)
        evidence = dict(writes=dict(metadata={"resultsTruncated":False},
                                    data=[dict(labels=dict(ph=k),value=1) for k in ("request","response")]),
                        closure=dict(metadata={"resultsTruncated":False},data=[dict(labels={},value=1)]))
        self.assertTrue(audit2847.verified(evidence,action="withdraw"))
        self.assertFalse(audit2847.verified(evidence,action="install"))
        with self.assertRaises(ValueError):
            audit2847.checks(now-300,now,3,action="other")
