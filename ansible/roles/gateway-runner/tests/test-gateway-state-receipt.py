#!/usr/bin/env python3
"""Verify the receipt transaction, optionally against a disposable local R2."""

import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import uuid
from unittest.mock import patch


script = Path(__file__).resolve().parents[1] / "files/platform-gateway-state-receipt"
loader = importlib.machinery.SourceFileLoader("state_receipt", str(script))
spec = importlib.util.spec_from_loader(loader.name, loader)
receipt = importlib.util.module_from_spec(spec)
loader.exec_module(receipt)

TOFU = os.environ.get("RECEIPT_FIXTURE_TOFU")
ENDPOINT = "http://127.0.0.1:53174/cdn-cgi/local/r2/s3"
COMMIT = "a" * 40


def client(bucket):
    return receipt.R2(ENDPOINT, bucket, "1" * 32, "2" * 64)


class Source:
    bucket = "fixture-gateway-state"

    def snapshot(self):
        return '"fixture-etag"', self.state


class Archive:
    bucket = "fixture-gateway-recovery"

    def __init__(self):
        self.objects = {}
        self.fail_receipt = False

    def create_verified(self, key, body):
        if self.fail_receipt and key.startswith("receipts/"):
            raise receipt.CaptureError("fixture failure")
        if self.objects.setdefault(key, body) != body:
            raise receipt.CaptureError("fixture archive collision")


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pending = Path(folder.name) / "pending"
        self.source = Source()
        self.archive = Archive()
        self.lineage = str(uuid.uuid4())
        self.source.state = self.state(3)

    def state(self, serial, lineage=None):
        return receipt.canonical({"encryption_version": "v0", "encrypted_data": "fixture",
                                  "serial": serial, "lineage": lineage or self.lineage})

    def test_archive_failure_retries_original_bytes_without_reading_live_state(self):
        ident = receipt.prepare(self.pending, self.source, COMMIT, json.loads)
        self.source.state = self.state(4)
        self.archive.fail_receipt = True
        with self.assertRaisesRegex(receipt.CaptureError, "fixture failure"):
            receipt.finish(self.pending, self.source, self.archive, json.loads)
        self.assertTrue((self.pending / "captured").is_dir())
        self.assertEqual(len(self.archive.objects), 1)
        with self.assertRaisesRegex(receipt.CaptureError, "prior gateway state capture"):
            receipt.prepare(self.pending, self.source, COMMIT, json.loads)
        self.source.state = self.state(5)
        self.archive.fail_receipt = False
        result = receipt.publish(self.pending, self.archive)
        self.assertEqual(result["serial"], 4)
        record = json.loads(self.archive.objects[f"receipts/{ident}.json"])
        self.assertEqual(record["source"], COMMIT)
        self.assertEqual(record["prior_state"]["serial"], 3)
        self.assertEqual(record["state"]["sha256"], receipt.digest(self.state(4)))
        self.assertEqual(self.archive.objects[record["archive"]["key"]], self.state(4))
        self.assertFalse(self.pending.exists())

    def test_unchanged_state_creates_no_receipt(self):
        receipt.prepare(self.pending, self.source, COMMIT, json.loads)
        result = receipt.finish(self.pending, self.source, self.archive, json.loads)
        self.assertEqual(result["result"], "state-unchanged")
        self.assertEqual(self.archive.objects, {})
        self.assertFalse(self.pending.exists())

    def test_restored_bundle_must_match_pending_intent(self):
        receipt.prepare(self.pending, self.source, COMMIT, json.loads)
        self.source.state = self.state(4)
        self.archive.fail_receipt = True
        with self.assertRaisesRegex(receipt.CaptureError, "fixture failure"):
            receipt.finish(self.pending, self.source, self.archive, json.loads)
        intent_path = self.pending / "intent.json"
        intent = json.loads(intent_path.read_bytes())
        intent["id"] = uuid.uuid4().hex
        intent_path.write_bytes(receipt.canonical(intent))
        self.archive.objects.clear()
        with self.assertRaisesRegex(receipt.CaptureError, "pending intent"):
            receipt.publish(self.pending, self.archive)
        self.assertEqual(self.archive.objects, {})
        self.assertTrue(self.pending.exists())

    def test_wrong_generation_or_lineage_retains_intent(self):
        receipt.prepare(self.pending, self.source, COMMIT, json.loads)
        for unexpected in (self.state(2), self.state(4, str(uuid.uuid4()))):
            self.source.state = unexpected
            with self.assertRaisesRegex(receipt.CaptureError, "lineage or generation"):
                receipt.finish(self.pending, self.source, self.archive, json.loads)
            self.assertTrue((self.pending / "intent.json").exists())
            self.assertEqual(self.archive.objects, {})

    def test_conditional_read_rejects_stale_etag(self):
        source = client(self.source.bucket)
        with patch.object(source, "request", side_effect=[(200, '"old"', b""), (412, None, b"")]) as request:
            with self.assertRaisesRegex(receipt.CaptureError, "conditional readback"):
                source.snapshot()
            request.assert_called_with("GET", receipt.KEY, 'If-Match: "old"')

    def test_transport_lost_reply_requires_matching_readback(self):
        archive = client(self.archive.bucket)
        failure = receipt.CaptureError("lost response")
        with patch.object(archive, "request", side_effect=[failure, (200, '"tag"', b"expected")]):
            archive.create_verified("fixture", b"expected")
        with patch.object(archive, "request", side_effect=[failure, (200, '"tag"', b"different")]):
            with self.assertRaisesRegex(receipt.CaptureError, "readback missing or differs"):
                archive.create_verified("fixture", b"expected")

    @unittest.skipUnless(TOFU, "set RECEIPT_FIXTURE_TOFU with disposable R2 running on loopback")
    def test_disposable_r2_and_opentofu(self):
        source = client(self.source.bucket)
        archive = client(self.archive.bucket)
        passphrase = "disposable-fixture-" * 3
        passphrase_env = patch.dict(os.environ, {"TF_VAR_state_passphrase": passphrase})
        passphrase_env.start()
        self.addCleanup(passphrase_env.stop)

        def decrypt(body):
            return receipt.decrypt_local(body, TOFU)

        def encrypted_state(serial):
            with tempfile.TemporaryDirectory() as name:
                local = Path(name)
                (local / "main.tf").write_text(receipt.LOCAL_CONFIG)
                raw = local / "fixture.json"
                # The local backend increments the input serial on persist.
                raw.write_bytes(receipt.canonical({"version": 4, "terraform_version": "1.13.1",
                                                  "serial": serial - 1, "lineage": self.lineage,
                                                  "resources": [], "outputs": {}}))
                subprocess.run([TOFU, f"-chdir={local}", "state", "push", str(raw)],
                               env={**receipt.ENV, "TF_VAR_state_passphrase": passphrase},
                               check=True, capture_output=True)
                return (local / receipt.KEY).read_bytes()

        self.assertEqual(archive.request("HEAD", "")[0], 200)
        before, after = encrypted_state(3), encrypted_state(4)
        self.assertEqual(source.request("PUT", receipt.KEY, body=before)[0], 200)
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            (directory / "encryption.tf").write_text(receipt.LOCAL_CONFIG)
            (directory / "backend.tf").write_text(f'''terraform {{
  backend "s3" {{
    bucket = "{source.bucket}"
    key = "{receipt.KEY}"
    region = "auto"
    endpoints = {{ s3 = "{ENDPOINT}" }}
    use_lockfile = true
    use_path_style = true
    skip_credentials_validation = true
    skip_region_validation = true
    skip_requesting_account_id = true
    skip_metadata_api_check = true
    skip_s3_checksum = true
  }}
}}
''')
            init = subprocess.run([TOFU, f"-chdir={directory}", "init", "-input=false", "-no-color"],
                                  env={**receipt.ENV, "TF_VAR_state_passphrase": passphrase,
                                       "AWS_ACCESS_KEY_ID": "1" * 32,
                                       "AWS_SECRET_ACCESS_KEY": "2" * 64}, capture_output=True, text=True)
            self.assertEqual(init.returncode, 0, init.stderr)
            backend = directory / ".terraform/terraform.tfstate"
            with patch.object(receipt, "ENDPOINT", ENDPOINT), patch.object(receipt, "STATE_BUCKET", source.bucket):
                receipt.check_backend(backend)
            with self.assertRaisesRegex(receipt.CaptureError, "does not match"):
                receipt.check_backend(backend)
        ident = receipt.prepare(self.pending, source, COMMIT, decrypt)
        previous_etag, _ = source.snapshot()
        self.assertEqual(source.request("PUT", receipt.KEY, body=after)[0], 200)
        self.assertEqual(source.request("GET", receipt.KEY, f"If-Match: {previous_etag}")[0], 412)
        self.assertEqual(receipt.finish(self.pending, source, archive, decrypt)["serial"], 4)

        reader = client(self.archive.bucket)
        key = f"receipts/{ident}.json"
        code, _, manifest = reader.request("GET", key)
        self.assertEqual(code, 200)
        record = json.loads(manifest)
        self.assertEqual(record["prior_state"]["serial"], 3)
        state_key = record["archive"]["key"]
        code, _, body = reader.request("GET", state_key)
        self.assertEqual(code, 200)
        self.assertEqual(body, after)
        authenticated = receipt.snapshot_metadata(body, decrypt)
        for field, value in authenticated.items():
            self.assertEqual(record["state"][field], value)
        for object_key, expected in ((key, manifest), (state_key, after)):
            archive.create_verified(object_key, expected)
            with self.assertRaisesRegex(receipt.CaptureError, "readback missing or differs"):
                archive.create_verified(object_key, b"collision")
            self.assertEqual(reader.request("GET", object_key)[2], expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
