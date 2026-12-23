"""Verify a single recovery purchase. No signing, enrollment or provider calls."""
import base64
from hashlib import sha256
import os
from pathlib import Path
import tempfile
import types

from stage_ledger import require

NAMESPACE = b"arcforge-writer-restore-2059-purchase-v1"
PRINCIPAL = "samuel-writer-restore-2059"
KEY = bytes.fromhex("838953e00a2093dfaed42d1e7d520c8013767bb781f908dcb1b0193f732dfa81")
HELPER = Path("/usr/libexec/arcforge-writer-review/replacement-build-owner.py")
DIGEST = "7687788baa60ea5172f500a386e38e058ba44d670173a5e71babc503dd590042"


def _verifier():
    # Only the pinned repository verifier. Execute exactly the checked bytes.
    source = HELPER.read_bytes()
    require(sha256(source).hexdigest() == DIGEST)
    module = types.ModuleType("pinned_inventory")
    module.__file__ = str(HELPER)
    exec(compile(source, str(HELPER), "exec"), module.__dict__)
    return module


def verify(key, message, signature):
    require(key == KEY and type(message) is bytes and 0 < len(message) <= 16384
            and type(signature) is bytes and 0 < len(signature) <= 16384)
    helper = _verifier()
    # The existing parser requires a registered security key and signed UP + UV.
    public = helper.signature_structure(signature, namespace=NAMESPACE)
    require(sha256(public).digest() == KEY)
    allowed = PRINCIPAL.encode() + b' namespaces="' + NAMESPACE + b'" ' + helper.SK + b" " + base64.b64encode(public) + b"\n"
    with tempfile.TemporaryDirectory(dir="/run") as name:
        path = Path(name)
        require(path.stat().st_uid == os.geteuid() == 0)
        for filename, data in (("signature", signature), ("allowed", allowed)):
            with (path / filename).open("xb") as output:
                require(output.write(data) == len(data))
        helper.cryptographic_verify(message, path/"signature", path/"allowed",
                                    namespace=NAMESPACE, principal=PRINCIPAL)
    return True
