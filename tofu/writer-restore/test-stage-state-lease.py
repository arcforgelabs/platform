"""No provider, IPC or actual credential. Synthetic one-shot claims."""
from contextlib import ExitStack
from hashlib import sha256
import time
import unittest
from unittest.mock import Mock, patch

import stage_state_lease as state


class LockProof(unittest.TestCase):
    def test_exact_lock_and_explicit_error_only(self):
        pins = Mock(deadline_ns=time.monotonic_ns()+120_000_000_000)
        pins.window.end = int(time.time())+120
        with patch.object(state.proof, "_prepare", return_value=("signed", {}, pins.window.end)), \
                patch.object(state.proof.delivery, "_request") as get:
            for status, code, revoked, ok in (
                    (404, "NoSuchKey", False, True), (403, "InvalidAccessKeyId", True, True),
                    (403, "AccessDenied", True, False), (404, "NoSuchKey", True, False),
                    (200, "NoSuchKey", False, False), (403, "ExpiredToken", True, False)):
                get.return_value = status, None, None, f"<Error><Code>{code}</Code></Error>".encode()
                self.assertIs(state._lock_probe(pins, "fixture", "id", revoked=revoked), ok)
                self.assertEqual(get.call_args.args, ("GET",
                    "/arcforge-platform-tfstate-writer-restore/terraform.tfstate.tflock?signed", {}, None))


class State(unittest.TestCase):
    def setUp(self):
        self.gate = Mock()
        for field in ("claim_post", "received", "owned", "claim_delivery", "drained",
                      "claim_delete", "denied"):
            getattr(self.gate, field).return_value = True
        self.pins = Mock(deadline_ns=time.monotonic_ns()+1199_000_000_000)
        self.pins.window.end = int(time.time())+1200
        self.before = {"a"*32: "original"}
        self.key = "b"*32
        self.active = {**self.before, self.key: "state"}
        stack = self.enterContext(ExitStack())
        stack.enter_context(patch.object(state, "INSTALLATION", self.gate))
        stack.enter_context(patch.object(state, "_check"))
        stack.enter_context(patch.object(state, "_prepare",
                            return_value=(self.before, {"name": "state"}, "binding")))
        stack.enter_context(patch.object(state.provider, "_readback"))
        self.probe = stack.enter_context(patch.object(state, "_lock_probe", return_value=True))
        self.verify = stack.enter_context(patch.object(state, "_verify_account", return_value=True))
        self.rows = stack.enter_context(patch.object(state.provider, "_inventory",
                           side_effect=[self.active, self.active, self.before]))
        self.api = stack.enter_context(patch.object(state.provider, "_request",
                          side_effect=[{"result": {"id": self.key, "value": "x"*45}},
                                       {"result": {"id": self.key}}]))

    def lease(self):
        return state.lease(self.pins, object(), object())

    def test_key_only_then_cleanup_after_planner_error(self):
        with self.assertRaises(ValueError), self.lease() as pair:
            self.assertEqual(pair, (self.key, sha256(b"x"*45).hexdigest()))
            self.gate.claim_delete.assert_not_called()
            raise ValueError()
        self.gate.denied.assert_called_once_with("binding", self.key)
        self.assertEqual(self.api.call_args.args[1:], ("DELETE", state.provider.BASE+"/"+self.key))
        before, after = self.verify.call_args_list
        self.assertEqual(before.args, after.args)
        self.assertEqual(before.kwargs, {"revoked": False})
        self.assertEqual(after.kwargs, {"revoked": True})

    def test_account_probe_failure_still_deletes(self):
        self.verify.return_value = False
        with self.assertRaises(RuntimeError), self.lease():
            self.fail()
        self.assertEqual(self.api.call_args.args[1:], ("DELETE", state.provider.BASE+"/"+self.key))
        self.gate.claim_delivery.assert_not_called()
        self.gate.denied.assert_not_called()

    def test_provider_denial_requires_exact_error(self):
        error = dict(success=False, errors=[dict(code=1000, message="Invalid API Token")])
        active = dict(success=True, errors=[], result=dict(id=self.key, status="active"))
        self.assertTrue(state._account_reply(200, state.canonical(active), self.key, revoked=False))
        self.assertTrue(state._account_reply(400, state.canonical(error), self.key, revoked=True))
        for code, row in ((200, active), (429, error), (403, dict(error, errors=[])),
                          (403, dict(error, errors=[dict(code=10000, message="Authentication error")])),
                          (403, dict(error, result=active["result"]))):
            with self.assertRaises(RuntimeError):
                state._account_reply(code, state.canonical(row), self.key, revoked=True)

    def test_ambiguous_after_delete_is_held(self):
        self.verify.side_effect = [True, False]
        with self.assertRaises(RuntimeError), self.lease():
            pass
        self.assertEqual(self.api.call_count, 2)
        self.gate.denied.assert_not_called()

    def test_storage_denial_required_even_after_account_denial(self):
        self.probe.side_effect = [True, False]
        with self.assertRaises(RuntimeError), self.lease():
            pass
        self.gate.claim_delete.assert_called_once()
        self.gate.denied.assert_not_called()

    def test_drift_blocks_delete(self):
        self.rows.side_effect = [self.active, {**self.active, "c"*32: "boot"}]
        with self.assertRaises(RuntimeError), self.lease():
            pass
        self.gate.claim_delete.assert_not_called()

    def test_uncertain_create_is_not_replayed(self):
        self.api.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError), self.lease():
            self.fail()
        self.assertEqual(self.api.call_count, 1)
        self.gate.claim_delivery.assert_not_called()

    def test_denial_mandatory(self):
        self.gate.denied.return_value = False
        with self.assertRaises(RuntimeError), self.lease():
            pass

    def test_unowned_never_released(self):
        self.gate.owned.return_value = False
        self.gate.drained.return_value = False
        with self.assertRaises(RuntimeError), self.lease():
            self.fail()
        self.gate.claim_delivery.assert_not_called()
        self.gate.claim_delete.assert_not_called()


if __name__ == "__main__":
    unittest.main()
