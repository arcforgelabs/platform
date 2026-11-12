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

PATH = Path(__file__).resolve().parents[1] / "files/platform-console"
loader = importlib.machinery.SourceFileLoader("console_job", str(PATH))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)


class Job(unittest.TestCase):
    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["migrate", "dev"], ["migrate", "main", "--sql"], ["apply", "main"], ["state-key", "main"], ["configure", "main"], ["migrate", "a" * 40 + ";id"]):
                with self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["migrate", "main"])
            load.assert_not_called()

    def test_main_ancestry_and_orphan_apply_gate_precede_fixed_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen = []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            rs.load = lambda name, path: tt if name == "platform_github_token" else ps
            rs.resolve = lambda *args: "b" * 40
            rs.unpack = lambda stream, dest, tops: Path(dest, "SOURCE").write_text(tops[0])
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory
            def run(cmd, **kwargs):
                if cmd[0] == "/usr/bin/systemctl":
                    return types.SimpleNamespace(stdout="", returncode=0)
                self.assertEqual(cmd, ["/usr/bin/python3", "-I", "scripts/console/migrate.py"])
                self.assertIn("arcforgelabs-platform-" + "b" * 40, Path(kwargs["cwd"], "SOURCE").read_text())
                self.assertNotIn("private-token", str(kwargs))
                self.assertEqual(kwargs["pass_fds"], [9, 9])
                return types.SimpleNamespace(returncode=0)
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(m.main(["migrate", "main"]), 0)
                self.assertIn(("console", False), seen)
                self.assertIn(("gateway-role", True), seen)
                with patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(stdout="platform-apply-console-1700000000-42.service loaded active running x")), self.assertRaises(ValueError):
                    m.main(["migrate", "main"])
                rs.resolve = lambda *args: (_ for _ in ()).throw(ValueError("off-main"))
                with self.assertRaisesRegex(ValueError, "off-main"):
                    m.main(["migrate", "c" * 40])


if __name__ == "__main__":
    unittest.main()
