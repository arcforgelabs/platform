"""Exercise the exact adapter against an isolated OpenBao on IPv4 loopback."""
from hashlib import sha256
from http.client import HTTPConnection
from pathlib import Path
import runpy
import secrets
import sys
from tempfile import TemporaryDirectory
from time import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import install_service as service
from first_install import install, policies
from writer_release import PILOT


def test(call, root, port):
    call("POST", "sys/auth/userpass", root, {"type": "userpass"}, 204)
    credentials = {}
    now = int(time())
    plan = dict(node=5, release=service.release_digest(), cluster=call("GET", "sys/health", None)["cluster_id"], deploy=2059,
                target="prod-forge-openbao", grant=PILOT, start=now-5, end=now+240,
                digests={k: sha256(v.encode()).hexdigest() for k, v in policies().items()})
    for role, action, field in zip(service.ROLES, ("update", "read"), ("writer", "reader")):
        password = secrets.token_urlsafe(32)
        acl = "".join('path "' + path + '" { capabilities = ["' + action + '"] }\n' for path in policies())
        acl += 'path "auth/token/lookup-self" { capabilities = ["read"] }\n'
        acl += 'path "sys/capabilities-self" { capabilities = ["update"] }\n'
        call("POST", "sys/policies/acl/" + role, root, {"policy": acl}, 204)
        call("POST", "auth/userpass/users/" + role, root, dict(
            password=password, token_no_default_policy=True, token_ttl=120,
            token_explicit_max_ttl=150, token_max_ttl=150, token_policies=[role]), 204)
        auth = call("POST", "auth/userpass/login/" + role, None, {"password": password})["auth"]
        credentials[role] = auth["client_token"]
        plan[field] = auth["entity_id"]

    def loopback(host, remote_port, timeout):
        assert host == "prod-forge-openbao-5.tail652898.ts.net" and remote_port == 8200
        return HTTPConnection("127.0.0.1", port, timeout=timeout)

    def refused(candidate, sessions):
        try:
            install(service.Service(candidate, sessions))
        except RuntimeError:
            return
        raise AssertionError("unexpected acceptance")

    with TemporaryDirectory() as folder, patch.object(service, "STATE", Path(folder)), \
            patch.object(service, "HTTPSConnection", loopback):
        public = Path(folder) / "public"
        private = Path(folder) / "private"
        private.mkdir(mode=0o700)
        public.symlink_to(private)
        assert service.state_directory(public, private) == private
        try:
            service.state_directory(public, Path(folder) / "unrelated")
        except RuntimeError:
            pass
        else:
            raise AssertionError("unexpected state mapping")
        refused(dict(plan, node=6), credentials)
        refused(dict(plan, node=True), credentials)
        health = call("GET", "sys/health", None)
        for version in ("2.7.3", None):
            with patch.object(service, "api", return_value=(200, dict(health, version=version))) as old:
                refused(plan, credentials)
                old.assert_called_once_with(5, "GET", "sys/health", None)
        with patch.object(service, "api", return_value=(429, {"standby": True})) as standby:
            refused(plan, credentials)
            standby.assert_called_once_with(5, "GET", "sys/health", None)
        refused(dict(plan, unknown="invalid"), credentials)
        refused(dict(plan, release="0"*64), credentials)
        refused(dict(plan, end=now-1), credentials)
        refused(dict(plan, reader=plan["writer"]), credentials)
        refused(dict(plan, cluster=plan["reader"]), credentials)
        refused(plan, dict.fromkeys(service.ROLES, root))
        refused(plan, dict(zip(service.ROLES, reversed(list(credentials.values())))))
        assert not (Path(folder) / "reserved").exists()
        original = service.api

        def lose(node, method, path, token, body=None):
            result = original(node, method, path, token, body)
            if method == "POST" and path in policies():
                assert result == (204, None)
                raise TimeoutError
            return result

        with patch.object(service, "api", lose):
            try:
                install(service.Service(plan, credentials))
            except TimeoutError:
                pass
            else:
                raise AssertionError("lost response accepted")
        assert (Path(folder) / "reserved").exists() and not (Path(folder) / "verified").exists()
        refused(plan, credentials)
        first, second = policies()
        assert call("GET", first, root)["data"]["version"] == 1
        call("GET", second, root, None, 404)
        call("POST", first, credentials[service.ROLES[0]], {"cas": 0, "policy": policies()[first]}, 400)

        # Reset only the disposable fixture between independent cases.
        call("DELETE", first, root, None, 204)
        with TemporaryDirectory() as fresh, patch.object(service, "STATE", Path(fresh)):
            result = install(service.Service(plan, credentials))
            assert result["installed"] == list(policies())
            assert (Path(fresh) / "verified").exists()
            refused(plan, credentials)
            for path in policies():
                assert call("GET", path, root)["data"]["version"] == 1


if __name__ == "__main__":
    fixture = runpy.run_path(str(HERE.parent / "openbao/test-reef-support-approval.py"))["fixture"]
    fixture(sys.argv[1], checks=test, with_port=True)
    print("Loopback policy installation, response loss, replay and create-only checks passed.")
