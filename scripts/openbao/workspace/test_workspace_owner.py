import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import workspace_owner as w


class OwnerCheck(unittest.TestCase):
    def setUp(self):
        now = int(time.time())
        self.order = dict(action="install", node=2, start=now-1, end=now+120,
                          cluster=w.digest("expected"), pins=w.digest(["fixed"]))
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.record = w.Journal(self.fd, self.order)
        self.identity = ("accessor", "uuid")
        self.client = w.Client(self.order, "fixture-session")

    @patch("workspace_owner.HTTPSConnection")
    def test_stop_on_leadership_change(self, transport):
        response = transport.return_value.getresponse.return_value
        response.status = 307
        response.read.return_value = b""
        with patch.object(self.client, "healthy"), self.assertRaises(ValueError):
            self.client.write(w.CONFIG, {})
        request = transport.return_value.request
        request.assert_called_once()
        self.assertEqual(request.call_args.args[3]["X-Vault-No-Request-Forwarding"], "1")

    def test_one_install(self):
        with self.assertRaises(ValueError):
            self.record.begin("other")
        self.record.begin("fixed")
        with self.assertRaises(FileExistsError):
            self.record.begin("fixed")
        self.record.record_mount(self.identity)
        self.record.configured(self.identity)
        self.assertEqual({p.name for p in self.path.iterdir()}, {"begun", "mount", "rollback", "configured"})
        self.record._check("rollback", [w.digest(self.order), w.digest(self.identity)])
        self.assertTrue(all(b"accessor" not in p.read_bytes() for p in self.path.iterdir()))

    def test_partial_install_withdrawal(self):
        self.record.begin("fixed")
        self.record.record_mount(self.identity)
        order = dict(action="withdraw", installation=w.digest(self.order),
                     identity=w.digest(self.identity))
        journal = w.Journal(self.fd, order)
        with self.assertRaises(ValueError):
            journal.authorize_removal(("other", "uuid"))
        journal.authorize_removal(self.identity)
        with self.assertRaises(FileExistsError):
            journal.authorize_removal(self.identity)
        journal.removed(self.identity)

    def test_link_refusal(self):
        (self.path / "begun").symlink_to(self.path / "foreign")
        with self.assertRaises(OSError):
            self.record.begin("fixed")
        self.assertFalse((self.path / "foreign").exists())

    @patch("workspace_owner.HTTPSConnection")
    def test_paths(self, transport):
        for path in ("auth/jwt-staff/config", "sys/auth/jwt-staff", "sys/policies/acl/test"):
            with self.assertRaises(ValueError):
                self.client.write(path, {})
            with self.assertRaises(ValueError):
                self.client.read(path)
        with self.assertRaises(ValueError):
            self.client.delete(w.pilot.ENABLE)
        self.order["action"] = "withdraw"
        with self.assertRaises(ValueError):
            self.client.write(w.CONFIG, {})
        transport.assert_not_called()

    @patch("workspace_owner.HTTPSConnection")
    def test_refuse_redirect_and_expiry(self, transport):
        response = transport.return_value.getresponse.return_value
        response.status = 307
        response.read.return_value = b""
        with self.assertRaises(ValueError):
            self.client.healthy()
        self.assertNotIn("X-Vault-Token", transport.return_value.request.call_args.args[3])
        self.order["end"] = 0
        with self.assertRaises(ValueError):
            self.client.read("sys/auth")
        transport.assert_called_once()

    @patch("workspace_owner.HTTPSConnection")
    def test_wrong_cluster(self, transport):
        response = transport.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"initialized":true,"sealed":false,"standby":false,"version":"2.7.4","cluster_id":"other"}'
        with self.assertRaises(ValueError):
            self.client.write(w.CONFIG, {})
        transport.assert_called_once()
