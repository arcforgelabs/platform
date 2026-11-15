#!/usr/bin/python3 -I
"""Offline tests for platform-go-claim (#1306 step 1). No sudo, window or provider.

Gate: one go hash, root only. Exit 0 only when the window answers that this
hash had its turn now (or, with --check, that it lists it); every other answer,
no window or an unsafe window folder is exit 5. A fake window stands in for
mint-token --job-approval window on a real unix socket.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("go_claim", str(FILES / "platform-go-claim"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
NAME = "e" * 64


class GoClaim(unittest.TestCase):
    def window(self, answer):
        directory = tempfile.mkdtemp()
        os.chmod(directory, 0o700)
        self.addCleanup(shutil.rmtree, directory, True)
        path = os.path.join(directory, "socket")
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(path)
        server.listen(1)
        self.addCleanup(server.close)
        asked = []
        def serve():
            conn, _ = server.accept()
            with conn:
                asked.append(json.loads(conn.makefile("rb").readline()))
                conn.sendall(json.dumps(answer).encode() + b"\n")
        threading.Thread(target=serve, daemon=True).start()
        return path, asked

    def run_main(self, argv, path, euid=0):
        """As root: the window folder reads as root-owned (the real one is, under /run)."""
        real = os.lstat
        def lstat(target, *a, **k):
            info = list(real(target, *a, **k))
            info[4] = 0
            return os.stat_result(info)
        err = io.StringIO()
        with patch.object(m.os, "geteuid", return_value=euid), patch.object(m.os, "lstat", side_effect=lstat), \
                contextlib.redirect_stderr(err):
            return m.main(argv, path), err.getvalue()

    def test_only_this_turn_runs_the_job(self):
        path, asked = self.window({"go_granted": NAME})
        code, err = self.run_main([NAME], path)
        self.assertEqual((code, asked), (0, [{"go": NAME}]))
        self.assertIn("covers this named-go job", err)

    def test_any_other_answer_runs_nothing(self):
        for answer in ({"refused": "x"}, {"go_granted": "0" * 64}, {}, {"listed": True}):
            path, asked = self.window(answer)
            with self.subTest(answer=answer):
                code, err = self.run_main([NAME], path)
                self.assertEqual(code, m.REFUSED)
                self.assertIn("nothing ran", err)
        self.assertEqual(self.run_main([NAME], "/nonexistent/socket")[0], m.REFUSED)

    def test_check_asks_without_a_turn(self):
        for answer, code in (({"listed": True}, 0), ({"listed": False}, m.REFUSED), ({"go_granted": NAME}, m.REFUSED)):
            path, asked = self.window(answer)
            with self.subTest(answer=answer):
                self.assertEqual(self.run_main(["--check", NAME], path)[0], code)
                self.assertEqual(asked, [{"go_check": NAME}])

    def test_bad_input_non_root_and_an_open_folder_refuse(self):
        for argv in ([], ["E" * 64], [NAME, NAME], ["--check"], ["--check", NAME, "x"], [NAME + "\n"], ["--go", NAME]):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_main(argv, "/unused")[0], 2)
        self.assertEqual(self.run_main([NAME], "/unused", euid=1000)[0], 2)
        path, asked = self.window({"go_granted": NAME})
        os.chmod(os.path.dirname(path), 0o755)
        self.assertEqual(self.run_main([NAME], path)[0], m.REFUSED)
        self.assertEqual(asked, [])

if __name__ == "__main__":
    unittest.main()
