"""No credentials, provider access or service required."""
from contextlib import contextmanager, ExitStack
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
import stage_backend as backend


class Test(unittest.TestCase):
    def setUp(self):
        self.attempt = object()
        self.pins = NS(attempt=self.attempt,window=NS(check=lambda _: "pin"),
                       deadline_ns=time.monotonic_ns()+1_000_000_000)
        self.enterContext(patch.object(backend.native,"locked",return_value=(1,2)))
        self.enterContext(patch.object(backend.service.unit,"_absent"))
        self.link = NS(attempt=self.attempt,consumed=True,completed=False,
                       binding="binding",approved="receipt",plan="plan",lock=(1,2),
                       journal=NS(records={"spend-claimed":True}))
        self.enterContext(patch.object(backend.native,"INSTALLATION",self.link))
        self.log = []
        @contextmanager
        def handle(which):
            self.log.append(which)
            try:
                yield ("fixture","fixture")
            finally:
                self.log.append("close "+which)
        self.enterContext(patch.object(backend.stage_unlock, "unlock"))
        self.authority = Mock()
        self.authority.current.return_value = True
        self.authority.restore_only.side_effect = lambda _: handle("join")
        self.authority.claim_once.return_value = True
        self.authority.reconcile_once.return_value = True
        self.stack = self.enterContext(ExitStack())
        self.value = backend.Execution(self.pins,NS(planner="planner"),lambda *_: handle("state"),
                                       self.stack,self.authority)

    def test_handshake(self):
        self.assertEqual(self.log,[])
        self.value.profile_once(self.attempt)
        self.value.claim_execution(self.attempt,"receipt")
        self.assertTrue(self.value.reconcile_once(self.attempt,"receipt"))
        self.authority.reconcile_once.assert_called_once_with("pin","binding","plan","receipt")
        self.stack.close()
        self.assertEqual(self.log,["join","state","close state","close join"])

    def test_no_replay_on_lost_claim(self):
        self.value.profile_once(self.attempt)
        self.authority.claim_once.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.value.claim_execution(self.attempt,"receipt")
        with self.assertRaises(RuntimeError):
            self.value.claim_execution(self.attempt,"receipt")
        self.authority.claim_once.assert_called_once()

    def test_failure_cannot_be_suppressed(self):
        @contextmanager
        def suppressing():
            try:
                yield None
            except RuntimeError:
                pass

        @contextmanager
        def failing():
            yield None
            raise RuntimeError("retirement missing")

        with self.assertRaises(RuntimeError), ExitStack() as stack:
            stack.enter_context(backend._strict(suppressing()))
            stack.enter_context(backend._strict(failing()))

    def test_changed_plan(self):
        self.value.profile_once(self.attempt)
        self.value.claim_execution(self.attempt,"receipt")
        self.link.plan = "other"
        with self.assertRaises(RuntimeError):
            self.value.reconcile_once(self.attempt,"receipt")
        self.authority.reconcile_once.assert_not_called()


if __name__ == "__main__":
    unittest.main()
