"""Render the real template without a provider, backend, enrollment or service start."""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("installer", HERE / "install-recovery.py")
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)


def render(tmp):
    key = "tskey-auth-" + "a" * 501
    config = (HERE / "bundle.tf").read_text().replace("tailscale_tailnet_key.join.key", json.dumps(key))
    fixture = dict(digest="c"*64, issued="2026-01-01T00:00:00Z", key_id="a"*128, session_token="r"*2048, signature="b"*64)
    config = config.replace("var.boot_ticket", json.dumps(fixture))
    (tmp / "bundle.tf").write_text(config.replace("${path.module}", str(HERE)))
    expression, = [line.split("=", 1)[1].strip() for line in (HERE / "main.tf").read_text().splitlines()
                   if line.strip().startswith("user_data =")]
    result = subprocess.run(["tofu", "console"], cwd=tmp, input=expression.replace("${path.module}", str(HERE)) + "\n",
                            capture_output=True, text=True, check=True)
    payload = subprocess.run(["tofu", "console"], cwd=tmp, input="base64encode(local.recovery_bundle)\n",
                             capture_output=True, text=True, check=True)
    encoded = json.loads(result.stdout)
    if len(encoded) > 16000:
        raise ValueError("Boot data too large")
    return base64.b64decode(encoded), base64.b64decode(json.loads(payload.stdout))


class Boot(unittest.TestCase):
    def test_offline_install(self):
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            masks, state = tmp / "masks", tmp / "state"
            masks.mkdir()
            state.mkdir()
            cloud, body = render(tmp)
            files = yaml.safe_load(cloud)["write_files"]
            for row in files:
                (tmp / Path(row["path"]).name).write_text(row["content"])
            expected = hashlib.sha256(body).hexdigest()
            def account(name):
                uid = 30000 + boot.ROLES.index(name)
                return SimpleNamespace(pw_uid=uid, pw_gid=uid, pw_shell="/usr/sbin/nologin")
            with patch.multiple(boot, download=lambda *_: body, MASKS=masks, STATE=state, CODE=tmp / "code",
                                STAGE=tmp, UNITS=tmp / "units", RULE=tmp / "writer-jwks.conf"), patch.object(boot.os, "umask"), \
                    patch.object(boot.pwd, "getpwnam", side_effect=account), \
                    patch.object(boot.os, "chown") as chown, patch.object(boot.subprocess, "run") as run:
                boot.install(expected)
                self.assertEqual(chown.call_count, len(boot.ROLES))
                commands = [call.args[0] for call in run.call_args_list]
                self.assertIn(["passwd", "-l", "writer-jwks"], commands)
                self.assertIn(["passwd", "-l", "writer-issuer"], commands)
                self.assertIn(["systemd-tmpfiles", "--create", str(boot.RULE)], commands)
                self.assertEqual(boot.RULE.read_text(), "d /run/writer-jwks 2750 writer-jwks writer-dispatch -\nd /run/writer-issuer 0700 writer-issuer writer-issuer -\nd /run/writer-requester 2710 writer-issuer writer-dispatch -\n")
                self.assertEqual([c for c in commands if c[0] == "systemctl"], [["systemctl", "daemon-reload"]])
                self.assertEqual([c[-1] for c in commands if c[0] == "runuser"], list(boot.ROLES))
                for role in boot.ROLES:
                    unit = role + ".service"
                    self.assertEqual((masks / unit).readlink(), Path("/dev/null"))
                    self.assertEqual((state / role).stat().st_mode & 0o777, 0o700)
                    self.assertFalse(list((state / role).iterdir()))
                    self.assertTrue((boot.UNITS / unit).is_file())
                with self.assertRaises(FileExistsError):
                    boot.install(expected)

    def test_readback_and_guard(self):
        # Real OpenTofu lifecycle with a disposable, local-only built-in resource.
        # No configured providers, credentials, backend, plan dump or remote calls.
        from datetime import datetime, timezone
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            config = (HERE / "bundle.tf").read_text().replace("tailscale_tailnet_key.join.key", '"tskey-auth-a"')
            variable = (HERE / "variables.tf").read_text().split('variable "state_passphrase"')[0]
            config += variable + """
resource "terraform_data" "fixture" {
  input = "offline"
  lifecycle {
    precondition {
      condition = local.delivery_valid
      error_message = "No delivery."
    }
    precondition {
      condition = local.delivery_ready
      error_message = "No delivery."
    }
  }
}
"""
            (tmp / "main.tf").write_text(config.replace("${path.module}", str(HERE)))

            def tofu(*args, code=0):
                result = subprocess.run(["tofu", *args], cwd=tmp, capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, code, result.stderr)
                return result

            def apply(expected):
                tofu("plan", "-input=false", "-out=fixture.plan")
                result = tofu("apply", "-input=false", "-no-color", "fixture.plan", code=expected)
                if expected:
                    self.assertIn("No delivery.", result.stderr)
                    self.assertEqual(tofu("state", "list").stdout.strip(), "")

            apply(1)
            ticket = dict(issued="2026-01-01T00:00:00Z", key_id="a"*128, session_token="r"*2048, signature="b"*64, digest="c"*64)
            path = tmp / "fixture.auto.tfvars.json"
            def save():
                path.write_text(json.dumps({"boot_ticket": ticket}))
            with tempfile.TemporaryDirectory() as source:
                digest = hashlib.sha256(render(Path(source))[1]).hexdigest()
            ticket["digest"] = "invalid"
            save()
            self.assertIn("Malformed recovery delivery.", tofu("plan", "-input=false", code=1).stderr)
            ticket["digest"] = digest
            ticket["issued"] = "2001-01-01T00:00:00Z"
            save()
            apply(1)
            ticket["issued"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            ticket["digest"] = "c"*64
            save()
            self.assertIn("No delivery.", tofu("plan", "-input=false", code=1).stderr)
            ticket["digest"] = digest
            save()
            main = tmp / "main.tf"
            regular = main.read_text()
            # Force the size limit even when the bootstrap gains spare room.
            main.write_text(regular.replace('range(512) : "a"', 'range(1024) : "aaaa"'))
            self.assertIn("No delivery.", tofu("plan", "-input=false", code=1).stderr)
            main.write_text(regular)
            apply(0)
            path.unlink()
            tofu("plan", "-input=false", "-detailed-exitcode")

    def test_single_object(self):
        body = b"test"
        digest = hashlib.sha256(body).hexdigest()
        ticket = dict(issued="2026-01-01T00:00:00Z", key_id="a"*128, session_token="r"*2048, signature="b"*64)
        now = 1767225600
        with patch.object(boot.http.client, "HTTPSConnection") as connect:
            for bad in (dict(ticket, key_id="../state"), dict(ticket, url="untrusted"),
                        dict(ticket, session_token="r"*2049), dict(ticket, session_token="r"*32+"&field")):
                with self.assertRaises(ValueError):
                    boot.download(bad, digest, now)
            for when in (now - 1, now + 900):
                with self.assertRaises(ValueError):
                    boot.download(ticket, digest, when)
            connect.assert_not_called()
            client = connect.return_value
            result = client.getresponse.return_value
            result.status = 200
            result.read.return_value = body
            self.assertEqual(boot.download(ticket, digest, now), body)
            method, path = client.request.call_args.args
            self.assertEqual(method, "GET")
            self.assertEqual(path.split("?")[0], "/arcforge-platform-tfstate-writer-restore/boot/" + digest + ".json")
            self.assertIn("X-Amz-Expires=900&", path)
            client.request.assert_called_once()
            for status, value in ((302, body), (200, b"changed"), (404, b"")):
                result.status = status
                result.read.return_value = value
                with self.assertRaises(ValueError):
                    boot.download(ticket, digest, now)
            self.assertEqual(client.request.call_count, 4)
            self.assertEqual(client.close.call_count, 4)

    def test_render(self):
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            raw, data = render(tmp)
            directory = tmp / "private"
            directory.mkdir(mode=0o700)
            written = subprocess.run([sys.executable, "-I", "-B", HERE / "prepare-bundle.py", directory],
                                     capture_output=True, text=True, check=True)
            self.assertEqual(written.stdout.strip(), hashlib.sha256(data).hexdigest())
            self.assertEqual((directory / (written.stdout.strip() + ".json")).read_bytes(), data)
            print("cloud-config bytes", len(raw), "encoded bytes", len(base64.b64encode(raw)))
            config = yaml.safe_load(raw)
            files = {row["path"]: row for row in config["write_files"]}
            shell = files["/run/tailscale-firstboot.sh"]["content"]
            subprocess.run(["bash", "-n"], input=shell, text=True, check=True)
            self.assertLess(shell.index("install-recovery.py"), shell.index("tailscale up"))
            self.assertIn("--shields-up --ssh=false", shell)
            self.assertIn("python3-cryptography python3-jwt", shell)
            closure = {"cloud_assignment.py", "cloud_invoke.py", "cloud_listener.py", "cloud_proof.py",
                       "cloud_readers.py", "cloud_release.py", "cloud_responder.py",
                       "cloud_cleanup.py", "cloud_https.py", "cloud_jobs.py", "cloud_network.py", "cloud_peer.py", "cloud_relay.py",
                       "cloud_server.py", "cloud_signer.py", "cloud_transport.py", "kms_exchange.py"}
            self.assertEqual({f for f in json.loads(data) if f.startswith(("cloud_", "kms_"))}, closure)
            import gzip
            self.assertEqual(files["/run/recovery.service.in"]["content"], (HERE / "recovery.service.in").read_text())
            installer = files["/run/install-recovery.py"]
            self.assertEqual(installer["encoding"], "gz+b64")
            self.assertEqual(gzip.decompress(base64.b64decode(installer["content"])),
                             (HERE / "install-recovery.py").read_bytes())
            self.assertNotIn("/run/recovery.json", files)
            self.assertEqual(files["/run/recovery.ticket"]["permissions"], "0600")
            expected = shell.split("install-recovery.py ")[1].splitlines()[0]
            code = tmp / "code"
            with self.assertRaises(ValueError):
                boot.unpack(data + b" ", expected, code)
            self.assertFalse(code.exists())
            for name in ("cloud_listener.py", "cloud_readers.py", "cloud_assignment.py", "cloud_responder.py",
                         "dispatch_transport.py", "dispatch_windows.py", "host_registration.py", "host_registry.py", "host_registry_authority.py", "host_google.py", "cloud_https.py", "cloud_peer.py", "cloud_relay.py", "release_snapshot.py",
                         "requester_peer.py", "issuer_projection.py", "issuer_release.py", "issuer_journal.py", "issuer_service.py",
                         "check.py", "dispatch_jwks.py", "jwks_service.py"):
                incomplete = json.loads(data)
                del incomplete[name]
                missing = json.dumps(incomplete).encode()
                with self.assertRaisesRegex(ValueError, "Incomplete recovery bundle"):
                    boot.unpack(missing, hashlib.sha256(missing).hexdigest(), code)
                self.assertFalse(code.exists())
            boot.unpack(data, expected, code)
            with self.assertRaises(FileExistsError):
                boot.unpack(data, expected, code)
            subprocess.run([sys.executable, "-I", "-B", "-c", """
import sys
sys.path.insert(0, sys.argv[1])
import cloud_https, cloud_peer, cloud_server
import cloud_assignment, cloud_invoke, cloud_listener, cloud_readers, cloud_release, cloud_responder
assert cloud_listener.INSTALLATION is cloud_assignment.AUTHORITY is cloud_assignment.READER is None
assert cloud_invoke.REGISTRY is cloud_responder.REGISTRY is cloud_release.READ is cloud_release.GET is None
import check, jwks_service, issuer_service, issuer_projection
assert issuer_service.INSTALLATION is issuer_projection.PREVIEW is None
assert "writer-issuer" in check.ROLES
assert check.ROLES == tuple(sys.argv[2:]) and callable(jwks_service.factory)
from jwt.algorithms import get_default_algorithms
assert cloud_https.Stream is cloud_server.Stream
assert cloud_server.cloud_peer is cloud_peer
assert "RS256" in get_default_algorithms()
from dispatch_fence import Authority
from dispatch_transport import serve_one
from dispatch_evidence import original, owner as original_owner
from dispatch_channel import serve_one as serve_proof, INSTALLATION
from github_evidence import reader
assert INSTALLATION is None
import github_release
assert github_release.READ is github_release.GET is None
from pilot_engine import dispatch_reviewed
from release_snapshot import Review, owner
from pathlib import Path
import writer_release
assert not writer_release.RELEASES and writer_release.DELEGATION_SHA256 is None
assert not (Path(sys.argv[1]) / "pilot-release.json").exists()
from restore_collector import Collector
from restore_service import Observer, restore
from first_install import policies
policies()
from writer_control import role
role("00000000-0000-4000-8000-000000000001", "100.64.0.10", "restore")
""", str(code), *boot.ROLES], cwd=tmp, check=True)
            units = []
            for account in boot.ROLES:
                unit = tmp / (account + ".service")
                content = boot.render(files["/run/recovery.service.in"]["content"], account)
                self.assertIn("User=" + account + "\n", content)
                if account == "writer-jwks":
                    self.assertIn("ReadWritePaths=/run/writer-jwks\n", content)
                    self.assertIn("IPAddressDeny=any\n", content)
                    self.assertIn("SocketBindDeny=any\n", content)
                    self.assertNotIn("SupplementaryGroups=", content)
                else:
                    self.assertIn("ReadWritePaths=/var/lib/" + account + "\n", content)
                self.assertIn("RestrictAddressFamilies=AF_UNIX\n", content)
                self.assertIn("PrivateNetwork=yes", content)
                self.assertNotIn("[Install]", content)
                self.assertIn("ExecStart=/usr/bin/false", content)
                unit.write_text(content)
                units.append(unit)
            subprocess.run(["systemd-analyze", "verify", *units], check=True)


if __name__ == "__main__":
    unittest.main()
