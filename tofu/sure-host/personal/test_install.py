"""Exercise the personal activation payload without SSH or Docker."""
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).parent
bundle = runpy.run_path(str(ROOT / "activate.py"))["bundle"]


def sample(secret):
    return {"value": dict(owner_email="owner" + chr(64) + "example.invalid",
                          owner_subject="12345678-1234-1234-1234-123456789012",
                          client_secret=secret)}


class TestInstall(unittest.TestCase):
    def setUp(self):
        self.state = dict(sure_personal_activation=sample("p" * 32),
                          sure_finance_activation=sample("b" * 32))

    def test_refuse_owner_or_credential_mismatch(self):
        for field, bad in (("owner_email", "invalid"), ("owner_subject", "abcd1234-1234-1234-1234-123456789012"),
                           ("client_secret", "b" * 32), ("client_secret", "bad\ninput")):
            with self.subTest(field=field), patch.dict(self.state["sure_personal_activation"]["value"], {field: bad}):
                with self.assertRaises(ValueError):
                    bundle(self.state)

    def test_fresh_install_and_retry(self):
        import types
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "etc/sure").mkdir(parents=True)
            (root / "etc/systemd/system").mkdir(parents=True)
            (root / "proc").mkdir()
            (root / "proc/meminfo").write_text("MemAvailable: 1660000 kB")
            auth = self.state["sure_personal_activation"]["value"]
            (root / "etc/sure/sure.env").write_text("SURE_OWNER_EMAIL=" + auth["owner_email"] + "\nOIDC_CLIENT_ID=sure-finance")
            (root / "etc/sure/oidc.env").write_text("SURE_OWNER_SUBJECT=" + auth["owner_subject"])
            source, call = bundle(self.state).rsplit("\ninstall(", 1)
            context = {}
            exec(source, context)
            context.update(Path=lambda path: Path(path) if path.startswith(folder) else root / path.lstrip("/"), healthy=lambda port: True,
                           run=lambda *args: "", tempfile=types.SimpleNamespace(
                               NamedTemporaryFile=tempfile.NamedTemporaryFile,
                               TemporaryDirectory=lambda dir: tempfile.TemporaryDirectory(dir=root / "etc")))
            def invoke():
                exec("install(" + call, context)
            with patch("os.geteuid", return_value=0), patch("socket.gethostname", return_value="sure-1"), \
                    patch("socket.socket"), patch("os.umask"), patch("os.statvfs", return_value=types.SimpleNamespace(
                        f_bavail=20 * 1024**3, f_frsize=1)):
                invoke()
                env = root / "etc/sure-personal/sure.env"
                saved = env.read_text()
                invoke()
                self.assertEqual(env.read_text(), saved)
                boundary = env.parent / "redbark_boundary.rb"
                updated = boundary.read_text()
                old = updated.replace("name = row[:institutionName].to_s.strip.downcase\n"
                                      '    name == "ing bank (australia) ltd" ? "ing australia" : name',
                                      "row[:institutionName].to_s.strip.downcase")
                boundary.write_text("unrecognised")
                with self.assertRaises(RuntimeError):
                    invoke()
                boundary.write_text(old)
                (root / "proc/meminfo").write_text("MemAvailable: 800000 kB")
                calls = []

                def compose(*args):
                    calls.append(args)
                    if "--force-recreate" in args and boundary.read_text() == updated and len(calls) == 2:
                        raise RuntimeError()
                    return "web\nworker" if "ps" in args else ""

                context["run"] = compose
                with self.assertRaises(RuntimeError):
                    invoke()
                self.assertEqual(boundary.read_text(), old)
                invoke()
                self.assertEqual(boundary.read_text(), updated)
                self.assertEqual(env.read_text(), saved)
                changes = [args for args in calls if "--force-recreate" in args]
                self.assertEqual(len(changes), 3)
                pending = env.parent / ".redbark-update"
                pending.write_text(old)
                invoke()
                self.assertFalse(pending.exists())
                self.assertEqual(sum("--force-recreate" in args for args in calls), 4)
                self.assertTrue(all(args[-2:] == ("web", "worker") and "--no-deps" in args for args in changes))
                pending.write_text(old)
                calls.clear()
                with self.assertRaises(RuntimeError):
                    invoke()
                self.assertFalse(pending.exists())
                self.assertEqual(boundary.read_text(), old)
                self.assertEqual(env.read_text(), saved)
                env.write_text(saved + "DB_HOST=other\n")
                with self.assertRaises(RuntimeError):
                    invoke()

    def test_isolated_project(self):
        script = bundle(self.state)
        compile(script, "payload", "exec")
        self.assertNotIn("b" * 32, script)
        cfg = yaml.safe_load((ROOT / "compose.yaml").read_text())
        self.assertEqual(cfg["name"], "sure-personal")
        self.assertEqual(cfg["volumes"], dict(storage=None, redis=None, postgres=None))
        self.assertEqual(set(cfg["services"]), {"web", "worker", "postgres", "redis"})
        total = 0
        for name, app in cfg["services"].items():
            self.assertIn("@sha256:", app["image"])
            self.assertNotIn("/etc/sure/", str(app))
            self.assertEqual(app.get("ports", []), ["127.0.0.1:3001:3000"] if name == "web" else [])
            self.assertEqual(app["mem_limit"], app["memswap_limit"])
            total += int(app["mem_limit"].removesuffix("m"))
            if name in ("web", "worker"):
                self.assertIn("/etc/sure-personal/redbark_boundary.rb:/rails/config/initializers/redbark_boundary.rb:ro",
                              app["volumes"])
        self.assertEqual(total, 1280)


if __name__ == "__main__":
    unittest.main()
