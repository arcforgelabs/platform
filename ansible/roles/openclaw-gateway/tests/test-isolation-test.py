#!/usr/bin/env python3
"""Offline tests for the customer isolation gate: python3 -I ansible/roles/openclaw-gateway/tests/test-isolation-test.py

A fake opener stands in for the network. It answers each signed list or door
request from a table, and records what was asked.
"""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("isolation_test", os.path.join(HERE, "..", "files", "isolation-test.py"))
it = importlib.util.module_from_spec(importlib.util.spec_from_loader("isolation_test", loader))
loader.exec_module(it)

NOW = datetime.datetime(2026, 11, 26, 20, 0, 0, tzinfo=datetime.timezone.utc)
ACCESS = "https://arcforge.cloudflareaccess.com/cdn-cgi/access/login/c235hc.arcforge.space"


class Answer:
    def __init__(self, code, location=""):
        self.status, self.headers = code, {"Location": location}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        raise AssertionError("the gate never reads a body")


class Opener:
    def __init__(self, table):
        self.table, self.asked = table, []

    def open(self, request, timeout):
        url = urllib.parse.urlsplit(request.full_url)
        name = url.path.strip("/") if url.netloc.endswith("r2.cloudflarestorage.com") else url.netloc
        self.asked.append((name, request.get_header("Authorization") is not None))
        code, location = self.table[name] if isinstance(self.table[name], tuple) else (self.table[name], "")
        if isinstance(code, Exception):
            raise code
        if code >= 400:
            raise urllib.error.HTTPError(request.full_url, code, "x", {"Location": location}, None)
        return Answer(code, location)


class Gate(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.secrets = os.path.join(self.dir.name, "secrets.json")
        with open(self.secrets, "w") as f:
            json.dump({"storage": {"offsite": {"accessKeyId": "AKIDNOTSHOWN", "secretAccessKey": "secret-not-shown",
                                               "passphrase": "x"}}}, f)

    def tearDown(self):
        self.dir.cleanup()

    def run_gate(self, table, others=("c235hc-gw-backups", "arcforge-box-exports"), hosts=("c235hc.arcforge.space",)):
        opener = Opener(table)
        argv = ["--account-id", "acct", "--own-bucket", "c0test-gw-backups", "--secrets", self.secrets]
        for b in others:
            argv += ["--other-bucket", b]
        for h in hosts:
            argv += ["--other-host", h]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = it.main(argv, opener=opener, now=NOW)
        text = out.getvalue()
        self.assertNotIn("secret-not-shown", text)
        self.assertNotIn("AKIDNOTSHOWN", text)
        return rc, json.loads(text.strip().splitlines()[-1]), opener

    def test_own_bucket_listed_others_refused_doors_closed_passes(self):
        rc, line, opener = self.run_gate({"c0test-gw-backups": 200, "c235hc-gw-backups": 403,
                                          "arcforge-box-exports": 401, "c235hc.arcforge.space": (302, ACCESS)})
        self.assertEqual((rc, line["result"]), (0, "ok"))
        self.assertEqual(line["buckets_refused"], ["c235hc-gw-backups", "arcforge-box-exports"])
        self.assertEqual(line["doors_closed"], ["c235hc.arcforge.space"])
        # The own bucket goes first, signed; the door is asked with no sign-in.
        self.assertEqual(opener.asked[0], ("c0test-gw-backups", True))
        self.assertEqual(opener.asked[-1], ("c235hc.arcforge.space", False))

    def test_a_listed_other_bucket_fails_and_names_it(self):
        rc, line, _ = self.run_gate({"c0test-gw-backups": 200, "c235hc-gw-backups": 200, "arcforge-box-exports": 403,
                                     "c235hc.arcforge.space": (302, ACCESS)})
        self.assertEqual((rc, line["result"]), (1, "failed"))
        self.assertIn("c235hc-gw-backups", line["reason"])

    def test_own_bucket_refused_proves_nothing(self):
        rc, line, opener = self.run_gate({"c0test-gw-backups": 403, "c235hc-gw-backups": 403,
                                          "arcforge-box-exports": 403, "c235hc.arcforge.space": (302, ACCESS)})
        self.assertEqual(rc, 1)
        self.assertIn("proves nothing", line["reason"])
        self.assertEqual(len(opener.asked), 1)

    def test_an_unclear_answer_is_not_a_refusal(self):
        rc, line, _ = self.run_gate({"c0test-gw-backups": 200, "c235hc-gw-backups": 404,
                                     "arcforge-box-exports": 403, "c235hc.arcforge.space": (302, ACCESS)})
        self.assertEqual(rc, 1)
        self.assertIn("unclear", line["reason"])

    def test_an_open_door_fails(self):
        rc, line, _ = self.run_gate({"c0test-gw-backups": 200, "c235hc-gw-backups": 403,
                                     "arcforge-box-exports": 403, "c235hc.arcforge.space": 200})
        self.assertEqual(rc, 1)
        self.assertIn("c235hc.arcforge.space", line["reason"])

    def test_a_redirect_that_is_not_access_fails(self):
        rc, _, _ = self.run_gate({"c0test-gw-backups": 200, "c235hc-gw-backups": 403, "arcforge-box-exports": 403,
                                  "c235hc.arcforge.space": (302, "https://evil.example/cloudflareaccess.com")})
        self.assertEqual(rc, 1)

    def test_a_refusal_from_the_box_itself_is_not_access(self):
        # The Gateway's own 401 when no Access app is in front: forged headers could get in.
        for code in (401, 403):
            rc, _, _ = self.run_gate({"c0test-gw-backups": 200, "c235hc-gw-backups": 403,
                                      "arcforge-box-exports": 403, "c235hc.arcforge.space": code})
            self.assertEqual(rc, 1)

    def test_no_other_bucket_proves_nothing(self):
        rc, line, opener = self.run_gate({}, others=("c0test-gw-backups",), hosts=())
        self.assertEqual(rc, 1)
        self.assertEqual(opener.asked, [])

    def test_no_answer_fails_without_a_key(self):
        rc, line, _ = self.run_gate({"c0test-gw-backups": urllib.error.URLError("down")})
        self.assertEqual(rc, 1)
        self.assertIn("no answer", line["reason"])

    def test_a_box_with_no_storage_key_fails(self):
        with open(self.secrets, "w") as f:
            json.dump({"storage": {"offsite": {}}}, f)
        rc, line, _ = self.run_gate({})
        self.assertEqual(rc, 1)
        self.assertIn("no offsite storage key", line["reason"])

    def test_the_signature_matches_aws_signature_version_4(self):
        # Fixed vector, checked against botocore S3SigV4Auth (region auto) on 26 Nov 2026.
        r = it.list_request("https://acct.r2.cloudflarestorage.com", "c235hc-gw-backups", "AKID", "SECRET", NOW)
        self.assertEqual(r.full_url, "https://acct.r2.cloudflarestorage.com/c235hc-gw-backups?list-type=2&max-keys=1")
        self.assertEqual(r.get_header("Authorization"),
                         "AWS4-HMAC-SHA256 Credential=AKID/20261126/auto/s3/aws4_request, "
                         "SignedHeaders=host;x-amz-content-sha256;x-amz-date, "
                         "Signature=" + VECTOR)


VECTOR = "cb4683f385e5f58dfdb20659fe7d0ae8280ffbcda60503e1d9f4d0abeb047c7b"

if __name__ == "__main__":
    unittest.main()
