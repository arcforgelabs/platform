"""Inventory and rejection checks only. Never prompts or signs."""
import base64
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

import stage_purchase_key as key


class TestKey(TestCase):
    def test_inventory(self):
        source = Path(__file__).resolve().parents[2]/"scripts/gateway/replacement-build-owner.py"
        with patch.object(key, "HELPER", source):
            existing = key._verifier()
            self.assertNotEqual(existing.NAMESPACE, key.NAMESPACE)
            self.assertNotEqual(existing.PRINCIPAL, key.PRINCIPAL)
            registered = [key.sha256(base64.b64decode(k, validate=True)).digest() for k in existing.KEYS]
            self.assertEqual(registered.count(key.KEY), 1)
            with self.assertRaises(ValueError):
                key.verify(key.KEY, b"message", bytes(64))
            for other in set(registered)-{key.KEY}:
                with self.assertRaises(RuntimeError):
                    key.verify(other, b"message", b"proof")

    def test_no_changed_verifier(self):
        with patch.object(key, "HELPER", Path(__file__)):
            with self.assertRaises(RuntimeError):
                key.verify(key.KEY, b"message", b"proof")


if __name__ == "__main__":
    main()
