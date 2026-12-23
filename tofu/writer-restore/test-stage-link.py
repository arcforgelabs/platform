"""Linux only. No external operations. Run with the integration patch applied."""
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import runpy
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import stage_link as link
import stage_custody
from stage_link import owner, native


class Tests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        # Synthetic fixture permits a temporary parent only.
        self.enterContext(patch.object(owner, "_directory", lambda fd:
                          self.assertTrue(os.path.samestat(os.fstat(fd), self.root.lstat()))))
        self.enterContext(patch.object(native, "locked"))
        self.verifier = Path(native.__file__).with_name("stage_plan.py")
        self.pins = link.Pins("a"*40, "b"*64, "/test", "c"*64, native.digest(self.verifier.read_bytes()),
                              "e"*64, int(time.time())+240)
        self.custody = Mock()
        self.custody.current.return_value = self.custody.empty.return_value = self.custody.device.return_value = True
        self.bridge = link.Link(self.pins, self.custody)
        auth = Mock()
        auth.reserve.return_value = auth.exclusive.return_value = True
        self.enterContext(patch.multiple(owner, ROOT=self.root, SOURCE=self.pins.source, DIGEST=self.pins.bundle,
                                        AUTHORITY=auth, RETIREMENT=Mock(), PLAN_LINK=self.bridge))
        self.enterContext(patch.object(native, "INSTALLATION", self.bridge))
        self.j = owner._Owner(self.enterContext(ExitStack()))
        if link.SPEND is not None:
            import stage_linode
            from stage_linode_ipc import Planner
            attempt = owner.Attempt(self.pins.source, self.pins.bundle, owner.delivery.HOST,
                owner.delivery.PREFIX + self.pins.bundle + ".json", "d"*64)
            peer = object.__new__(Planner)
            peer.phase, peer.seq, peer.account = "plan", 0, link.SPEND.account
            peer.pins = Mock(window=auth.window, attempt=attempt)
            peer.pin = auth.window.check(attempt)
            peer._check = Mock()
            link.SPEND.executor.linode = Mock(site=peer)
            self.enterContext(patch.object(stage_linode,"INSTALLATION", peer))
        self.a = self.j.begin()
        if link.SPEND is not None:
            self.assertIs(self.a, attempt)
            peer._check.assert_called_once_with()
        self.j.reserve(self.a.digest, self.a.nonce)
        self.etag = '"' + '0'*32 + '"'
        self.j.probe(self.a.nonce, self.etag, owner.delivery._different(self.etag))
        self.ticket = dict(digest=self.a.digest, issued=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           signature="f"*64, key_id="synthetic-key-id-123", session_token="fake-token-for-fixture")
        self.fd = os.memfd_create("test", os.MFD_ALLOW_SEALING)
        self.addCleanup(os.close, self.fd)
        self.blob = native.canonical(dict(meta={"key_provider.pbkdf2.state": {}}, encrypted_data="synthetic", encryption_version="v0"))
        os.write(self.fd, self.blob)
        self.digest = native.digest(self.blob)

    def claim(self):
        return self.bridge.claim(self.a.source, self.a.digest)

    def exercise(self, action):
        self.j.qualified(self.a.nonce, self.etag)
        @contextmanager
        def review(source):
            attempt, ticket = self.claim()
            self.assertEqual(attempt, self.a)
            self.assertTrue(ticket == self.ticket)
            if action == "claimed-token":
                ticket["session_token"] = "replacement-token"
            if action == "reader-token":
                reader = native.Reader(self.bridge, source, attempt, ticket, {}, self.fd)
                reader.ticket = dict(ticket, session_token="replacement-token")
                with self.assertRaises(RuntimeError):
                    reader.check()
                self.assertTrue(self.bridge.closed)
            b = self.bridge.binding
            if action == "duplicate-claim":
                self.claim()
            if action == "lost":
                self.custody.device.return_value = False
            if action == "unbound":
                self.bridge.current(source, self.a.digest, b, self.digest)
            if action == "expired":
                self.bridge.limit = 0
            self.assertTrue(self.bridge.current(source, self.a.digest, b, None))
            if action != "unsealed":
                fcntl.fcntl(self.fd, fcntl.F_ADD_SEALS, native.SEALS)
            self.bridge.bind(b, self.digest if action != "wrong" else "0"*64, self.fd)
            if action == "duplicate-bind":
                self.bridge.bind(b, self.digest, self.fd)
            if action == "changed":
                (self.root/"plan-bound").write_bytes(b"{}")
            self.assertTrue(self.bridge.current(source, self.a.digest, b, self.digest))
            yield link._public(source, self.a.digest, b, self.digest) + (b"extra" if action == "extra" else b"")
        with patch.object(native, "review", review), self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.assertTrue(self.bridge.closed)
        self.custody.device.return_value = True
        with self.assertRaises(RuntimeError):
            self.claim()
        self.assertFalse((self.root/"boot-verified").exists())
        self.assertEqual(self.custody.present.call_count, int(action=="success"))

    def test_bound(self):
        self.exercise("success")
        for name in ("plan-bound","plan-claimed"):
            path = self.root/name
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            for key in ("key_id", "session_token", "signature", "issued"):
                self.assertNotIn(self.ticket[key], path.read_text())
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)

    def test_native_reader(self):
        fixture = runpy.run_path(str(self.verifier.with_name("test-stage-plan.py")))["Plan"]()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.doc["variables"]["boot_ticket"]["value"] = self.ticket
        operations = []

        def check(reader):
            self.assertIs(reader.owner.current(reader.source, reader.bundle, reader.binding, reader.plan), True)

        def run(reader, args, *, plan=False, show=False):
            operations.append(args[0])
            check(reader)
            if plan:
                os.write(reader.fd, self.blob)
            if show:
                return native.canonical(fixture.doc)

        self.j.qualified(self.a.nonce, self.etag)
        with patch.object(native, "profile", return_value={}), patch.multiple(native.Reader, check=check, _run=run), \
                self.assertRaisesRegex(RuntimeError, "cannot establish boot"):
            self.j.consume(self.ticket)
        self.assertEqual(operations, ["init", "plan", "show", "show"])
        self.custody.present.assert_called_once_with(
            link._public(self.a.source, self.a.digest, self.bridge.binding, self.digest), self.bridge.end)
        self.assertTrue(self.bridge.closed)

    def test_unqualified(self):
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.assertFalse(self.bridge.used)

    def test_ambiguous_mode(self):
        with patch.object(owner, "PRIVATE_PLAN", Mock()), self.assertRaises(RuntimeError):
            owner.route()

    def test_alias_rejected_before_delivery(self):
        for fence, issuer in ((self.custody, Mock()), (Mock(), self.custody)):
            with patch.multiple(owner, AUTHORITY=None, RETIREMENT=None), patch.object(owner, "deliver") as start, \
                    patch.object(stage_custody, "Authority") as authority, self.assertRaises(RuntimeError):
                stage_custody.deliver(Mock(), None, fence, issuer, Mock())
            authority.assert_not_called()
            start.assert_not_called()

    def test_changed_in_owner_callback(self):
        self.j.qualified(self.a.nonce, self.etag)
        def change(attempt):
            self.ticket["session_token"] = "replacement-token"
            return True
        owner.AUTHORITY.exclusive.side_effect = change
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.assertFalse(self.bridge.used)
        self.assertTrue((self.root/"offered").exists())

    def test_changed_in_custody_callback(self):
        def change(*args):
            self.bridge.ticket = dict(self.bridge.ticket, session_token="replacement-token")
            return True
        self.custody.current.side_effect = change
        self.exercise("changed-in-callback")
        self.assertFalse((self.root/"plan-claimed").exists())
        self.assertIsNone(self.bridge.ticket)
        self.assertTrue(all(b"replacement-token" not in f.read_bytes() for f in self.root.iterdir()))

    def test_nonempty(self):
        self.custody.empty.return_value = False
        self.exercise("nonempty")
        self.assertFalse((self.root/"plan-claimed").exists())

    def test_stale_offer(self):
        self.ticket["issued"] = "2000-01-01T00:00:00Z"
        self.j.qualified(self.a.nonce, self.etag)
        with self.assertRaises(RuntimeError):
            self.j.consume(self.ticket)
        self.assertFalse(self.bridge.used)


for action in ("duplicate-claim", "duplicate-bind", "expired", "unbound", "lost", "changed", "wrong", "unsealed",
               "extra", "claimed-token", "reader-token"):
    setattr(Tests, "test_" + action.replace("-", "_"), lambda self, case=action: self.exercise(case))

if __name__ == "__main__":
    unittest.main()
