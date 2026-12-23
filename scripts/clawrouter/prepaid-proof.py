"""Synthetic fixture for prepaid-proof.test.mjs. No provider or private gateway material."""
import json
from pathlib import Path
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "billing"))
from prepaid_ticket import Held, Tickets, operation_digest
from test_key_day import Daily


def fixture():
    case = Daily("test_two_holds_one_actual_one_delivery")
    try:
        case.setUp()
        a = case.a
        text = 'Offline test 🌏\n"quoted"'
        quote = a.quote(maximum=37050)
        key = Ed25519PrivateKey.generate()
        signed = []

        class Authority:
            def operation_verified(self, job, revision, q, digest):
                return (job == a.job and revision == 1 and q == quote
                        and digest == operation_digest("model.1", text, 32))

            def sign_ed25519_once(self, message):
                signed.append(True)
                return key.sign(message)

        service = Tickets(case.w, Authority())
        args = (a.job, 1, quote, text, 32)
        case.assertEqual(service.reserve(*args), "hold1")
        ticket = service.claim(*args)
        case.assertRaises(Held, service.claim, *args)
        case.assertEqual(len(signed), 1)
        case.assertEqual(case.w.available_e8(a.job, 1, "ai"), 62950)
        ticket["signature"] = ticket["signature"].hex()
        public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        return dict(ticket=ticket, public=public.hex(), epoch=a.f.edge.epoch)
    finally:
        case.doCleanups()


if __name__ == "__main__":
    print(json.dumps(fixture()))
