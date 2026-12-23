"""Child of the local allowance proof. Synthetic authority and no network."""
import json
from pathlib import Path
import sys
from unittest.mock import Mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "billing"))
from allowance_import import import_call
from edge_allowance import close, issue
from test_key_day import Daily
from test_router_runtime import sign


def run(d):
    d.setUp()
    w, a = d.w, d.a
    key = Ed25519PrivateKey.generate()
    auth = Mock()
    auth.allowance_verified.return_value = auth.slot_verified.return_value = auth.terminal_verified.return_value = True
    auth.sign_ed25519_once.side_effect = key.sign
    auth.authenticate_import.side_effect = auth.authenticate_close.side_effect = lambda value: value
    auth.authenticated_observation.side_effect = lambda p: sign(dict(p["event"], nonce="usage"))
    terms = dict(policy="box_b00001", resource="b00001", generation="one", credentialId="box_b00001_key",
                 model="model.1", priceId="price", expires=86400500, maxInputBytes=128,
                 maxOutputTokens=16, ceilingMicros=247, maximumE8=37050, calls=2)
    envelope = issue(w, a.job, 1, terms, auth)
    d.assertEqual(w.available_e8(a.job, 1, "ai"), 25900)
    print(json.dumps(dict(envelope=envelope, public=key.public_key().public_bytes(
        Encoding.Raw, PublicFormat.Raw).hex())), flush=True)
    reply = json.loads(input())
    d.assertTrue(import_call(w, auth, reply["slot"]))
    d.assertFalse(import_call(w, auth, reply["slot"]))
    d.assertTrue(close(w, auth, reply["end"]))
    d.assertEqual(w.available_e8(a.job, 1, "ai"), 62950)
    d.assertTrue(d.close())
    d.assertFalse(d.close())
    d.assertEqual(w.db.execute("SELECT sum(outstanding) FROM holds").fetchone()[0], 15000)
    d.assertEqual(w.db.execute("SELECT count(*) FROM prepaid_outbox").fetchone()[0], 1)
    print("matched")


if __name__ == "__main__":
    case = Daily("test_two_holds_one_actual_one_delivery")
    try:
        run(case)
    finally:
        case.doCleanups()
