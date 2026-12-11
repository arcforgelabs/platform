import fcntl
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


launcher_path = Path(sys.argv.pop(1)).resolve()
launcher = runpy.run_path(launcher_path)
main = launcher["main"]
gateway = "wss://remote.example.test"


class WslLauncherTest(unittest.TestCase):
    def test_plain_websocket_is_only_allowed_for_a_saved_loopback(self):
        endpoint = launcher["gateway_endpoint"]
        with tempfile.TemporaryDirectory() as home:
            state = Path(home, "openclaw.json")
            for url, expected in (
                ("ws://127.0.0.1:18789/", "ws://127.0.0.1:18789"),
                ("ws://[::1]:18789", "ws://[::1]:18789"),
                ("ws://192.168.1.10:18789", None),
                ("ws://127.0.0.1.example.test:18789", None),
                ("ws://127.0.0.1:18789/?token=secret", None),
            ):
                with self.subTest(url=url):
                    state.write_text(json.dumps({"gateway": {"mode": "remote", "remote": {"url": url}}}))
                    if expected is None:
                        with self.assertRaises(RuntimeError):
                            launcher["saved_gateway"](state)
                    else:
                        self.assertEqual(launcher["saved_gateway"](state), expected)
                    with self.assertRaises(launcher["argparse"].ArgumentTypeError):
                        endpoint(url)

    def test_open_uses_normal_app_without_a_saved_wsl_profile(self):
        with (tempfile.TemporaryDirectory() as home,
              patch.dict(os.environ, {"HOME": home, "WSL_DISTRO_NAME": "Ubuntu"}),
              patch.object(sys, "argv", [str(launcher_path), "--open"]),
              patch.object(os, "execv", side_effect=SystemExit) as launch):
            with self.assertRaises(SystemExit):
                main()
            launch.assert_called_once_with(launcher["APP"], [launcher["APP"]])

    def test_open_resumes_or_restores_the_existing_remote_profile(self):
        run = Mock(return_value=0)
        restore = Mock(return_value=True)
        with (tempfile.TemporaryDirectory() as home,
              patch.dict(os.environ, {"HOME": home, "WSL_DISTRO_NAME": "Ubuntu"}),
              patch.dict(main.__globals__, {"isolated_run": run, "restore_window": restore}),
              patch.object(sys, "argv", [str(launcher_path), "--open"])):
            root = Path(home, ".openclaw-wsl-desktop")
            state = root / "state" / "openclaw.json"
            root.mkdir(mode=0o700)
            state.parent.mkdir(mode=0o700)
            data = json.dumps({"gateway": {"mode": "remote", "remote": {"url": gateway}}})
            state.write_text(data)
            self.assertEqual(main(), 0)
            run.assert_called_once_with(root, "app")
            with (root / "launch.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertEqual(main(), 0)
            restore.assert_called_once_with(state.parent)
            run.assert_called_once()
            self.assertEqual(state.read_text(), data)


if __name__ == "__main__":
    unittest.main()
