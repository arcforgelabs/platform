"""Private regional journal and installed KMS signing adapter."""
from google.cloud import firestore, kms
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from .review import require

PROJECT = "arcforge-runner-2059"
REGION = "australia-southeast1"
DATABASE = "deployment-approval"
RING = f"projects/{PROJECT}/locations/{REGION}/keyRings/deployment-approval"


class Records:
    def __init__(self, client, txn):
        self.client, self.txn = client, txn

    def doc(self, name, key):
        require("/" not in key and key not in ("", ".", ".."))
        return self.client.collection(name).document(key)

    def get(self, name, key):
        snap = self.doc(name, key).get(transaction=self.txn, timeout=4, retry=None)
        return snap.to_dict() if snap.exists else None

    def create(self, name, key, value):
        self.txn.create(self.doc(name, key), value)

    def delete(self, name, key):
        self.txn.delete(self.doc(name, key))


def transactions():
    client = firestore.Client(project=PROJECT, database=DATABASE)

    def run(operation):
        @firestore.transactional
        def commit(txn):
            return operation(Records(client, txn))
        return commit(client.transaction(max_attempts=1))
    return run


def signer(public, version):
    key = Ed25519PublicKey.from_public_bytes(public)
    require(version.isdecimal() and 1 <= int(version) <= 2147483647)
    name = f"{RING}/cryptoKeys/receipts/cryptoKeyVersions/{version}"
    client = kms.KeyManagementServiceClient()

    def sign(data):
        result = client.asymmetric_sign(request={"name": name, "data": data}, retry=None, timeout=4)
        require(result.name == name)
        key.verify(result.signature, data)
        return result.signature
    return sign
