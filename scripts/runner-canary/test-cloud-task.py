"""Offline orchestration checks. No production identities or provider calls."""
from contextlib import contextmanager
from unittest.mock import patch
import unittest

import cloud_task as task


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.retired = True
        self.allow = True
        self.fail = ""
        self.installed = dict(store="store", proof="proof")
        self.window = dict(start=100, end=400, cluster="cluster")
        self.proposal = dict(run="13", source="a"*40, operation="verify")
        self.receipt = self.proposal | self.window | self.installed | dict(window=self.window,
            approval=task.digest([self.proposal,self.window,self.installed]))
        self.proof = task.digest(self.receipt)

    @contextmanager
    def network(self,lane,pin):
        self.events.append("join")
        try:
            yield "device"
        finally:
            self.events.append("logout")
            if self.fail == "logout":
                raise RuntimeError("private detail")

    def record(self,lane,run,event,details):
        self.assertEqual((lane,run,details["receipt"]),("verifier","13",self.proof))
        self.assertEqual(details["device"], None if event == "starting" else "device")
        self.events.append(event)
        return event != self.fail

    def verify(self,*args):
        self.assertEqual(args,("verifier","13","execution","device",self.proof))
        self.events.append("verify")
        return self.retired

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
                patch.object(task.cloud_network,"connected",self.network), \
                patch.object(task.cloud_signer,"exchange",self.exchange):
            return task.execute("verifier",1,"pin",self.installed,None,None,self.receipt,
                                lambda *_:self.allow,self.reserve,self.consume,self.record,self.verify)

    def test_order(self):
        self.assertEqual(self.invoke(),self.proof)
        self.assertEqual(self.events,["starting","join","joined","delivery","consumed","logout",
                                      "signed-out","verify","retired"])

    def test_before_join(self):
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
        for failure in ("starting","joined","consumed","logout","signed-out","retired","inventory"):
            with self.subTest(failure=failure):
                self.fail = failure
                self.retired = failure != "inventory"
                self.events.clear()
                with self.assertRaisesRegex(RuntimeError,"Signer task incomplete") as caught:
                    self.invoke()
                self.assertIsNone(caught.exception.__context__)
                self.assertEqual(self.events.count("logout"),int(failure != "starting"))
                if failure != "retired":
                    self.assertNotIn("retired",self.events)


if __name__ == "__main__":
    unittest.main()
