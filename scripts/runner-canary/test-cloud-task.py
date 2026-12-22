"""Offline orchestration checks. No production identities or provider calls."""
from unittest.mock import patch
import unittest

import cloud_task as task


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.allow = True
        self.fail = ""
        self.installed = dict(store="store", proof="proof")
        self.window = dict(start=100, end=400, cluster="cluster")
        self.proposal = dict(run="13", source="a"*40, operation="verify")
        self.receipt = self.proposal | self.window | self.installed | dict(window=self.window,
            approval=task.digest([self.proposal,self.window,self.installed]))
        self.proof = task.digest(self.receipt)

    def record(self,lane,run,event,details):
        self.assertEqual((lane,run,details["receipt"]),("verifier","13",self.proof))
        self.assertEqual(details["device"], None if event == "starting" else "device")
        self.events.append(event)
        return event != self.fail

    def exchange(self,*args):
        check, claim, deliver = args[-3:]
        check("verifier",self.proof)
        claim("verifier","13",self.proof)
        context = self.receipt.copy()
        if self.fail == "changed":
            context["run"] = "15"
        return deliver("fake",context)

    def reserve(self,*args):
        if self.fail == "switched":
            task.os.environ["CLOUD_RUN_EXECUTION"] = "other"
        return True

    def consume(self,*args):
        self.events.append("delivery")
        return self.proof

    def invoke(self):
        with patch.dict(task.os.environ,CLOUD_RUN_EXECUTION="execution"), \
                patch.object(task.cloud_signer,"_identity",return_value="identity"), \
                patch.object(task.jobs,"proposal_for",return_value=self.proposal), \
                patch.object(task.jobs,"verify_window"), patch.object(task.time,"time",return_value=101), \
                patch.object(task.cloud_signer,"exchange",self.exchange):
            peer = dict(lane="verifier", identity="identity", execution="execution", device="device", network="pin")
            order = dict(receipt=self.proof)
            channel = task.cloud_transport._Channel("cert", peer, task.digest(order))
            channel.phase = "unbound"
            channel.bind(order)
            return task.execute("verifier",1,"pin",self.installed,None,None,self.receipt,
                                lambda *_:self.allow,self.reserve,self.consume,self.record,channel)

    def test_order(self):
        self.assertEqual(self.invoke(),self.proof)
        self.assertEqual(self.events,["starting","joined","delivery","consumed"])

    def test_before_exchange(self):
        self.allow = False
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.allow = True
        self.receipt["run"] = "14"
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.assertFalse(self.events)

    def test_switched(self):
        for failure in ("changed","switched"):
            self.fail = failure
            with self.assertRaises(RuntimeError):
                self.invoke()
            self.assertNotIn("delivery",self.events)

    def test_incomplete(self):
        for failure in ("starting","joined","consumed"):
            with self.subTest(failure=failure):
                self.fail = failure
                self.events.clear()
                with self.assertRaisesRegex(RuntimeError,"Signer task incomplete") as caught:
                    self.invoke()
                self.assertIsNone(caught.exception.__context__)


if __name__ == "__main__":
    unittest.main()
