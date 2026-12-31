#!/usr/bin/env python3
"""Real throwaway loopback OpenBao issuer + SSH policy/forced-command negatives. No production access."""
import importlib.machinery
import importlib.util
import json
import os
import runpy
import shutil
import ssl
import types
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from jinja2 import Template

ROOT = Path(__file__).resolve().parents[2]
ROLE = ROOT / "ansible/roles/gateway-runner"
operator_host = runpy.run_path(str(ROLE / "tests/fixtures/operator-host.py"))
ROBOFORGE_HOST = operator_host["roboforge_host"]()
ROBOFORGE_BOX = operator_host["roboforge_box"]()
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
        cls.url = "https://127.0.0.1:" + str(port)
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith(("BAO_", "VAULT_")) and "proxy" not in k.lower()}
        cls.env.update(HOME=str(cls.dir), BAO_ADDR=cls.url, BAO_TOKEN="synthetic-operator-root", BAO_CACERT=str(cls.dir / "vault-ca.pem"))
        cls.server = subprocess.Popen(["bao", "server", "-dev", "-dev-root-token-id=synthetic-operator-root", "-dev-no-store-token",
                                       "-dev-tls", "-dev-tls-cert-dir=" + str(cls.dir),
                                       "-dev-listen-address=127.0.0.1:" + str(port)], env=cls.env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(cls.work.cleanup)
        cls.addClassCleanup(cls.stop)
        for _ in range(100):
            if (cls.dir / "vault-ca.pem").exists():
                break
            time.sleep(.05)
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=cls.env["BAO_CACERT"])))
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
        cls.api("sys/policies/acl/aegis-machine", {"policy": (ROOT / "scripts/openbao/policies/aegis-machine.hcl").read_text()})
        cls.aegis_token = cls.api("auth/token/create", {"policies": ["aegis-machine"], "no_default_policy": True})["auth"]["client_token"]
        cls.api("sys/policies/acl/roboforge-machine", {"policy": (ROOT / "scripts/openbao/policies/roboforge-machine.hcl").read_text()})
        cls.roboforge_token = cls.api("auth/token/create", {"policies": ["roboforge-machine"], "no_default_policy": True})["auth"]["client_token"]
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
        cls.bootstrap = cls.dir / "source"
        shutil.copytree(ROOT / "scripts/openbao", cls.bootstrap / "scripts/openbao", dirs_exist_ok=True)
        enrollment = cls.bootstrap / "hosts" / "roboforge"
        enrollment.mkdir(parents=True, exist_ok=True)
        (enrollment / "operator-enrollment.json").write_text(json.dumps({
            "server_id": "12345678-1234-1234-1234-123456789abc",
            "gateway_host_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKmpqampqampqampqampqampqampqampqampqampqamp",
        }))
        subprocess.run(["bash", str(cls.bootstrap / "scripts/openbao/configure-operator-ssh.sh")], env=cls.env,
                       check=True, capture_output=True, timeout=10)

    def test_withdrawal_cuts_only_roboforge_tokens_leaves_and_signer(self):
        # Separate source checkout fixture; never add the withdrawal marker to
        # the real checkout. Run the same staff owner twice to prove reconciliation.
        with tempfile.TemporaryDirectory() as source:
            scripts = Path(source) / "scripts/openbao"
            shutil.copytree(self.bootstrap, source, dirs_exist_ok=True)
            subprocess.run(["bao", "auth", "enable", "cert"], check=True,
                           capture_output=True, env=self.env)
            staff = ["bash", str(scripts / "configure-staff.sh")]
            subprocess.run(staff, check=True, capture_output=True, env=self.env)
            identity = ROBOFORGE_HOST
            leaf = self.api(f"pki-machines/issue/{identity}", {"common_name": identity})["data"]
            haven = self.api("pki-machines/issue/prod-arc-haven", {"common_name": "prod-arc-haven"})["data"]
            pem = self.dir / "withdrawal-fixture.pem"
            pem.write_text(leaf["certificate"] + "\n" + leaf["private_key"])
            context = ssl.create_default_context(cafile=self.env["BAO_CACERT"])
            context.load_cert_chain(pem)
            url = self.url + "/v1/auth/cert/login"
            def login():
                request = urllib.request.Request(url, data=json.dumps({"name": identity}).encode())
                with urllib.request.urlopen(request, context=context, timeout=5) as response:
                    return json.load(response)["auth"]["client_token"]
            token = login()
            key = subprocess.check_output(["bao", "read", "-field=public_key", "ssh-operators/config/ca"], env=self.env)
            (scripts / "roboforge-withdrawn").write_text(identity + "\n")
            try:
                for pins_broken in (True, False):
                    env = dict(self.env)
                    if pins_broken:
                        bad_pins = Path(source) / "broken-staff-pins.json"
                        bad_pins.write_text("{}")
                        env["OPENBAO_STAFF_JWT_FILE"] = str(bad_pins)
                    completed = subprocess.run(staff, capture_output=True, text=True, env=env)
                    if pins_broken:
                        self.assertNotEqual(completed.returncode, 0)
                        self.assertIn("RoboForge cert auth, issuer, signer and policy cut off", completed.stdout)
                        self.assertIn("needs bound_issuer", completed.stderr)
                    else:
                        self.assertEqual(completed.returncode, 0, completed.stderr)
                    with self.assertRaises(urllib.error.HTTPError):
                        login()
                    with self.assertRaises(urllib.error.HTTPError):
                        self.api("auth/token/lookup-self", token=token)
                    with self.assertRaises(urllib.error.HTTPError):
                        self.api(f"pki-machines/issue/{identity}", {"common_name": identity})
                    with self.assertRaises(urllib.error.HTTPError):
                        self.api("ssh-operators/roles/roboforge")
                    self.assertGreater(self.api("pki-machines/cert/" + leaf["serial_number"])["data"]["revocation_time"], 0)
                    self.assertEqual(self.api("pki-machines/cert/" + haven["serial_number"])["data"]["revocation_time"], 0)
                    self.assertEqual(subprocess.check_output(["bao", "read", "-field=public_key", "ssh-operators/config/ca"], env=self.env), key)
                    self.api("ssh-operators/sign/openclaw", {"public_key": self.public}, self.token)
            finally:
                subprocess.run(["bash", str(self.bootstrap / "scripts/openbao/configure-staff.sh")],
                               check=True, capture_output=True, env=self.env)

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

    def test_each_client_uses_only_its_role_principal_and_account(self):
        loader = importlib.machinery.SourceFileLoader("operator_client", str(ROOT / "scripts/gateway/operator-client.py"))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        token_file, known = self.dir / "token", self.dir / "known_hosts"
        known.write_text("fixture-host-pin")
        known.chmod(0o644)
        for identity, token, principal, account, sibling in [
                ("prod-arc-haven", self.token, "arc-platform-operator", "arc-operator", "prod-arc-maint-01"),
                ("prod-arc-maint-01", self.aegis_token, "aegis-platform-operator", "aegis-operator", "prod-arc-haven"),
                (ROBOFORGE_HOST, self.roboforge_token, "roboforge-platform-operator", "roboforge-operator", "prod-arc-haven")]:
            request_wire = ("customer-health c0test " if identity == ROBOFORGE_HOST else "846 team-check ") + "a" * 40
            owner = "platform-customer-gateway" if identity == ROBOFORGE_HOST else "platform-team-gateway"
            owner_args = ["health", "c0test"] if identity == ROBOFORGE_HOST else ["check"]
            token_file.write_text(token)
            token_file.chmod(0o600)
            config = dict(machine_identity=identity, machine_token_file=str(token_file),
                          known_hosts=str(known), gateway_host="gateway.example", openbao_addr=self.url,
                          openbao_ca=self.env["BAO_CACERT"])
            real_capture = module.capture
            def transport(argv, env):
                if argv[0] != "/usr/bin/ssh":
                    return real_capture(argv, env)
                self.assertEqual(argv[-2], account + "@gateway.example")
                key = argv[argv.index("-i") + 1]
                decoded = subprocess.run(["ssh-keygen", "-L", "-f", key + "-cert.pub"],
                                         capture_output=True, text=True, check=True).stdout
                principals = decoded.split("Principals:", 1)[1].split("Critical Options:", 1)[0].split()
                self.assertEqual(principals, [principal])
                wire = argv[-1]
                self.assertEqual(wire, request_wire)
                def sudo(args, **kwargs):
                    self.assertEqual(args, ["/usr/bin/sudo", "-n", "/usr/local/sbin/" + owner, *owner_args, "a" * 40])
                    self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
                    return subprocess.CompletedProcess(args, 0)
                with patch.object(command.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": wire}), patch.object(command.sys, "argv", ["selector"]), patch.object(command.subprocess, "run", side_effect=sudo):
                    self.assertEqual(command.main(), 0)
                return b"synthetic-account-boundary"
            with self.subTest(identity=identity), patch.object(module, "capture", side_effect=transport):
                self.assertEqual(module.request(request_wire, config), b"synthetic-account-boundary")
                # Selecting the sibling tuple cannot make this machine token sign its role.
                with self.assertRaises(urllib.error.HTTPError) as error:
                    module.request(request_wire, dict(config, machine_identity=sibling))
                self.assertEqual(error.exception.code, 403)
                with self.assertRaises(module.Refused):
                    module.request("role-run " + "a" * 40, dict(config, machine_identity="other"))
        for token, role, principal in [(self.aegis_token, "openclaw", "arc-platform-operator"),
                                       (self.token, "aegis", "aegis-platform-operator")]:
            with self.subTest(role=role), self.assertRaises(urllib.error.HTTPError) as error:
                self.api("ssh-operators/sign/" + role, {"public_key": self.public,
                         "valid_principals": principal}, token)
            self.assertEqual(error.exception.code, 403)
        for body in [{"valid_principals": "arc-platform-operator"},
                     {"valid_principals": "aegis-platform-operator,arc-platform-operator"},
                     {"valid_principals": "aegis-platform-operator", "ttl": "6m"},
                     {"cert_type": "host", "valid_principals": "aegis-platform-operator"},
                     {"extensions": {"permit-pty": ""}, "valid_principals": "aegis-platform-operator"}]:
            with self.subTest(body=body), self.assertRaises(urllib.error.HTTPError) as error:
                self.api("ssh-operators/sign/aegis", {"public_key": self.public, **body}, self.aegis_token)
            self.assertEqual(error.exception.code, 400)
        for path, body in [("ssh-operators/config/ca", {"generate_signing_key": True}),
                           ("ssh-operators/roles/aegis", {"allowed_users": "*"}),
                           ("secret/data/arc/keys", None), ("kv-admin/data/cloudflare/master", None)]:
            with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as error:
                self.api(path, body, self.aegis_token)
            self.assertEqual(error.exception.code, 403)

    def test_roboforge_signer_isolated_and_role_limits_unchanged(self):
        for path, body in [
                ("ssh-operators/sign/openclaw", {"public_key": self.public}),
                ("ssh-operators/sign/aegis", {"public_key": self.public}),
                ("secret/data/arc/keys", None),
                ("pki-machines/issue/prod-arc-haven", {"common_name": "prod-arc-haven"}),
                ("ssh-operators/roles/roboforge", {"allowed_users": "*"})]:
            with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as error:
                self.api(path, body, self.roboforge_token)
            self.assertEqual(error.exception.code, 403)
        for body in [{"valid_principals": "arc-platform-operator"},
                     {"valid_principals": "roboforge-platform-operator", "ttl": "6m"},
                     {"valid_principals": "roboforge-platform-operator", "extensions": {"permit-pty": ""}},
                     {"valid_principals": "roboforge-platform-operator", "cert_type": "host"}]:
            with self.subTest(body=body), self.assertRaises(urllib.error.HTTPError) as error:
                self.api("ssh-operators/sign/roboforge", {"public_key": self.public, **body}, self.roboforge_token)
            self.assertEqual(error.exception.code, 400)
        for sibling in (self.token, self.aegis_token):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.api("ssh-operators/sign/roboforge", {"public_key": self.public}, sibling)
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
    def setUp(self):
        identity = patch.object(command.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name="arc-operator"))
        identity.start()
        self.addCleanup(identity.stop)

    def test_account_attribution_comes_from_os_not_environment(self):
        for account, expected in [("arc-operator", 0), ("aegis-operator", 0), ("samuel", 2)]:
            with self.subTest(account=account), patch.object(command.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)), patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "role-run " + "a" * 40, "USER": "arc-operator"}), patch.object(command.sys, "argv", ["selector"]), patch.object(command.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
                self.assertEqual(command.main(), expected)
                self.assertEqual(run.call_count, int(expected == 0))

    def test_invalid_commands_never_reach_sudo(self):
        for value in ["", "id", "role-run main", "role-run " + "a" * 39,
                      "role-run " + "A" * 40, "role-run " + "a" * 40 + ";id",
                      "role-run " + "a" * 40 + "\n", "775 role-run " + "a" * 40,
                      "wazuh-agent-other " + "a" * 40, "781 device-pickup 0",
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
            self.assertEqual([list(row) for row in command.commands(job + " " + "a" * 40)], rows)
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "wazuh-manager " + "a" * 40, "BAO_TOKEN": "do-not-forward"}),                 patch.object(command.sys, "argv", ["platform-operator-command"]),                 patch.object(command.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as run:
            self.assertEqual(command.main(), 7)
            self.assertEqual(run.call_count, 1)
            self.assertNotIn("BAO_TOKEN", run.call_args.kwargs["env"])
            self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
            self.assertNotIn("timeout", run.call_args.kwargs)  # unprivileged selector cannot kill root sudo

    def test_account_installation_defaults_off_and_bad_aegis_trust_fails_before_effects(self):
        # Execute only the existing account owner, never the rest of the host role.
        with tempfile.TemporaryDirectory() as work:
            play = Path(work) / "play.json"
            for variables, allowed in [({}, True),
                    ({"platform_aegis_operator_enabled": True, "platform_aegis_operator_ca": "invalid"}, False),
                    ({"platform_aegis_operator_enabled": True, "platform_aegis_operator_revoke": True}, False),
                    ({"platform_roboforge_operator_enabled": True, "platform_roboforge_operator_ca": "invalid"}, False),
                    ({"platform_roboforge_operator_enabled": True, "platform_roboforge_operator_revoke": True}, False)]:
                play.write_text(json.dumps([dict(hosts="all", gather_facts=False,
                    vars_files=[str(ROLE / "defaults/main.yml")],
                    tasks=[{"ansible.builtin.include_tasks": str(ROLE / "tasks/operator-cert.yml")}])]))
                result = subprocess.run([os.environ.get("ANSIBLE_PLAYBOOK", "ansible-playbook"),
                    "-i", "localhost,", "-c", "local", str(play), "--check", "-e", json.dumps(variables)],
                    env=dict(os.environ, HOME=work), capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, allowed, result.stdout + result.stderr)
                self.assertIn("changed=0", result.stdout)

    def test_real_sshd_and_sudoers_accept_restrictions(self):
        with tempfile.TemporaryDirectory() as work:
            hostkey = str(Path(work) / "host")
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", hostkey], check=True)
            identities = [dict(account="arc-operator", file="openclaw-operator"),
                          dict(account="aegis-operator", file="aegis-operator"),
                          dict(account="roboforge-operator", file="roboforge-operator")]
            def render(name, identity):
                return Template((ROLE / ("templates/openclaw-operator-" + name + ".j2")).read_text()).render(
                    ansible_managed="synthetic", platform_cert_operator=identity)
            config = Path(work) / "sshd"
            config.write_text("\n".join(render("sshd", row) for row in identities))
            def effective(account):
                result = subprocess.run(["/usr/sbin/sshd", "-T", "-h", hostkey, "-f", str(config),
                    "-C", "user=" + account + ",host=check,addr=127.0.0.1"], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout.splitlines()
            for row in identities:
                with self.subTest(account=row["account"]):
                    lines = effective(row["account"])
                    for line in ["disableforwarding yes", "permittty no", "passwordauthentication no",
                                 "authorizedkeyscommand none", "trustedusercakeys none",
                                 "authorizedprincipalsfile none", "permituserrc no",
                                 "pubkeyacceptedalgorithms ssh-ed25519-cert-v01@openssh.com",
                                 "authorizedkeysfile /etc/arcforge/platform/" + row["file"] + ".authorized_keys",
                                 "forcecommand /usr/local/libexec/platform-runner/platform-operator-command"]:
                        self.assertIn(line, lines)
                    sudoers = Path(work) / "sudoers"
                    sudoers.write_text(render("sudoers", row))
                    checked = subprocess.run(["/usr/sbin/visudo", "-cf", str(sudoers)], capture_output=True, text=True)
                    self.assertEqual(checked.returncode, 0, "Rendered operator policy failed validation")
                    import re
                    grants = []
                    for line in sudoers.read_text().splitlines():
                        if "NOPASSWD:" not in line:
                            continue
                        for rule in line.split("NOPASSWD:", 1)[1].split(", "):
                            path, _, args = rule.strip().partition(" ")
                            grants.append((path, args))
                    if row["account"] == "roboforge-operator":
                        # Dec 2 supersedes the blanket ban (docs/roboforge-machine-identity.md).
                        # Check the exact own-host menu; never echo the rendered policy.
                        reviewed = "/usr/local/sbin/platform-reviewed-apply"
                        customer = "/usr/local/sbin/platform-customer-gateway"
                        sha = "[0-9a-f]{40}"
                        box = ROBOFORGE_BOX
                        own = {(path, args) for path, args in grants if not path.startswith("!")
                               and (box in args or "roboforge-" in args)}
                        expected = {
                            (reviewed, f"^roboforge-repair-output {sha}$"),
                            (reviewed, f"^support-plan tofu/customers@box-{box} {sha}$"),
                            (reviewed, f"^tofu/customers@box-{box} {sha} 0 1$"),
                            (customer, f"^git-check {box} {sha}$"),
                            (customer, f"^git-repair {box} {sha} [0-9a-f]{{64}}$"),
                            (customer, "^roboforge-(binding|provider-compare|install|withdraw|"
                                       f"groups-inspect|groups-recover-drained) {box} {sha}$"),
                            (customer, f"^bubblewrap-only {box} {sha}$"),
                            (customer, f"^bubblewrap-audit {box} {sha}$"),
                        }
                        self.assertTrue(own == expected, "Unexpected own-host command menu")
                        denied = f"roboforge-operator ALL=(root) !/usr/local/sbin/platform-order-setup ^backup-key {box}( .*)?$"
                        self.assertTrue(denied in sudoers.read_text().splitlines(), "Missing backup-key denial")
                        gateway = [args for path, args in grants if path == "/usr/local/sbin/platform-customer-gateway"]
                        for mode in ("health", "check", "apply", "model-login"):
                            self.assertEqual(any(re.fullmatch(args, mode + " c0test " + "a" * 40) for args in gateway),
                                             mode != "model-login")
                        self.assertTrue(any(path == "/usr/local/sbin/platform-role-self" for path, args in grants))
                    for mode in ("check", "layout", "apply", "sandbox-test", "restore-test", "keys", "model-login", "destroy", "provider-plan", "provider-list-outputs"):
                        for ref in ("a" * 40, "A" * 40, "a" * 39, "main", "a" * 40 + " --tags=all"):
                            allowed = any(path == "/usr/local/sbin/platform-team-gateway" and re.fullmatch(args, mode + " " + ref)
                                          for path, args in grants)
                            self.assertEqual(bool(allowed), row["account"] != "roboforge-operator" and mode in ("check", "layout", "apply", "sandbox-test", "restore-test") and ref == "a" * 40)

            self.assertIn("forcecommand none", effective("samuel"))
            self.assertIn("forcecommand none", effective("root"))
            # Revoking either identity cannot remove the sibling's enabled match.
            for revoked, retained in ((a, b) for a in identities for b in identities if a != b):
                config.write_text(render("revoked-sshd", revoked) + "\n" + render("sshd", retained))
                self.assertIn("denyusers " + revoked["account"], effective(revoked["account"]))
                retained_lines = effective(retained["account"])
                self.assertNotIn(retained["account"], " ".join(line for line in retained_lines if line.startswith("denyusers ")))
                self.assertIn("forcecommand /usr/local/libexec/platform-runner/platform-operator-command", retained_lines)



if __name__ == "__main__":
    unittest.main()
