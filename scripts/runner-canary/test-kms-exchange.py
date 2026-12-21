"""Offline protocol checks with ephemeral keys, no network requests."""
from base64 import b64encode, urlsafe_b64decode
from json import loads, dumps
from unittest.mock import patch
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import rsa, padding, utils
import kms_exchange as kms


def check():
    first = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    public = first.public_key().public_bytes(serialization.Encoding.PEM,
                                             serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    other = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    for scenario in ("expected", "foreign", "wrong-version", "wrong-protection"):
        class Fake:
            status = 200

            def __init__(self, host, timeout):
                assert host == "cloudkms.googleapis.com" and timeout == 4

            def request(self, method, path, body, headers):
                assert method == "POST" and headers["Authorization"] == "Bearer fake"
                version = kms.RING + "/cryptoKeys/cleanup/cryptoKeyVersions/1"
                assert path == "/v1/" + version + ":asymmetricSign"
                key = other if scenario == "foreign" else first
                from base64 import b64decode
                sig = key.sign(b64decode(loads(body)["digest"]["sha256"]), padding.PKCS1v15(),
                               utils.Prehashed(hashes.SHA256()))
                self.data = dumps(dict(signature=b64encode(sig).decode(),
                                       name=version + ("2" if scenario == "wrong-version" else ""),
                                       protectionLevel="HSM" if scenario == "wrong-protection" else "SOFTWARE")).encode()

            def getresponse(self):
                return self

            def read(self, count):
                return self.data[:count]

            def close(self):
                pass

        with patch.object(kms, "HTTPSConnection", Fake):
            try:
                token = kms.assertion("cleanup", {"job":"example"}, public, "fake")
            except (InvalidSignature, RuntimeError):
                assert scenario != "expected"
            else:
                assert scenario == "expected"
                assert loads(urlsafe_b64decode(token.split(".")[1] + "==")) == {"job":"example"}
    print("Fixed version and public key verified. Foreign signer, changed version and protection refused.")


def exchange_checks():
    from types import SimpleNamespace
    import time

    now = int(time.time())
    window = dict(start=now, end=now + 300, cluster="example")
    installed = dict(store="store", proof="proof", keys={"publisher":"example"})
    dispatch = SimpleNamespace(source="1" * 40)
    proposal = dict(run="123", operation="verify", source=dispatch.source)
    receipt = dict(run="123", source=dispatch.source, operation="verify", window=window,
                   store="store", proof="proof", approval=kms.digest([proposal, window, installed]), **window)
    for mode in ("ok", "reused", "revoked", "bad-header", "private-error"):
        consumed = []
        logged_in = []

        def login(*args):
            logged_in.append(True)
            return 200, {}

        def authorize(lane, value):
            return value == kms.digest(receipt) and (mode != "revoked" or not logged_in)

        def access(email):
            assert email == f"writer-publisher@{kms.PROJECT}.iam.gserviceaccount.com"
            if mode == "private-error":
                raise ValueError("private-example")
            return "fake"

        if mode == "bad-header":
            with patch.object(kms, "HTTPSConnection") as connection:
                try:
                    kms.assertion("publisher", {}, "", "private-example\r\n")
                except RuntimeError as failure:
                    assert "private-example" not in str(failure)
                else:
                    raise AssertionError("Control characters accepted")
                connection.assert_not_called()
            continue

        with patch.object(kms.jobs, "proposal_for", return_value=proposal), \
                patch.object(kms.jobs, "verify_window"), patch.object(kms, "active"), \
                patch.object(kms, "assertion", return_value="signed") as sign, \
                patch.object(kms, "api", login), patch.object(kms.jobs, "session", return_value="temporary"):
            try:
                result = kms.exchange("publisher", 1, installed, dispatch, None, receipt, authorize,
                                      lambda *args: mode != "reused", access,
                                      lambda token, row: consumed.append(token) or kms.digest(row))
            except RuntimeError as error:
                assert mode != "ok" and not consumed and "private-example" not in str(error)
                assert error.__context__ is None
                if mode == "revoked":
                    assert logged_in == [True]
                else:
                    sign.assert_not_called()
            else:
                assert mode == "ok" and result == kms.digest(receipt) and consumed == ["temporary"]
    print("Exchange and refusal checks passed.")


def private_route_checks():
    health = (1, "GET", "sys/health", None)
    with patch.object(kms, "HTTPSConnection") as connect:
        conn = connect.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = b"{}"
        assert kms.api(*health) == (200, {})
        connect.assert_called_once_with("127.0.0.1", 1055, timeout=4)
        conn.set_tunnel.assert_called_once_with(kms.NODES[1], 8200)
        conn.close.assert_called_once()
        for lane in kms.jobs.SERVICES:
            path = kms.jobs.mount(lane) + "/login"
            assert kms.api(1, "POST", path, None, {"role": "job", "jwt": "example"}) == (200, {})
            assert conn.request.call_args.args[:2] == ("POST", "/v1/" + path)
            assert conn.request.call_args.args[3]["Host"] == kms.NODES[1] + ":8200"
        for args in ((True, *health[1:]), (0, *health[1:]), (1, "GET", "sys/health", "private"),
                     (1, "GET", "sys/auth", None), (1, "POST", kms.jobs.mount("github") + "/login",
                                                    None, {"role": "job", "jwt": "example"})):
            connect.reset_mock()
            try:
                kms.api(*args)
            except RuntimeError:
                connect.assert_not_called()
            else:
                raise AssertionError("Unapproved request")
        for status, payload in ((307, b"{}"), (200, b" " * 65537)):
            connect.reset_mock()
            response.status = status
            response.read.return_value = payload
            try:
                kms.api(*health)
            except RuntimeError:
                connect.assert_called_once()
                conn.close.assert_called_once()
            else:
                raise AssertionError("Invalid response")


if __name__ == "__main__":
    check()
    exchange_checks()
    private_route_checks()
