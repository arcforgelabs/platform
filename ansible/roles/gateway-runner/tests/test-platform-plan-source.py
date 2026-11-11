#!/usr/bin/env python3
"""platform-plan-source.tarball(): follow only GitHub's redirect for this repo and commit.

A loopback server stands in for the API and codeload. No real token is used.
"""
import http.server
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import threading
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
loader_class = importlib.machinery.SourceFileLoader


def source_loader(name, path):
    if path == "/usr/local/libexec/platform-runner/platform-github-token":
        path = str(FILES / "platform-github-token")
    return loader_class(name, path)


loader = loader_class("plan_source", str(FILES / "platform-plan-source"))
source = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
with mock.patch.object(importlib.machinery, "SourceFileLoader", side_effect=source_loader):
    loader.exec_module(source)

REPO = "arcforgelabs/platform"
SHA = "a" * 40
TOKEN = "app-token-for-the-test"


class Fake(http.server.BaseHTTPRequestHandler):
    location = ""
    seen = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        Fake.seen.append((self.path, self.headers.get("Authorization")))
        if self.path.startswith("/repos/"):
            if Fake.location is None:
                self.send_response(200)
                self.end_headers()
                return
            self.send_response(302)
            self.send_header("Location", Fake.location)
            self.end_headers()
            return
        body = b"tarball-bytes"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Tarball(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        Fake.seen = []
        patches = [mock.patch.object(source.token_tool, "API", self.base),
                   mock.patch.object(source, "CODELOAD", self.base + "/codeload/"),
                   mock.patch.dict(os.environ, {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"})]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_follows_the_redirect_without_the_token(self):
        Fake.location = f"{self.base}/codeload/{REPO}/legacy.tar.gz/{SHA}?token=short"
        with source.tarball(REPO, TOKEN, SHA) as stream:
            self.assertEqual(stream.read(), b"tarball-bytes")
        self.assertEqual(Fake.seen[0], (f"/repos/{REPO}/tarball/{SHA}", f"Bearer {TOKEN}"))
        self.assertEqual(Fake.seen[1][1], None, "the App token went to codeload")

    def test_refuses_a_bad_redirect(self):
        cases = {
            "https://evil.example/" + f"{REPO}/legacy.tar.gz/{SHA}": "redirects to",
            f"{self.base}/codeload/other/repo/legacy.tar.gz/{SHA}": "redirect is for",
            f"{self.base}/codeload/{REPO}/legacy.tar.gz/{'b' * 40}": "redirect is for",
            None: "did not redirect",
        }
        for location, reason in cases.items():
            with self.subTest(location=location):
                Fake.seen = []
                Fake.location = location
                with self.assertRaises(source.Refused) as caught:
                    source.tarball(REPO, TOKEN, SHA)
                self.assertIn(reason, str(caught.exception))
                self.assertEqual(len(Fake.seen), 1, "followed a refused redirect")


if __name__ == "__main__":
    unittest.main()
