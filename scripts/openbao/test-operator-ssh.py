#!/usr/bin/env python3
"""Real throwaway loopback OpenBao issuer + SSH policy/forced-command negatives. No production access."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
ROLE = ROOT / "ansible/roles/gateway-runner"
loader = importlib.machinery.SourceFileLoader("operator_command", str(ROLE / "files/platform-operator-command"))
spec = importlib.util.spec_from_loader(loader.name, loader)
command = importlib.util.module_from_spec(spec)
loader.exec_module(command)


class CertificateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory(prefix="operator-ssh-test-")
        cls.dir = Path(cls.work.name)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        cls.url = "http://127.0.0.1:" + str(port)
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith(("BAO_", "VAULT_")) and "proxy" not in k.lower()}
        cls.env.update(BAO_ADDR=cls.url, BAO_TOKEN="synthetic-operator-root")
        cls.server = subprocess.Popen(["bao", "server", "-dev", "-dev-root-token-id=synthetic-operator-root", "-dev-no-store-token",
                                       "-dev-listen-address=127.0.0.1:" + str(port)], env=cls.env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(cls.work.cleanup)
        cls.addClassCleanup(cls.stop)
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(100):
            try:
                cls.api("sys/health", token="synthetic-operator-root")
                break
            except OSError:
                if cls.server.poll() is not None:
                    raise RuntimeError("throwaway OpenBao exited")
                time.sleep(.05)
        else:
            raise RuntimeError("throwaway OpenBao did not start")
        cls.configure()
        cls.api("sys/policies/acl/arc-read", {"policy": (ROOT / "scripts/openbao/policies/arc-read.hcl").read_text()})
        cls.token = cls.api("auth/token/create", {"policies": ["arc-read"], "no_default_policy": True})["auth"]["client_token"]
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(cls.dir / "client")], check=True)
        cls.public = (cls.dir / "client.pub").read_text()

    @classmethod
    def stop(cls):
        cls.server.terminate()
        try:
            cls.server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.server.kill()
            cls.server.wait()

    @classmethod
    def api(cls, path, body=None, token="synthetic-operator-root"):
        req = urllib.request.Request(cls.url + "/v1/" + path,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Vault-Token": token, "Content-Type": "application/json"})
        with cls.opener.open(req, timeout=5) as r:
            content = r.read()
            return json.loads(content) if content else {}

    @classmethod
    def configure(cls):
        subprocess.run(["bash", str(ROOT / "scripts/openbao/configure-operator-ssh.sh")], env=cls.env,
                       check=True, capture_output=True, timeout=10)

    def test_signer_limits_and_private_ca_administration_denied(self):
        signed = self.api("ssh-operators/sign/openclaw", {"public_key": self.public,
                          "valid_principals": "arc-platform-operator", "ttl": "5m"}, self.token)
        cert = self.dir / "client-cert.pub"
        cert.write_text(signed["data"]["signed_key"])
        result = subprocess.run(["ssh-keygen", "-L", "-f", str(cert)], capture_output=True, text=True, check=True)
        self.assertIn("user certificate", result.stdout)
        self.assertIn("arc-platform-operator", result.stdout)
        self.assertNotIn("permit-pty", result.stdout)
        self.assertNotIn("permit-port-forwarding", result.stdout)
        for body in [
            {"valid_principals": "root"},
            {"valid_principals": "arc-platform-operator,root"},
            {"cert_type": "host", "valid_principals": "prod-forge-gateway"},
            {"valid_principals": "arc-platform-operator", "extensions": {"permit-pty": ""}},
        ]:
            with self.subTest(body=body), self.assertRaises(urllib.error.HTTPError) as error:
                self.api("ssh-operators/sign/openclaw", {"public_key": self.public, **body}, self.token)
            self.assertEqual(error.exception.code, 400)
        for path, payload in [("ssh-operators/config/ca", {"generate_signing_key": True}),
                              ("ssh-operators/roles/openclaw", {"allowed_users": "*"}),
                              ("ssh-operators/sign/other", {"public_key": self.public}),
                              ("kv-admin/data/cloudflare/master", None)]:
            with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as error:
                self.api(path, payload, self.token)
            self.assertEqual(error.exception.code, 403)

    def test_ca_is_preserved_and_long_ttl_cannot_escape_role_maximum(self):
        before = self.api("ssh-operators/config/ca")["data"]["public_key"]
        self.configure()
        self.assertEqual(before, self.api("ssh-operators/config/ca")["data"]["public_key"])
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.api("ssh-operators/sign/openclaw", {"public_key": self.public, "ttl": "1h",
                     "valid_principals": "arc-platform-operator"}, self.token)
        self.assertEqual(error.exception.code, 400)


class CommandTests(unittest.TestCase):
    def test_invalid_commands_never_reach_sudo(self):
        for value in ["", "id", "775 role-run main", "775 role-run " + "a" * 39,
                      "775 role-run " + "A" * 40, "775 role-run " + "a" * 40 + ";id",
                      "775 role-run " + "a" * 40 + "\n", "776 role-run " + "a" * 40,
                      "775 wazuh-agent-other " + "a" * 40, "781 device-pickup 0",
                      "781 device-pickup 4194305", "781 device-pickup ../1", "781 device-pickup 123;id"]:
            with self.subTest(value=value), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": value}),                     patch.object(command.sys, "argv", ["platform-operator-command"]),                     patch.object(command.subprocess, "run") as run:
                self.assertEqual(command.main(), 2)
                run.assert_not_called()

    def test_admitted_jobs_and_failure_stop_followup(self):
        self.assertEqual(command.commands("781 device-pickup 123"), [("/usr/local/sbin/platform-device-pickup", "123")])
        expected = {
            "role-run": [["/usr/local/sbin/platform-role-self", "a" * 40]],
            "wazuh-manager": [["/usr/local/sbin/platform-wazuh", "manager", "a" * 40], ["/usr/local/sbin/platform-wazuh", "status"]],
            "wazuh-agent-gateway": [["/usr/local/sbin/platform-wazuh", "agents", "prod-forge-gateway", "a" * 40]],
            "wazuh-agent-keycloak": [["/usr/local/sbin/platform-wazuh", "agents", "prod-keycloak", "a" * 40]],
        }
        for job, rows in expected.items():
            self.assertEqual([list(row) for row in command.commands("775 " + job + " " + "a" * 40)], rows)
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "775 wazuh-manager " + "a" * 40, "BAO_TOKEN": "do-not-forward"}),                 patch.object(command.sys, "argv", ["platform-operator-command"]),                 patch.object(command.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as run:
            self.assertEqual(command.main(), 7)
            self.assertEqual(run.call_count, 1)
            self.assertNotIn("BAO_TOKEN", run.call_args.kwargs["env"])
            self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
            self.assertNotIn("timeout", run.call_args.kwargs)  # unprivileged selector cannot kill root sudo

    def test_real_sshd_and_sudoers_accept_restrictions(self):
        with tempfile.TemporaryDirectory() as work:
            hostkey = str(Path(work) / "host")
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", hostkey], check=True)
            config = Path(work) / "sshd"
            config.write_text((ROLE / "templates/openclaw-operator-sshd.j2").read_text().replace("{{ ansible_managed }}", "synthetic"))
            result = subprocess.run(["/usr/sbin/sshd", "-T", "-h", hostkey, "-f", str(config), "-C", "user=arc-operator,host=check,addr=127.0.0.1"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            for line in ["disableforwarding yes", "permittty no", "passwordauthentication no", "authorizedkeyscommand none",
                         "pubkeyacceptedalgorithms ssh-ed25519-cert-v01@openssh.com",
                         "forcecommand /usr/local/libexec/platform-runner/platform-operator-command"]:
                self.assertIn(line, result.stdout.splitlines())
            sudoers = Path(work) / "sudoers"
            sudoers.write_text((ROLE / "templates/openclaw-operator-sudoers.j2").read_text().replace("{{ ansible_managed }}", "synthetic"))
            checked = subprocess.run(["/usr/sbin/visudo", "-cf", str(sudoers)], capture_output=True, text=True)
            self.assertEqual(checked.returncode, 0, checked.stderr)
            config.write_text((ROLE / "templates/openclaw-operator-revoked-sshd.j2").read_text().replace("{{ ansible_managed }}", "synthetic"))
            revoked = subprocess.run(["/usr/sbin/sshd", "-T", "-h", hostkey, "-f", str(config), "-C", "user=arc-operator,host=check,addr=127.0.0.1"], capture_output=True, text=True)
            self.assertEqual(revoked.returncode, 0, revoked.stderr)
            self.assertIn("denyusers arc-operator", revoked.stdout.splitlines())
            self.assertNotIn("denyusers samuel", revoked.stdout.splitlines())



if __name__ == "__main__":
    unittest.main()
