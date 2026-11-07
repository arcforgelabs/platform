#!/usr/bin/env python3
"""Real artifact and delivery filesystem regression; only root path/UID simulated."""
import contextlib
import hashlib
import io
import importlib.util
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("adopt", HERE / "adopt-profile-schema.py")
adopt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adopt)
RAW = (HERE.parents[1] / "tofu/keycloak/tests/fixtures/keycloak-26.8.1-user-profile.json").read_bytes()


class AdoptionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.captures = self.root / "captures"
        self.captures.mkdir(mode=0o700)
        self.deliveries = self.root / "deliveries"
        self.deliveries.mkdir(mode=0o700)
        for mode in ("plan", "apply"):
            folder = self.deliveries / mode
            folder.mkdir(mode=0o700)
            path = folder / "keycloak.env"
            path.write_text("AWS_ACCESS_KEY_ID=synthetic-" + mode + "\nTF_VAR_other=preserve=literal\n")
            path.chmod(0o600)
        original_open, original_fstat = os.open, os.fstat
        def opened(path, flags, *args, **kwargs):
            if path == "/":
                return original_open(self.root, flags, *args, **kwargs)
            return original_open(path, flags, *args, **kwargs)
        def inspected(fd):
            values = list(original_fstat(fd))
            values[4] = 0
            return os.stat_result(values)
        self.enterContext(mock.patch.object(adopt.os, "open", side_effect=opened))
        self.enterContext(mock.patch.object(adopt.os, "fstat", side_effect=inspected))
        self.enterContext(mock.patch.object(adopt, "CAPTURES", "/captures"))
        self.enterContext(mock.patch.object(adopt, "DELIVERIES", "/deliveries"))

    def test_complete_extensions_preserved_in_both_literal_deliveries(self):
        profile = json.loads(RAW)
        profile["privateExtension"] = {"keep": [1, {"nested": True}]}
        raw = json.dumps(profile, indent=2).encode()
        digest = hashlib.sha256(raw).hexdigest()
        artifact = self.captures / (digest + ".json")
        artifact.write_bytes(raw)
        artifact.chmod(0o600)
        saved = adopt.baseline(digest)
        self.assertEqual(saved, profile)
        adopt.deliver(saved)
        adopt.deliver(saved)
        for mode in ("plan", "apply"):
            path = self.deliveries / mode / "keycloak.env"
            lines = path.read_text().splitlines()
            self.assertEqual(lines[:2], ["AWS_ACCESS_KEY_ID=synthetic-" + mode, "TF_VAR_other=preserve=literal"])
            self.assertEqual(len(lines), 3)
            self.assertEqual(json.loads(lines[2].split("=", 1)[1]), profile)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(list(path.parent.iterdir()), [path])
        self.assertEqual(artifact.read_bytes(), raw)

    def test_review_receipt_never_prints_private_schema(self):
        profile = json.loads(RAW)
        profile["attributes"][0]["annotations"] = {"sensitive-extension-name": "private-value-must-not-print"}
        raw = json.dumps(profile).encode()
        digest = hashlib.sha256(raw).hexdigest()
        artifact = self.captures / (digest + ".json")
        artifact.write_bytes(raw)
        artifact.chmod(0o600)
        output = io.StringIO()
        with mock.patch.object(adopt.os, "geteuid", return_value=0), mock.patch.object(adopt.sys, "argv", ["owner", "review"]), mock.patch.object(adopt.sys, "stdin", io.StringIO(digest + "\n")), contextlib.redirect_stdout(output):
            adopt.main()
        self.assertIn(digest, output.getvalue())
        self.assertIn("stock_difference_count=1", output.getvalue())
        self.assertNotIn("sensitive-extension-name", output.getvalue())
        self.assertNotIn("private-value-must-not-print", output.getvalue())
        report = json.loads(output.getvalue().split("profile compatibility: ")[1].splitlines()[0])
        self.assertEqual(report["compatibility"], "supported-subset")
        self.assertEqual(report["classes"], {"stock_attribute_annotations": 1})
        self.assertEqual(report["validator_scalar_normalizations"], 5)

    def test_unsupported_private_shapes_refuse_review_and_adoption_before_placement(self):
        mutations = [
            (lambda p: p["attributes"].append(dict(p["attributes"][0], name="synthetic-extension", permissions={"view": [], "edit": []})), "unsupported-empty-permissions"),
            (lambda p: p["attributes"].append(dict(p["attributes"][0], name="cafe\u0301")), "unsupported-non-nfc-string"),
            (lambda p: p["attributes"][0].update(annotations={"cafe\u0301": "private-value"}), "unsupported-non-nfc-string"),
            (lambda p: p["attributes"][0].update(validations={"synthetic": {"key": ["cafe\u0301"]}}), "unsupported-non-nfc-string"),
            (lambda p: p.update({"sensitive-name": "private-value"}), "unsupported-profile-field"),
            (lambda p: p["attributes"][0].update({"sensitive-name": "private-value"}), "unsupported-attribute-field"),
            (lambda p: p["attributes"][0].update(annotations={"sensitive-name": ["private-value"]}), "unsupported-annotation-value"),
            (lambda p: p["attributes"][0].update(annotations={"sensitive-name": "{private-value"}), "unsupported-annotation-value"),
            (lambda p: p["attributes"][0].update(validations={"sensitive-name": {"key": {"private-value": 1}}}), "unsupported-validator-value"),
            (lambda p: p["attributes"][0].update(validations={"sensitive-name": {"key": "[private-value"}}), "ambiguous-validator-string"),
            (lambda p: p["attributes"][0].update(annotations={"sensitive-name": {"number": 2**53+1}}), "unsupported-json-number"),
        ]
        before = [(self.deliveries / mode / "keycloak.env").read_bytes() for mode in ("plan", "apply")]
        for mutate, code in mutations:
            profile = json.loads(RAW)
            mutate(profile)
            raw = json.dumps(profile).encode()
            digest = hashlib.sha256(raw).hexdigest()
            artifact = self.captures / (digest + ".json")
            artifact.write_bytes(raw)
            artifact.chmod(0o600)
            for operation in ("review", "adopt"):
                with self.subTest(operation=operation, code=code), mock.patch.object(adopt.os, "geteuid", return_value=0), mock.patch.object(adopt.sys, "argv", ["owner", operation]), mock.patch.object(adopt.sys, "stdin", io.StringIO(digest + "\n")):
                    with self.assertRaisesRegex(adopt.compatibility.Unsupported, "^" + code + "$"):
                        adopt.main()
            self.assertEqual([(self.deliveries / mode / "keycloak.env").read_bytes() for mode in ("plan", "apply")], before)

    def test_missing_or_symlink_second_file_leaves_first_unchanged(self):
        first = self.deliveries / "plan/keycloak.env"
        second = self.deliveries / "apply/keycloak.env"
        before = first.read_bytes()
        second.unlink()
        with self.assertRaises(FileNotFoundError):
            adopt.deliver(json.loads(RAW))
        self.assertEqual(first.read_bytes(), before)
        second.symlink_to(first)
        with self.assertRaises(OSError):
            adopt.deliver(json.loads(RAW))
        self.assertEqual(first.read_bytes(), before)

    def test_hash_mismatch_and_untrusted_directory_refused(self):
        digest = "a" * 64
        artifact = self.captures / (digest + ".json")
        artifact.write_bytes(RAW)
        artifact.chmod(0o600)
        with self.assertRaises(ValueError):
            adopt.baseline(digest)
        self.captures.chmod(0o755)
        with self.assertRaises(ValueError):
            adopt.baseline(digest)
        for digest in ("../file", "a" * 63, "A" * 64):
            with self.assertRaises(ValueError):
                adopt.baseline(digest)


if __name__ == "__main__":
    unittest.main()
