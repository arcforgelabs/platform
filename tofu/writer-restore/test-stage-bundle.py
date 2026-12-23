"""No network, storage credentials or plan. Exercise the actual bundle and first-boot parser."""
import hashlib
import runpy
from datetime import datetime, timezone
from unittest import TestCase, main
from unittest.mock import Mock, patch

import stage_bundle as stage


class Delivery(TestCase):
    def setUp(self):
        self.body = runpy.run_path(str(stage.HERE / "prepare-bundle.py"))["payload"]()
        self.expected = hashlib.sha256(self.body).hexdigest()
        self.owner = Mock()
        self.owner.reserve.return_value = self.owner.current.return_value = self.owner.cleared.return_value = True
        for action in ("probe", "qualified", "deleting"):
            getattr(self.owner, action).return_value = True
        self.server = Mock()
        self.server.ticket.return_value = dict(session_token="r"*32, key_id="a"*32, signature="b"*64,
            issued=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.server.send.side_effect = self.send
        self.enterContext(patch.object(stage, "_Object", return_value=self.server))
        self.http = self.enterContext(patch("http.client.HTTPSConnection")).return_value
        self.http.getresponse.return_value.status = 200
        self.http.getresponse.return_value.read.return_value = self.body
        self.deny = self.enterContext(patch.object(stage, "_request", return_value=(404,)))
        self.consume = Mock(return_value=True)
        self.events, self.fail = [], ""
        self.etag = '"' + "c"*32 + '"'

    def send(self, method, headers=None, body=None):
        self.events.append(method)
        if method == "PUT":
            self.assertEqual(headers["If-None-Match"], "*")
            self.nonce = headers[stage.OWNER]
            self.assertEqual(body, self.body)
            if self.fail == "lost":
                raise TimeoutError("sensitive")
            return (412 if self.fail == "conflict" else 200, None, self.etag, b"")
        if method == "DELETE" and headers["If-Match"] != self.etag:
            self.events[-1] = "PROBE"
            self.assertEqual(headers["If-Match"], '"0' + self.etag[2:])
            if self.fail == "timeout":
                raise TimeoutError("private")
            return (204 if self.fail == "ignored" else 412,)
        if method == "DELETE":
            self.assertEqual(headers, {"If-Match": self.etag})
            return (204,)
        self.assertEqual(method, "GET")
        if "DELETE" in self.events:
            return (404,)
        nonce = "foreign" if self.fail == "conflict" or (
            self.fail == "replace" and self.events.count("GET") == 2) else self.nonce
        etag = self.etag
        body = self.body
        if self.events.count("GET") == 2:
            if self.fail == "changed":
                body += b"!"
            if self.fail == "etag":
                etag = '"0' + self.etag[2:]
        if self.events.count("GET") == 3 and self.fail == "late":
            etag = '"0' + self.etag[2:]
        return 200, nonce, etag, body

    def deliver(self):
        return stage.stage(self.expected, "fixture", "fixture", self.owner, self.consume)

    def test_exact(self):
        self.assertTrue(self.deliver())
        self.assertEqual(self.events, ["PUT", "GET", "PROBE", "GET", "GET", "DELETE", "GET"])
        path = self.http.request.call_args.args[1]
        self.assertEqual(path, self.deny.call_args.args[1])
        self.assertTrue(path.startswith(stage.PREFIX + self.expected + ".json?"))
        self.owner.cleared.assert_called_once()

    def test_interrupted_callback(self):
        self.consume.side_effect = TimeoutError("private")
        with self.assertRaisesRegex(RuntimeError, "Reconcile"):
            self.deliver()
        self.owner.cleared.assert_called_once()
        self.deny.assert_called_once()

    def test_lost_creation(self):
        self.fail = "lost"
        with self.assertRaises(RuntimeError):
            self.deliver()
        self.assertEqual(self.events, ["PUT"])
        self.consume.assert_not_called()

    def test_conflict_or_replacement(self):
        for self.fail in ("conflict", "replace", "timeout", "ignored", "changed", "etag"):
            self.events.clear()
            with self.assertRaises(RuntimeError):
                self.deliver()
            self.assertNotIn("DELETE", self.events)
            self.owner.cleared.assert_not_called()
            self.server.ticket.assert_not_called()
            self.consume.assert_not_called()
            self.assertLessEqual(self.events.count("PROBE"), 1)

    def test_changed_after_plan(self):
        self.fail = "late"
        with self.assertRaises(RuntimeError):
            self.deliver()
        self.consume.assert_called_once()
        self.assertNotIn("DELETE", self.events)
        self.owner.cleared.assert_not_called()

    def test_ticket_not_retired(self):
        self.deny.return_value = (200,)
        with self.assertRaises(RuntimeError):
            self.deliver()
        self.owner.cleared.assert_not_called()

    def test_unapproved_digest(self):
        self.expected = "0"*64
        with self.assertRaises(RuntimeError):
            self.deliver()
        self.assertFalse(self.events)


if __name__ == "__main__":
    main()
