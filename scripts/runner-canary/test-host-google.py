"""Synthetic, independently signed registry. No credentials or live jobs."""
from dataclasses import replace
from importlib import import_module
from threading import Lock
from unittest.mock import patch
import unittest

import host_google as boot
import host_registry as registry
from supervised_install import digest


class Test(unittest.TestCase):
    def setUp(self):
        fixture = import_module("test-host-registry").Test()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.installed = dict(qualification=fixture.local.pins.qualification)
        self.number = "100"
        self.subjects = {k:str(1000000000+i) for i,k in enumerate(registry.LANES)}
        inventory = boot.cloud_jobs.inventory(self.number, self.subjects)
        self.p = p = replace(fixture.local.pins, delegation=digest(self.installed))
        fixture.local.pins = p
        for ctx in (patch.object(boot, "_ONCE", Lock()),
                    patch.object(boot.writer_release, "DELEGATION_SHA256", p.delegation),
                    patch.object(boot.writer_release, "ISSUER_QUALIFICATION", p.qualification),
                    patch.object(boot.cloud_jobs, "APPROVED_INVENTORY", inventory),
                    patch.object(registry, "INVENTORY", inventory)):
            ctx.start()
            self.addCleanup(ctx.stop)
        for module in (boot.cloud_jobs,boot.cloud_relay,boot.cloud_proof,boot.cloud_responder,
                       boot.cloud_https,boot.cloud_invoke):
            for name in ("IDENTITY","OWNER_KEY","REPO_KEY","GITHUB_KEY","ORIGINAL_KEY","REVIEW_KEY","REGISTRY"):
                if hasattr(module,name):
                    self.addCleanup(setattr,module,name,getattr(module,name))
        self.row = dict(registry._fixed(p),pins=fixture.row["pins"],jobs=fixture.row["jobs"])
        raw = registry._canonical(self.row)
        with registry.reserve() as attempt:
            attempt.install_once(raw, fixture.signer.sign(registry.DOMAIN+raw))
        self.path = fixture.path

    def bind(self):
        return boot.bind_once(self.installed, self.number, self.subjects)

    def test_load_and_no_rebind(self):
        images, jobs = self.bind()
        self.assertEqual((images,jobs),(self.row["pins"],self.row["jobs"]))
        trust = boot.cloud_readers._pins()
        self.assertEqual(boot.cloud_invoke.REGISTRY,digest([trust.inventory,images,jobs,self.p.delegation]))
        self.assertIsNone(boot.cloud_listener.INSTALLATION)
        self.assertIsNone(boot.cloud_assignment.AUTHORITY)
        with self.assertRaises(RuntimeError):
            self.bind()

    def test_wrong_inventory(self):
        self.number = "101"
        with self.assertRaises(RuntimeError):
            self.bind()
        self.assertIsNone(boot.cloud_jobs.IDENTITY)

    def test_no_issuer(self):
        boot.writer_release.ISSUER_QUALIFICATION = None
        with self.assertRaises(RuntimeError):
            self.bind()

    def test_existing_registry(self):
        boot.cloud_invoke.REGISTRY = "b"*64
        with self.assertRaises(RuntimeError):
            self.bind()
        self.assertEqual(boot.cloud_invoke.REGISTRY,"b"*64)

    def test_missing_closure(self):
        (self.path / "closed").unlink()
        with self.assertRaises(RuntimeError):
            self.bind()
        self.assertIsNone(boot.cloud_jobs.IDENTITY)

    def test_closure_lost_after_read(self):
        real = boot.cloud_https.deployment
        def interrupt(*args):
            real(*args)
            (self.path / "closed").unlink()
        with patch.object(boot.cloud_https, "deployment", side_effect=interrupt):
            with self.assertRaises(RuntimeError):
                self.bind()
        self.assertIsNone(boot.cloud_jobs.IDENTITY)

    def test_postload_drift(self):
        real = boot.cloud_https.deployment
        def interrupt(*args):
            real(*args)
            boot.writer_release.ISSUER_QUALIFICATION = None
        with patch.object(boot.cloud_https, "deployment", side_effect=interrupt):
            with self.assertRaises(RuntimeError):
                self.bind()
        self.assertIsNone(boot.cloud_jobs.IDENTITY)
        self.assertIsNone(boot.cloud_invoke.REGISTRY)
        self.assertIsNone(boot.cloud_proof.GITHUB_KEY)


if __name__ == "__main__":
    unittest.main()
