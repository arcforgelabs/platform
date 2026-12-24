#!/usr/bin/python3 -I
"""Main resolver/lock/dispatch contract; no provider effects."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "files/platform-octopool"
loader = importlib.machinery.SourceFileLoader("octopool_job", str(PATH))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)


class Job(unittest.TestCase):
    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["migrate", "dev"], ["migrate", "main", "--sql"], ["apply", "main"], ["migrate", "a" * 40 + ";id"]):
                with self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["migrate", "main"])
            load.assert_not_called()

    def test_main_ancestry_and_orphan_apply_gate_precede_fixed_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen, job = [], []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            # Hardware is a separate boundary from this dispatch fixture.
            rs.require_owner_go = lambda tool, args: None
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            rs.load = lambda name, path: tt if name == "platform_github_token" else ps
            rs.resolve = lambda *args: "b" * 40
            rs.unpack = lambda stream, dest, tops: Path(dest, "SOURCE").write_text(tops[0])
            rs.installed_source = lambda: types.SimpleNamespace(checkout=lambda sha, dest: rs.unpack(None, dest, ("arcforgelabs-platform-" + sha,)))
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory
            def run(cmd, **kwargs):
                if cmd[0] == "/usr/bin/systemctl":
                    return types.SimpleNamespace(stdout="", returncode=0)
                self.assertEqual(cmd, ["/usr/bin/python3", "-I", "scripts/octopool/migrate.py", *job])
                self.assertIn("arcforgelabs-platform-" + "b" * 40, Path(kwargs["cwd"], "SOURCE").read_text())
                self.assertNotIn("private-token", str(kwargs))
                self.assertEqual(kwargs["pass_fds"], [9, 9])
                return types.SimpleNamespace(returncode=0)
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(["migrate", "main"]), 0)
                self.assertIn(("octopool", False), seen)
                job.append("dashboard-admin")
                self.assertEqual(m.main(["dashboard-admin", "main"]), 0)
                self.assertIn(("gateway-role", True), seen)
                with patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(stdout="active unit")), self.assertRaises(ValueError):
                    m.main(["migrate", "main"])
                rs.resolve = lambda *args: (_ for _ in ()).throw(ValueError("off-main"))
                with self.assertRaisesRegex(ValueError, "off-main"):
                    m.main(["migrate", "c" * 40])


class Custody(unittest.TestCase):
    def test_state_key_is_created_once_and_only_ciphertext_leaves(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work, "octopool.sops.yaml")
            output = types.SimpleNamespace(buffer=io.BytesIO())
            encrypted = b"passphrase: ENC[AES256_GCM,data:fixture]\nsops: fixture\n"
            with patch.object(m, "STATE_KEY", target), patch.object(m, "protected_file"), patch.object(m.sys, "stdout", output), patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(stdout=encrypted)) as run:
                self.assertEqual(m.state_key(work, {}), 0)
                self.assertEqual(m.state_key(work, {}), 0)
                self.assertEqual(target.read_bytes(), encrypted)
                self.assertEqual(output.buffer.getvalue(), encrypted * 2)
                run.assert_called_once()
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            target.unlink()
            with patch.object(m, "STATE_KEY", target), patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(stdout=b"plain value")), self.assertRaises(ValueError):
                m.state_key(work, {})
            self.assertFalse(target.exists())

    def test_configure_passes_values_only_on_stdin_and_keeps_ingress_closed(self):
        service = {key: "test-fixture" for key in ("OCTOPOOL_ADMIN_TOKEN", "GITHUB_OAUTH_CLIENT_SECRET", "OCTOPOOL_GITHUB_APP_ID", "OCTOPOOL_GITHUB_APP_PRIVATE_KEY")}
        verifier = {"OCTOPOOL_GITHUB_ORG_TOKEN": "test-verifier"}
        writes = []
        def run(cmd, **kw):
            if cmd[0].endswith("/sops"):
                data = service if "service.sops.json" in cmd[-1] else verifier
                return types.SimpleNamespace(stdout=json.dumps(data).encode())
            self.assertNotIn("test-fixture", str(cmd))
            self.assertNotIn("test-verifier", str(cmd))
            self.assertEqual(cmd[1], "apply/octopool.env")
            writes.append((cmd[2], kw["input"]))
            return types.SimpleNamespace(returncode=0)
        with patch.object(m, "protected_file"), patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(m.configure("/trusted", {}), 0)
            self.assertNotIn("test-fixture", out.getvalue())
            self.assertNotIn("test-verifier", out.getvalue())
        self.assertEqual([key for key, _ in writes], ["TF_VAR_worker_secrets", "TF_VAR_oauth_client_id"])
        self.assertEqual(json.loads(writes[0][1]), dict(service, **verifier))
        writes.clear()
        verifier.clear()
        with patch.object(m, "protected_file"), patch.object(m.subprocess, "run", side_effect=run), self.assertRaises(ValueError):
            m.configure("/trusted", {})
        self.assertEqual(writes, [])

    def test_custody_rejects_links_and_open_files(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work, "custody")
            target.write_text("fixture")
            target.chmod(0o644)
            with self.assertRaises(ValueError):
                m.protected_file(target)
            link = Path(work, "link")
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                m.protected_file(link)


class Registration(unittest.TestCase):
    def test_registration_reuses_custody_and_never_exports_credentials(self):
        from unittest.mock import MagicMock
        with tempfile.TemporaryDirectory() as work:
            target = Path(work, "octopool.env")
            target.write_text('TF_VAR_schema_ready=true\nTF_VAR_serve_hostname=true\nTF_VAR_worker_secrets={"OCTOPOOL_ADMIN_TOKEN":"admin-fixture"}\n')
            response = MagicMock()
            response.__enter__.return_value.status = 201
            opener = MagicMock()
            opener.open.return_value = response
            with patch.object(m, "ENV_FILE", target), patch.object(m, "protected_file"), patch.object(m.urllib.request, "build_opener", return_value=opener) as build, contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(m.register_identity(work, {}), 0)
                request = opener.open.call_args.args[0]
                self.assertEqual(request.full_url, "https://octopool.arcforge.au/v1/admin/pools/maintainers/identities")
                payload = json.loads(request.data)
                self.assertEqual(payload["installation_id"], 179823005)
                self.assertEqual(payload["scopes"], [{"owner": "arcforgelabs", "repo": "openclaw"}])
                self.assertNotIn("admin-fixture", out.getvalue())
                self.assertIsInstance(build.call_args.args[1], m.NoRedirect)
                self.assertEqual(build.call_args.args[0].proxies, {})
                target.write_text(target.read_text().replace("TF_VAR_serve_hostname=true", "TF_VAR_serve_hostname=false"))
                opener.reset_mock()
                with self.assertRaises(ValueError):
                    m.register_identity(work, {})
                opener.open.assert_not_called()

    def test_redirect_cannot_forward_the_admin_bearer(self):
        with self.assertRaises(ValueError):
            m.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://other.example/")


if __name__ == "__main__":
    unittest.main()
