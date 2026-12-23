"""Failure paths for the irreversible owner operation. No real API or token."""
from pathlib import Path
import runpy
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import stage_provider as provider


class Provider(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(provider, "_quiet"))  # mocked Api only
        mint = SimpleNamespace(**runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/cloudflare/mint-token")))
        self.principal, self.parent, self.group = "a"*32, "b"*32, "c"*32
        self.grants, self.posts, self.deletes = {}, [], []
        self.fault = None
        self.enterContext(patch.object(mint.Api, "__init__", lambda *args: None))
        self.enterContext(patch.object(mint.Api, "close", lambda *args: None))
        self.enterContext(patch.object(mint.Api, "request", autospec=True, side_effect=self.request))
        api = mint.Api("unused")
        api.account, api.curl, api.base = provider.ACCOUNT, mint.CURL, provider.BASE
        now = int(time.time())
        w = provider.custody.Window("a"*40, "b"*64, 777, now-1, now+1199)
        delivery = provider.custody.owner.delivery
        attempt = provider.custody.owner.Attempt(w.source, w.digest, delivery.HOST,
                                                delivery.PREFIX + w.digest + ".json", "c"*64)
        ledger, observer, source = Mock(), Mock(), Mock()
        for method in ("current", "reserve", "verified_parent", "claim_post", "claim_delete", "deleted", "received", "stop", "revoke_once", "closed"):
            getattr(ledger, method).return_value = True
        for method in ("current", "seal_once", "drain"):
            getattr(source, method).return_value = True
        observer.read.side_effect = self.observe
        self.local = SimpleNamespace(api=api, mint=mint, window=w, attempt=attempt, ledger=ledger,
                                     observer=observer, source=source, serve=self.serve)
        self.enterContext(patch.multiple(provider, INSTALLATION=self.local, PRINCIPAL=self.principal,
                                        GROUP=self.group))

        Provider.connect(self)
        ledger.reserve.side_effect = lambda pin,binding,data: self.local.broker.arm(binding, data)

    def connect(self):
        local = self.local
        local.broker = provider.Resident(local.window, local.attempt, local.mint, local.api,
                                         local.ledger, local.source)

    def observe(self, binding, phase, nonce):
        w = self.local.window
        body = provider._body(self.local, w.check(self.local.attempt))
        reply = dict(binding=binding, phase=phase, nonce=nonce, principal=self.principal,
                     name=body["name"], end=w.end, parent=None if phase == "reserved" else self.parent,
                     inventory_complete=True, external_cutoff=True)
        if phase == "absent":
            reply.update(absent=True, denied=self.fault != "denial", drained=True)
        elif phase == "active":
            reply.update(active=True, scope_verified=True)
        else:
            reply.update(absent=True, reserved=True)
        return reply

    def request(self, api, method, path, body=None):
        base = provider.BASE
        if method == "GET" and path == base + "/verify":
            master = api is self.local.api
            token = self.principal if master else self.parent
            return dict(result=dict(id="e"*32 if self.fault == "identity" and master else token, status="active"))
        if method == "GET" and path == base + "/permission_groups":
            return dict(result=[dict(name=provider.ROLE, id=self.group, scopes=[provider.SCOPE])])
        if method == "GET" and path == base + "?per_page=50&page=1":
            rows = [dict(id=self.principal, name="existing")] + list(self.grants.values())
            return dict(result=rows, result_info=dict(page=1, total_pages=1, total_count=len(rows), count=len(rows)))
        if method == "POST" and path == base:
            self.posts.append(body)
            self.grants[self.parent] = dict(body, id=self.parent, status="active")
            if self.fault == "lost":
                raise TimeoutError
            if self.fault == "late":
                self.local.ledger.current.return_value = False
            return dict(result=dict(id=self.parent, value="fixture"*6))
        if method == "GET" and path == base + "/" + self.parent:
            row = self.grants[self.parent].copy()
            if self.fault == "expiry":
                row["expires_on"] = "2099-01-01T00:00:00Z"
            if self.fault == "scope":
                row["policies"] = []
            return dict(result=row)
        if method == "DELETE" and path == base + "/" + self.parent:
            self.deletes.append(path)
            del self.grants[self.parent]
            if self.fault == "uncertain":
                raise TimeoutError
            return dict(result=dict(id=self.parent))
        self.fail("out of scope")

    def serve(self, pin, parent, expiry):
        self.assertTrue(expiry.arm(pin, parent, self.local.window.end))
        return expiry.retire(pin, parent, self.local.window.end)

    def test_owner_limited_to_one_window(self):
        self.assertTrue(provider.provision())
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(provider.datetime.fromisoformat(self.posts[0]["expires_on"]).timestamp(),
                         self.local.window.end)
        self.assertEqual(self.posts[0]["policies"], [dict(effect="allow", resources=provider.RESOURCE,
                                                          permission_groups=[dict(id=self.group)])])
        self.local.source.seal_once.assert_called_once()
        self.assertEqual(self.deletes, [provider.BASE + "/" + self.parent])

    def test_wrong_principal(self):
        self.fault = "identity"
        with self.assertRaises(RuntimeError):
            provider.provision()
        self.assertEqual(self.posts, [])
        self.local.source.seal_once.assert_not_called()

    def test_bad_or_missing_reply_never_releases(self):
        for self.fault in ("lost", "late", "expiry", "scope", "uncertain", "denial"):
            with self.subTest(fault=self.fault):
                self.grants.clear()
                Provider.connect(self)
                self.local.ledger.current.return_value = True
                self.local.source.reset_mock()
                self.deletes.clear()
                self.posts.clear()
                with self.assertRaises(RuntimeError):
                    provider.provision()
                expected = [] if self.fault in ("lost", "expiry", "scope") else [provider.BASE + "/" + self.parent]
                self.assertEqual(self.deletes, expected)
                self.assertEqual(len(self.posts), 1)
                self.assertEqual(self.local.observer.read.call_args.args[1], "absent")
                if self.fault not in ("uncertain", "denial"):
                    self.local.source.seal_once.assert_not_called()


class Isolation(unittest.TestCase):
    def test_private_error_sink(self):
        # Exercise the real pinned Api.request and die in disposable processes.
        root = Path(__file__).resolve().parents[2]
        code = """
import sys, runpy
from types import SimpleNamespace
from unittest.mock import patch
sys.path[:0] = sys.argv[1:3]
import stage_provider as provider
mint = runpy.run_path(sys.argv[3])
api = object.__new__(mint["Api"])
api.curl, api.config, api.refused = "/unused", "/unused", False
result = SimpleNamespace(returncode=0, stdout=b'{"success":false,"errors":[{"message":"SENTINEL_2059"}]}')
with patch("subprocess.run", return_value=result) as transport:
    try:
        provider._request(api, "GET", provider.BASE + "/verify")
    except RuntimeError as error:
        print("private" if api.refused and transport.call_count == 1 else "blocked", str(error))
    else:
        raise AssertionError("unexpected success")
"""
        args = [sys.executable, "-IB", "-c", code, str(Path(__file__).parent.resolve()),
                str(root / "scripts/runner-canary"), str(root / "scripts/cloudflare/mint-token")]
        for sink, expected in ((subprocess.PIPE, b"blocked "), (subprocess.DEVNULL, b"private ")):
            result = subprocess.run(args, stdout=subprocess.PIPE, stderr=sink, timeout=10)
            self.assertNotIn(b"SENTINEL_2059", result.stdout + (result.stderr or b""))
            self.assertEqual(result.returncode, 0)
            self.assertTrue(result.stdout.startswith(expected))


if __name__ == "__main__":
    unittest.main()
