"""Synthetic protocol tests. All HTTPS connections are mocked."""
from email.message import Message
import signal
import ssl
import unittest
from unittest.mock import patch

import github_evidence as evidence


class Reader(unittest.TestCase):
    def setUp(self):
        self.connect = self.enterContext(patch.object(evidence, "HTTPSConnection", autospec=True))
        self.connection = self.connect.return_value
        self.response = self.connection.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.response.headers = Message()
        self.response.headers["Content-Type"] = "application/json; charset=utf-8"
        self.response.getheader.side_effect = self.response.headers.get
        self.response.read.return_value = b'{"sha":"example"}'
        self.token = "synthetic.job-only"
        self.get = evidence.reader(self.token)

    def test_exact_paths(self):
        for path in (
            "branches/main", "commits/main", "pulls/1", "pulls/1/files", "actions/runs/420",
            "actions/workflows/runner-canary-write.yml", "environments/runner-canary-writer-production",
            "environments/runner-canary-writer-production/deployment-branch-policies?per_page=100",
            "contents/scripts/runner-canary/pilot-release.json?ref=" + "b" * 40,
        ):
            with self.subTest(path=path):
                files = path.endswith("/files")
                self.response.read.return_value = b"[]" if files else b'{"sha":"example"}'
                self.assertEqual(self.get(path), [] if files else {"sha": "example"})
                self.assertEqual(self.connect.call_args.args, ("api.github.com",))
                opts = self.connect.call_args.kwargs
                self.assertEqual(opts["port"], 443)
                self.assertEqual(opts["timeout"], 10)
                ctx = opts["context"]
                self.assertTrue(ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED)
                self.assertGreaterEqual(ctx.minimum_version, ssl.TLSVersion.TLSv1_2)
                self.assertIsNone(ctx.keylog_filename)
                args, kwargs = self.connection.request.call_args
                self.assertEqual(args, ("GET", "/repos/arcforgelabs/platform/" + path))
                self.assertEqual(kwargs["headers"]["Authorization"], "Bearer " + self.token)
                self.response.read.assert_called_with(evidence._LIMIT + 1)
        self.assertEqual(self.connection.close.call_count, 9)

    def test_denied_before_connection(self):
        for path in (
            "", "../commits/main", "/commits/main", "//other.example", "https://api.github.com/",
            "pulls/1/files?page=2", "actions/runs/1/logs", "actions/runs/1/pending_deployments",
            "actions/runs/0", "actions/runs/09", "pulls/١", "branches/main\n", "commits/main%00",
            "contents/scripts/runner-canary/pilot-release.json?ref=main",
            "environments/runner-canary-writer-production/deployment-branch-policies?per_page=1",
        ):
            with self.subTest(path=path), self.assertRaises(evidence.Refused):
                self.get(path)
        for token in (None, "", "x\r\nBad: value", "not valid", b"token"):
            with self.assertRaises(evidence.Refused):
                evidence.reader(token)
        self.connect.assert_not_called()

    def test_no_redirect_or_retry(self):
        self.response.headers["Location"] = "https://other.example"
        self.response.status = 307
        with self.assertRaises(evidence.Refused):
            self.get("branches/main")
        self.connect.assert_called_once()
        self.connection.request.assert_called_once()
        self.response.read.assert_not_called()
        self.connection.close.assert_called_once()

    def test_body_limits(self):
        for payload in (b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e999}', b'[]', b'\xff',
                        b"{}" + b" " * evidence._LIMIT):
            self.response.read.return_value = payload
            with self.assertRaises(evidence.Refused):
                self.get("branches/main")
        self.response.read.return_value = b"{}"
        for name, value in (("Content-Length", "3"), ("Content-Length", "2097153"),
                            ("Content-Encoding", "gzip"), ("Content-Type", "text/html")):
            with patch.object(self.response, "headers", Message()):
                self.response.headers[name] = value
                if name != "Content-Type":
                    self.response.headers["Content-Type"] = "application/json"
                self.response.getheader.side_effect = self.response.headers.get
                with self.assertRaises(evidence.Refused):
                    self.get("branches/main")

    def test_sanitized_failure_and_timeout(self):
        previous = signal.getsignal(signal.SIGALRM)
        for failure in (OSError(self.token), lambda: signal.raise_signal(signal.SIGALRM)):
            self.connection.getresponse.side_effect = failure
            with self.assertRaises(evidence.Refused) as error:
                self.get("branches/main")
            self.assertIsNone(error.exception.__context__)
            self.assertNotIn(self.token, str(error.exception))
            self.assertNotIn(self.token, repr(self.get))
            self.assertEqual(signal.getsignal(signal.SIGALRM), previous)
            self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0.0, 0.0))
        self.assertEqual(self.connection.close.call_count, 2)


if __name__ == "__main__":
    unittest.main()
