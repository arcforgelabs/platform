"""Run with python3 -IB scripts/secrets/expiry-shadow/test_shadow.py on Linux."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BUILD = runpy.run_path(str(HERE / "build.py"))
REPORT = runpy.run_path(str(HERE / "report.py"))
NOW = 1797811200


class Shadow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        repo = Path(tmp.name) / "repo"
        repo.mkdir()

        def git(*args):
            return subprocess.check_output(
                ["git", *args], cwd=repo, text=True,
                env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
                     "HOME": tmp.name, "GIT_AUTHOR_NAME": "Fixture", "GIT_COMMITTER_NAME": "Fixture",
                     "GIT_AUTHOR_EMAIL": "fixture@example.invalid", "GIT_COMMITTER_EMAIL": "fixture@example.invalid"}
            ).strip()

        git("init", "-q")
        for path in (*BUILD["FILES"].values(), BUILD["BASE"] + "build.py"):
            (repo / path).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / path, repo / path)
        git("add", ".")
        cls.commit = git("commit-tree", git("write-tree"), "-m", "Local fixture only")
        cls.release = Path(tmp.name) / "release"
        builder = repo / BUILD["BASE"] / "build.py"
        subprocess.run([sys.executable, "-IB", str(builder), cls.commit, str(cls.release)],
                       check=True, cwd=repo, env={"PATH": "/usr/bin:/bin", "HOME": tmp.name})

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = shutil.copytree(self.release, Path(temp.name) / "release")
        self.output = Path(temp.name) / "test.prom"
        self.output.write_bytes(b"last good")
        self.manifest = self.root / "inputs.json"

    def render(self):
        with patch("time.time", return_value=NOW), patch("subprocess.run", side_effect=AssertionError), \
                contextlib.redirect_stdout(io.StringIO()) as log:
            REPORT["render"](self.root, self.output)
        return json.loads(log.getvalue())

    def rejected(self):
        with self.assertRaises((KeyError, ValueError, TypeError, OSError)):
            self.render()
        self.assertEqual(self.output.read_bytes(), b"last good")

    def test_parity_and_receipt(self):
        record = self.render()
        baseline = runpy.run_path(str(ROOT / "scripts/secrets/expiry-watch"))
        import tomllib
        rows = tomllib.loads((ROOT / "docs/secrets/register.toml").read_text())
        expected = baseline["textfile"](rows, NOW)
        text = self.output.read_text()
        actual = text.splitlines(keepends=True)[:-2]
        self.assertEqual("".join(actual), re.sub(r"(?m)^(# (?:HELP|TYPE) )?arcforge_secret_",
                                                r"\1arcforge_expiry_shadow_", expected))
        self.assertEqual(record["source"], self.commit)
        self.assertEqual(record["deadlines"], text.count("next_date_timestamp_seconds{"))
        self.assertEqual(record["rows"], len(rows["secret"]))
        self.assertEqual(record["completed"], NOW)
        self.assertIn(record["register_sha256"], text)
        self.assertNotIn("arcforge_secret_", text)
        self.render()
        self.assertEqual(text, self.output.read_text())

    def test_manifest_failure_keeps_freshness(self):
        original = json.loads(self.manifest.read_bytes())
        for source in (None, "x"*40, "abc", "f"*40+"\n"):
            with self.subTest(source=source):
                self.manifest.write_text(json.dumps({**original, "source": source}))
                self.rejected()
        del original["source"]
        self.manifest.write_text(json.dumps(original))
        self.rejected()

    def test_drift(self):
        for name in ("expiry-watch", "register.toml", "report.py"):
            p = self.root / name
            raw = p.read_bytes()
            p.write_bytes(raw + b"\n")
            self.rejected()
            p.write_bytes(raw)

    def test_invalid_register_with_matching_digest(self):
        reg = b'[[secret]]\nid="fixture"\n'
        (self.root / "register.toml").write_bytes(reg)
        manifest = json.loads(self.manifest.read_bytes())
        manifest["register.toml"] = hashlib.sha256(reg).hexdigest()
        self.manifest.write_text(json.dumps(manifest))
        self.rejected()

    def test_failure_during_rename(self):
        with patch("os.replace", side_effect=OSError):
            self.rejected()
        self.assertFalse(list(self.output.parent.glob(".*.tmp")))

    def test_output_isolation(self):
        self.assertEqual(REPORT["OUTPUT"], Path("/var/lib/arcforge-expiry-shadow/register.prom"))
        cfg = (self.root / "collector.alloy.example").read_text()
        pattern = re.search('regex + = "([^"]+)"', cfg)[1]
        self.render()
        for line in self.output.read_text().splitlines():
            if not line.startswith("#"):
                self.assertRegex(line.split("{")[0].split()[0], "^" + pattern + "$")
        self.assertIsNone(re.fullmatch(pattern, "arcforge_secret_register_rows"))
        self.assertIn(str(REPORT["OUTPUT"].parent), cfg)

    def test_service_contract(self):
        service = (self.root / "arcforge-expiry-shadow.service").read_text()
        for item in ("PrivateNetwork=yes", "ProtectSystem=strict", "User=arcforge-expiry",
                     "StateDirectoryMode=0750", "NoNewPrivileges=yes", "CapabilityBoundingSet="):
            self.assertIn(item, service.splitlines())
        self.assertNotIn("/var/lib/arcforge/metrics", service)

    @unittest.skipUnless(shutil.which("systemd-analyze") and shutil.which("bwrap"),
                         "requires systemd-analyze and Bubblewrap on Linux")
    def test_isolated_entry_point(self):
        units = sorted(self.root.glob("arcforge-expiry-shadow.*"))
        self.assertEqual(len(units), 2)
        subprocess.run(["systemd-analyze", "verify", *units], check=True)
        dest = self.output.parent / "state"
        dest.mkdir()
        cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--cap-drop", "ALL",
               "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
               "--symlink", "usr/lib64", "/lib64", "--dev", "/dev", "--proc", "/proc",
               "--ro-bind", str(self.root), "/opt/arcforge-expiry/current",
               "--bind", str(dest), "/var/lib/arcforge-expiry-shadow", "--chdir", "/",
               "/usr/bin/python3", "-IB", "/opt/arcforge-expiry/current/report.py"]
        ok = subprocess.run(cmd, capture_output=True, check=True, env={})
        result = json.loads(ok.stdout)
        self.assertEqual(result["source"], self.commit)
        data = (dest / "register.prom").read_bytes()
        self.assertEqual(data.count(b"next_date_timestamp_seconds{"), result["deadlines"])
        for field in ("source", "register.toml"):
            manifest = json.loads((self.release / "inputs.json").read_bytes())
            manifest[field] = "invalid"
            self.manifest.write_text(json.dumps(manifest))
            failure = subprocess.run(cmd, capture_output=True, env={})
            self.assertEqual(failure.returncode, 1)
            self.assertFalse(failure.stdout)
            self.assertNotIn(b"invalid", failure.stderr)
            self.assertEqual((dest / "register.prom").read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
