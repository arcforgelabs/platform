"""Offline boundary checks. No provider requests or psql executions."""
from dataclasses import asdict, replace
from datetime import datetime, timezone
from email.message import Message
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import planet_rotation as p


class Rotation(TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        now = int(p.time.time())
        self.branch, self.host = "a12345678901", "example.psdb.cloud"
        self.roles = tuple(p.Role(name, "id" + str(i), "pscale_api_x" + str(i), 20000+i, now+9000)
                           for i,name in enumerate(p.LABELS))
        pin = p.digest([p.BASE, self.host, self.branch, [asdict(r) for r in self.roles]])
        self.order = p.Order("123", "create", "writer", "1"*64, pin, now, now+300)
        self.custody = {}
        self.identity = "fixture"
        self.ref = p.sha256(self.identity.encode()).hexdigest()
        self.signer = Ed25519PrivateKey.generate()
        self.secret = "x"*48
        self.reader = lambda *_:(self.identity,self.secret)
        gate = p.VerifiedReader(pin, self.ref, self.signer.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw),
                                self.reader, self.attest, lambda:True)
        self.cfg = p.Config(root, self.host, self.branch, self.roles, pin, gate,
                            lambda *_: self.order, self.retain, lambda o,l: self.custody[o,l])
        self.enterContext(patch.object(p, "CONFIG", self.cfg))
        if os.getuid() == 0:
            self.enterContext(patch.object(p.os, "getuid", return_value=1234))
            self.enterContext(patch.object(p.os, "geteuid", return_value=1234))
            self.enterContext(patch.object(p, "private", lambda _: None))
        self.http = self.enterContext(patch.object(p, "HTTPSConnection"))
        self.cmd = self.enterContext(patch.object(p.subprocess, "run"))
        self.conn = self.http.return_value
        self.conn.debuglevel = 0
        self.posts = []
        self.headers = Message()
        self.headers["Content-Type"] = "application/json"
        self.conn.getresponse.side_effect = self.response

    def attest(self, pin, ref, nonce):
        data = p.canonical(dict(pair=pin,token_ref=ref,nonce=nonce,challenge=p.digest([nonce,"x"*48])))
        return self.signer.sign(p.TOKEN_DOMAIN+data)

    def retain(self, order, label, row):
        self.assertNotIn((order,label),self.custody)
        self.custody[order,label] = row
        return True

    def response(self):
        method, path = self.conn.request.call_args.args
        self.assertEqual(self.http.call_args.args, (p.API,))
        self.assertTrue(path.startswith(p.BASE))
        role = next(r for r in self.roles if p.BASE+r.provider_id == path.removesuffix("/reset"))
        data = dict(id=role.provider_id, name="pilot-2059-"+role.label, base_username=role.user,
                    username=role.user+"."+self.branch, access_host_url=self.host, ready=True,
                    branch=dict(name="main",id=self.branch,deleted_at=None), inherited_roles=[],
                    with_replication=False, default=False, expired=False, deleted_at=None, dropped_at=None,
                    disabled_at=None, drop_failed=None,
                    expires_at=datetime.fromtimestamp(role.expiry,timezone.utc).isoformat())
        if method == "POST":
            self.posts.append(role.label)
            data["password"] = "synthetic-"+str(len(self.posts))
        return SimpleNamespace(status=200, headers=self.headers, length=0, getheader=self.headers.get,
                               read=lambda size: json.dumps(data).encode())

    def test_two_roles_cleanup_and_replay(self):
        bundle = p.acquire("123")
        self.assertEqual(set(bundle), {"runner_db","writer_db"})
        with self.assertRaises(RuntimeError):
            p.acquire("123")
        self.assertEqual(self.posts, ["claim","writer"])
        self.cmd.side_effect = [SimpleNamespace(returncode=2,stdout=b"",stderr=(
            'psql: error: connection to server at "example.psdb.cloud" (192.0.2.1), port 5432 failed: '
            'FATAL:  password authentication failed for user "pscale_api_x0"\n').encode()),
            SimpleNamespace(returncode=0,stdout=b"pscale_api_x0|pscale_api_x0|runner_canary|20000|t\n",stderr=b"")]
        self.assertTrue(p.cleanup("123","claim"))
        with self.assertRaises(RuntimeError):
            p.cleanup("123","claim")
        self.assertEqual(self.posts, ["claim","writer","claim"])
        self.assertFalse(any("synthetic-" in f.read_text() for f in self.cfg.directory.iterdir()))

    def test_network_failure_never_proves_retirement(self):
        p.acquire("123")
        self.cmd.return_value = SimpleNamespace(returncode=2,stdout=b"",stderr=b"Connection refused\n")
        with self.assertRaises(RuntimeError):
            p.cleanup("123","claim")
        self.assertFalse(any(f.name.endswith("-checked") for f in self.cfg.directory.iterdir()))

    def test_lost_response_forbids_second_reset(self):
        def lost():
            reply = self.response()
            if self.posts == ["claim"] and self.conn.request.call_args.args[0] == "POST":
                raise TimeoutError()
            return reply
        self.conn.getresponse.side_effect = lost
        with self.assertRaises(RuntimeError):
            p.acquire("123")
        with self.assertRaises(RuntimeError):
            p.cleanup("123","claim")
        self.assertEqual(self.posts,["claim"])
        self.cmd.assert_not_called()

    def test_wrong_id_or_scope(self):
        with patch.object(p, "CONFIG", replace(self.cfg, roles=(replace(self.roles[0], provider_id="other"), *self.roles[1:]))):
            with self.assertRaises(RuntimeError):
                p.acquire("123")
        self.http.assert_not_called()
        self.order = replace(self.order, operation="remove")
        self.assertEqual(set(p.acquire("123")),{"database"})
        self.assertEqual(self.posts,["writer"])
        with self.assertRaises(RuntimeError):
            p.cleanup("123","approver")
        self.assertEqual(self.posts,["writer"])

    def test_redirect_refused(self):
        self.headers["Location"] = "https://example.invalid"
        with self.assertRaises(RuntimeError):
            p.acquire("123")
        self.assertEqual(self.conn.request.call_count,1)
        self.assertEqual(self.posts,[])

    def test_keylog_environment_refused(self):
        with patch.dict(os.environ, {"SSLKEYLOGFILE": "/dev/null"}), self.assertRaises(RuntimeError):
            p.acquire("123")
        self.http.assert_not_called()

    def test_token_id_changed(self):
        self.identity = "other"
        with self.assertRaises(RuntimeError):
            p.acquire("123")
        self.http.assert_not_called()

    def test_credential_changed_after_get(self):
        def swap():
            row = self.response()
            self.secret = "z"*48
            return row
        self.conn.getresponse.side_effect = swap
        with self.assertRaises(RuntimeError):
            p.acquire("123")
        self.assertEqual(self.conn.request.call_count,1)
        self.assertEqual(self.posts,[])
        self.assertFalse(any("x"*48 in f.read_text() for f in self.cfg.directory.iterdir()))
