"""Synthetic keys, temporary receipts and no service or network."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import host_registry as registry


def fingerprint(value):
    return sha256(value.encode()).hexdigest()


class Test(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.signer = Ed25519PrivateKey.generate()
        values = {k:fingerprint(k) for k in registry.Pins.__annotations__}
        values["source"] = values["source"][:40]
        values.update({k:bytes.fromhex(values[k]) for k in registry._KEYS})
        values["signer"] = self.signer.public_key().public_bytes(
            serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        p = registry.Pins(**values)
        self.events = []
        self.commit = None
        self.local = SimpleNamespace(directory=self.path,pins=p,current=lambda:True,
            claim_once=lambda pin: self.events.append("reserve") is None,
            close_once=self.close,closed=lambda digest:self.commit == digest)
        for ctx in (patch.object(registry,"INSTALLATION",self.local),
                    patch.object(registry,"_identity"),patch.object(registry,"_ONCE",Lock())):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.row = dict(registry._fixed(p),jobs={k:"uid-"+k for k in registry.LANES},
                        pins={k:"sha256:"+fingerprint(k) for k in registry.LANES})
        self.raw = registry._canonical(self.row)
        self.sig = self.signer.sign(registry.DOMAIN+self.raw)

    def close(self, result):
        self.events.append("close")
        if result is not None:
            self.commit = sha256((self.path/"signed").read_bytes()[64:]).hexdigest()
        return True

    def refused(self):
        with self.assertRaises((RuntimeError,OSError)):
            registry.load()

    def test_once(self):
        with registry.reserve() as job:
            digest = job.install_once(self.raw,self.sig)
            self.refused()
        self.assertEqual(self.commit,digest)
        self.assertEqual(registry.load(), self.row)
        self.assertEqual(self.events, ["reserve","close"])
        with patch.object(registry,"_ONCE",Lock()), self.assertRaises(RuntimeError), registry.reserve():
            self.fail()
        self.commit = None
        self.refused()

    def test_unknown_signer(self):
        other = Ed25519PrivateKey.generate()
        with self.assertRaises(Exception), registry.reserve() as job:
            job.install_once(self.raw,other.sign(registry.DOMAIN+self.raw))
        self.assertEqual(self.events, ["reserve","close"])
        self.refused()

    def test_disconnect(self):
        with self.assertRaises(EOFError), registry.reserve() as job:
            job.install_once(self.raw,self.sig)
            raise EOFError
        self.assertEqual(self.events, ["reserve","close"])
        self.refused()

    def test_false_closure(self):
        self.local.close_once=lambda result:False
        with self.assertRaises(RuntimeError), registry.reserve() as job:
            job.install_once(self.raw,self.sig)
        self.refused()

    def test_second_input(self):
        with self.assertRaises(RuntimeError), registry.reserve() as job:
            job.install_once(self.raw,self.sig)
            with self.assertRaises(RuntimeError):
                job.install_once(self.raw,self.sig)
        self.refused()

    def test_bad_manifest(self):
        for row in (dict(self.row, command="arbitrary"),dict(self.row,jobs={}),
                    dict(self.row, jobs=dict.fromkeys(registry.LANES,"repeated")),
                    dict(self.row,pins=dict(self.row["pins"],extra="sha256:"+fingerprint("extra"))),
                    dict(self.row,delegation=fingerprint("other")),dict(self.row,network="1"*64),
                    dict(self.row,server_certificate_sha256="2"*64),dict(self.row,owner="1"*64)):
            raw = registry._canonical(row)
            with self.assertRaises(RuntimeError):
                registry._verify(self.local.pins,raw,self.signer.sign(registry.DOMAIN+raw))
        for raw in (self.raw+b" ",b"x"*16385):
            with self.assertRaises(RuntimeError):
                registry._verify(self.local.pins,raw,self.signer.sign(registry.DOMAIN+raw))

    def test_changed_identity(self):
        with self.assertRaises(RuntimeError), registry.reserve() as job:
            self.local.pins = replace(self.local.pins,source="a"*40)
            job.install_once(self.raw,self.sig)
        self.refused()

    def test_tamper(self):
        with registry.reserve() as job:
            job.install_once(self.raw,self.sig)
        (self.path/"signed").write_bytes(self.sig+self.raw+b"\n")
        self.refused()


if __name__ == "__main__":
    unittest.main()
