"""Isolated synthetic watcher tests. No real credentials or provider calls."""
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import stage_watch as watch
from stage_readback import Readback
from stage_vault import OwnerPort

fixture = import_module("test-stage-provider").Provider


class Death(unittest.TestCase):
    request = fixture.request
    observe = fixture.observe
    serve = fixture.serve

    def setUp(self):
        self.parent_probe = self.enterContext(patch("stage_vault.ParentProbe")).return_value
        self.parent_probe.before.return_value = self.parent_probe.denied.return_value = True
        fixture.setUp(self)
        directory = os.open(self.enterContext(tempfile.TemporaryDirectory()), os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, directory)
        object.__setattr__(self.local.window, "uid", os.getuid())
        pool = self.enterContext(ThreadPoolExecutor(1))
        child = subprocess.Popen([sys.executable, "-I", "-B", "-c", "import sys; sys.stdin.read()"],
                                 stdin=subprocess.PIPE)
        self.addCleanup(child.wait)
        self.addCleanup(child.stdin.close)
        self.owner = child
        # Stand in for the private pre-provisioned ledger transport.
        class Endpoint:
            def __getattr__(_, name):
                return getattr(self.monitor.ledger, name)
        endpoint = Endpoint()
        self.local.source = OwnerPort(self.local.window, self.local.attempt, endpoint)
        self.broker = self.local.broker = watch.provider.Resident(
            self.local.window, self.local.attempt, self.local.mint, self.local.api,
            endpoint, self.local.source)
        inventory = Readback(self.local.window, self.local.attempt, self.local.mint, self.local.api)
        self.evidence = Mock()
        self.evidence.read.side_effect = self.report
        self.trusted = True
        self.monitor = watch.Watch(directory, self.local.window, self.local.attempt, child.pid,
                                   inventory, self.evidence, self.broker, self.parent_probe)
        self.local.ledger = self.monitor.ledger
        self.local.observer = self.monitor
        self.result = pool.submit(self.monitor.supervise)
        self.assertTrue(self.monitor.ready.wait(2))

    def report(self, binding, phase, nonce):
        result = dict(binding=binding, phase=phase, nonce=nonce, principal=self.principal,
                      end=self.local.window.end)
        if phase == "armed":
            self.assertIn("watch-intent", self.local.ledger.records)
            self.assertEqual(self.posts, [])
            return dict(result, exclusive=True, external_cutoff=True, no_reissue=True)
        if phase == "created":
            return dict(result, parent=self.parent, request_verified=self.trusted, exclusive=True)
        if phase == "drained":
            return dict(result, drained=True, no_reissue=True)
        self.assertEqual(phase, "denied")
        return dict(result, parent=self.parent, drained=True,
                    control_succeeded=True, no_reissue=True)

    def lost(self):
        self.owner.stdin.close()
        self.owner.wait(timeout=2)
        return self.result.result(timeout=3)

    def test_normal(self):
        self.assertTrue(watch.provider.provision())
        self.assertTrue(self.result.result(timeout=2))
        self.assertEqual(len(self.deletes), 1)
        self.assertIn("delete-submit", self.local.ledger.records)

    def test_expired_before_create(self):
        self.broker.limit = 0
        with self.assertRaises(RuntimeError):
            watch.provider.provision()
        self.assertFalse(self.lost())
        self.assertEqual(self.posts, [])

    def test_uncertain_submission_holds_even_without_provider_effect(self):
        expiry = watch.provider._Expiry(self.local)
        expiry.issue()
        ledger = self.local.ledger
        ledger.stop(expiry.binding)
        self.broker.drain(expiry.binding)
        ledger.revoke_once(expiry.binding, expiry.parent)
        ledger.claim_delete(expiry.binding, expiry.parent)
        with self.assertRaises(RuntimeError):
            self.lost()
        self.assertNotIn("closed", ledger.records)
        self.assertEqual(self.deletes, [])

    def test_no_seal_before_readback(self):
        expiry = watch.provider._Expiry(self.local)
        request = self.broker.proposal()
        binding = watch.sha256(request).hexdigest()
        self.local.ledger.reserve(expiry.pin, binding, request)
        self.monitor.read(binding, "reserved", "f"*64)
        parent = self.broker.create(binding)
        with self.assertRaises(RuntimeError):
            self.broker.seal(binding, parent)
        self.assertIsNone(self.local.source._vault)
        self.assertFalse(self.lost())
        self.assertEqual(len(self.deletes), 1)

    def test_owner_lost_during_issuance(self):
        import time
        expiry = watch.provider._Expiry(self.local)
        expiry.issue()
        expiry.arm(expiry.pin, self.parent, self.local.window.end)
        data = watch.canonical(dict(bucket=watch.provider.BUCKET,
            objects=["boot/" + self.local.window.digest + ".json"],
            actions=["GetObject", "PutObject", "DeleteObject"],
            parentAccessKeyId=self.parent, ttlSeconds=1140))
        with self.assertRaises(RuntimeError):
            with self.local.source.open_once(expiry.pin, self.parent, data):
                self.owner.stdin.close()
                self.owner.wait(timeout=2)
                until = time.monotonic() + 2
                while not self.local.source._stopped and time.monotonic() < until:
                    time.sleep(0.01)
                self.assertTrue(self.local.source._stopped)
                self.assertEqual(self.deletes, [])
        self.assertFalse(self.result.result(timeout=3))
        self.assertEqual(len(self.deletes), 1)

    def test_owner_loss_slow_post_retires_authenticated_id(self):
        import socket
        from threading import Event
        import time
        from unittest.mock import patch
        import stage_ipc as ipc

        # Keep real pidfd supervision, ledger and broker. Stand in only for
        # supervisor peer provisioning, and advance the wire clock during POST.
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        for sock in (a, b):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            sock.settimeout(3)
        uid = self.local.window.uid
        parties = [ipc.Party(i+50, uid+j, uid+j, i+10) for i, j in enumerate((1, 0, 2, 3))]
        pins = ipc.Pins(*parties, self.local.window, self.local.attempt, time.monotonic_ns()+1190_000_000_000)
        submitted, finish = Event(), Event()
        tick = Mock(wraps=time)
        offset = 0
        tick.monotonic_ns.side_effect = lambda: time.monotonic_ns() + offset

        def delayed(api, method, *args):
            reply = self.request(api, method, *args)
            if method == "POST":
                submitted.set()
                self.assertTrue(finish.wait(3))
            return reply

        self.local.mint.Api.request.side_effect = delayed
        with patch.object(ipc, "time", tick), patch.object(ipc._Wire, "_ready"), ThreadPoolExecutor(2) as pool:
            service = pool.submit(ipc.serve_watch_broker, b, pins, self.broker)
            try:
                self.monitor.broker = ipc.watch_broker(a, pins)
                issuing = pool.submit(watch.provider._Expiry(self.local).issue)
                self.assertTrue(submitted.wait(2))
                self.owner.stdin.close()
                self.owner.wait(timeout=2)
                until = time.monotonic()+2
                while not self.broker.stopped and time.monotonic() < until:
                    time.sleep(0.005)
                self.assertTrue(self.broker.stopped)
                offset = 45_000_000_000
                finish.set()
                with self.assertRaises(RuntimeError):
                    issuing.result(timeout=2)
                self.assertFalse(self.result.result(timeout=3))
                self.assertEqual(self.deletes, [watch.provider.BASE + "/" + self.parent])
                self.assertIn("received", self.local.ledger.records)
                self.assertIn("closed", self.local.ledger.records)
                self.assertIsNone(self.local.source._vault)
            finally:
                finish.set()
                a.close()
                self.assertFalse(service.result(timeout=4))

    def test_death(self):
        watch.provider._Expiry(self.local).issue()
        self.assertFalse(self.lost())
        self.assertIn("closed", self.local.ledger.records)
        self.assertEqual(len(self.deletes), 1)

    def test_lost_response_untrusted_name(self):
        self.fault, self.trusted = "lost", False
        with self.assertRaises(TimeoutError):
            watch.provider._Expiry(self.local).issue()
        with self.assertRaises(RuntimeError):
            self.lost()
        self.assertEqual(self.deletes, [])

    def test_uncertain_delete_never_replayed(self):
        self.fault = "uncertain"
        with self.assertRaises(RuntimeError):
            watch.provider.provision()
        with self.assertRaises(RuntimeError):
            self.lost()
        self.assertNotIn("closed", self.local.ledger.records)
        self.assertEqual(len(self.deletes), 1)
        self.assertIn("delete-submit", self.local.ledger.records)

    def test_scope_drift(self):
        self.fault = "scope"
        with self.assertRaises(ValueError):
            watch.provider._Expiry(self.local).issue()
        with self.assertRaisesRegex(RuntimeError, "^Staging refused$"):
            self.lost()
        self.assertEqual(self.deletes, [])
        self.assertNotIn("watch-active", self.local.ledger.records)

    def test_lost_owner_reply_after_broker_receipt(self):
        broker = self.broker
        create = broker.create
        def unplug(binding):
            create(binding)
            raise TimeoutError
        broker.create = unplug
        with self.assertRaises(TimeoutError):
            watch.provider._Expiry(self.local).issue()
        self.assertFalse(self.lost())
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(len(self.deletes), 1)

    def test_death_after_revoke_intent_before_delete(self):
        expiry = watch.provider._Expiry(self.local)
        expiry.issue()
        ledger = self.local.ledger
        self.assertTrue(ledger.stop(expiry.binding))
        self.assertTrue(self.broker.drain(expiry.binding))
        self.assertTrue(ledger.revoke_once(expiry.binding, expiry.parent))
        self.assertNotIn("delete-submit", ledger.records)
        self.assertFalse(self.lost())
        self.assertIn("closed", ledger.records)
        self.assertEqual(len(self.deletes), 1)
        with self.assertRaises(RuntimeError):
            self.broker.revoke(expiry.binding, expiry.parent)
        self.assertEqual(len(self.deletes), 1)

    def test_death_after_reply_before_close(self):
        expiry = watch.provider._Expiry(self.local)
        expiry.issue()
        ledger = self.local.ledger
        ledger.stop(expiry.binding)
        self.broker.drain(expiry.binding)
        expiry._revoke()
        self.assertIn("deleted", ledger.records)
        self.assertFalse(self.lost())
        self.assertEqual(len(self.deletes), 1)
        self.assertIn("closed", ledger.records)

    def test_absence_is_not_denial(self):
        watch.provider._Expiry(self.local).issue()
        self.parent_probe.denied.return_value = False
        with self.assertRaises(RuntimeError):
            self.lost()
        self.assertNotIn("closed", self.local.ledger.records)
