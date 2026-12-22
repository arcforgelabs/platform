"""Render the real template without a provider, backend, enrollment or service start."""
import base64
import gzip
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
    config = (HERE / "bundle.tf").read_text().replace("tailscale_tailnet_key.join.key", '"offline-fixture"')
    (tmp / "bundle.tf").write_text(config.replace("${path.module}", str(HERE)))
    expression, = [line.split("=", 1)[1].strip() for line in (HERE / "main.tf").read_text().splitlines()
                   if line.strip().startswith("user_data =")]
    result = subprocess.run(["tofu", "console"], cwd=tmp, input=expression.replace("${path.module}", str(HERE)) + "\n",
                            capture_output=True, text=True, check=True)
    return base64.b64decode(json.loads(result.stdout))


class Boot(unittest.TestCase):
    def test_offline_install(self):
        import hashlib
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            masks, state = tmp / "masks", tmp / "state"
            masks.mkdir()
            state.mkdir()
            files = yaml.safe_load(gzip.decompress(render(tmp)))["write_files"]
            for row in files:
                (tmp / Path(row["path"]).name).write_text(row["content"])
            expected = hashlib.sha256((tmp / "recovery.json").read_bytes()).hexdigest()
            def account(name):
                uid = 30000 + boot.ROLES.index(name)
                return SimpleNamespace(pw_uid=uid, pw_gid=uid, pw_shell="/usr/sbin/nologin")
            with patch.multiple(boot, MASKS=masks, STATE=state, CODE=tmp / "code",
                                STAGE=tmp, UNITS=tmp / "units"), patch.object(boot.os, "umask"), \
                    patch.object(boot.pwd, "getpwnam", side_effect=account), \
                    patch.object(boot.os, "chown") as chown, patch.object(boot.subprocess, "run") as run:
                boot.install(expected)
                self.assertEqual(chown.call_count, len(boot.ROLES))
                commands = [call.args[0] for call in run.call_args_list]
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

    def test_render(self):
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            packed = render(tmp)
            raw = gzip.decompress(packed)
            print("cloud-config bytes", len(packed), "encoded bytes", len(base64.b64encode(packed)))
            config = yaml.safe_load(raw)
            files = {row["path"]: row for row in config["write_files"]}
            shell = files["/run/tailscale-firstboot.sh"]["content"]
            subprocess.run(["bash", "-n"], input=shell, text=True, check=True)
            self.assertLess(shell.index("install-recovery.py"), shell.index("tailscale up"))
            self.assertIn("--shields-up --ssh=false", shell)
            for name in ("recovery.service.in", "install-recovery.py"):
                self.assertEqual(files["/run/" + name]["content"], (HERE / name).read_text())
            bundle = files["/run/recovery.json"]
            data = bundle["content"].encode()
            expected = shell.split("install-recovery.py ")[1].splitlines()[0]
            code = tmp / "code"
            with self.assertRaises(ValueError):
                boot.unpack(data + b" ", expected, code)
            self.assertFalse(code.exists())
            import hashlib
            incomplete = json.loads(data)
            del incomplete["dispatch_transport.py"]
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
from dispatch_fence import Authority
from dispatch_transport import serve_one
from pilot_engine import dispatch
from restore_collector import Collector
from restore_service import Observer, restore
from writer_control import role
role("00000000-0000-4000-8000-000000000001", "100.64.0.10", "restore")
""", str(code)], cwd=tmp, check=True)
            units = []
            for account in boot.ROLES:
                unit = tmp / (account + ".service")
                content = boot.render(files["/run/recovery.service.in"]["content"], account)
                self.assertIn("User=" + account + "\n", content)
                self.assertIn("ReadWritePaths=/var/lib/" + account + "\n", content)
                self.assertIn("PrivateNetwork=yes", content)
                self.assertNotIn("[Install]", content)
                self.assertIn("ExecStart=/usr/bin/false", content)
                unit.write_text(content)
                units.append(unit)
            subprocess.run(["systemd-analyze", "verify", *units], check=True)


if __name__ == "__main__":
    unittest.main()
