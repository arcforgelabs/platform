"""Exercise the scoped relay with synthetic credentials and no upstream traffic."""
from http.client import HTTPConnection, RemoteDisconnected
import json
import unittest
from unittest.mock import Mock
from urllib.parse import urlsplit

from reply_drop import FIREWALL, INSTANCE, Relay, listen
from writer import Refused


FIELDS = {"label": "pilot-local", "region": "ap-southeast", "type": "g6-standard-2"}


class ReplyDrop(unittest.TestCase):
    def test_successful_create_reply_is_dropped_once(self):
        upstream = Mock(side_effect=[(200, b'{"id":61}'),
                                     (200, json.dumps(dict(FIELDS, id=901)).encode())])
        receipt = Mock()
        relay = Relay("fixture-token", **{"label": FIELDS["label"], "region": FIELDS["region"],
                                         "size": FIELDS["type"], "forward": upstream, "record": receipt})
        with listen(relay) as endpoint:
            server = urlsplit(endpoint)

            def post(path, body, token="fixture-token"):
                connection = HTTPConnection(server.hostname, server.port, timeout=4)
                try:
                    connection.request("POST", path, json.dumps(body), {"Authorization": "Bearer " + token})
                    return connection.getresponse().status
                finally:
                    connection.close()

            firewall = {"label": "pilot-local-fw", "rules": {"inbound_policy": "DROP"}}
            self.assertEqual(post(FIREWALL, firewall, "other"), 403)
            self.assertEqual(post(FIREWALL, firewall), 200)
            self.assertEqual(post(INSTANCE, dict(FIELDS, firewall_id=99)), 403)
            self.assertEqual(post(INSTANCE, dict(FIELDS, label="other", firewall_id=61)), 403)
            with self.assertRaises(RemoteDisconnected):
                post(INSTANCE, dict(FIELDS, firewall_id=61))
            receipt.assert_called_once_with(901)
            self.assertEqual(post(INSTANCE, dict(FIELDS, firewall_id=61)), 409)
            self.assertEqual(post(FIREWALL, firewall), 409)
        self.assertEqual(relay.dropped_provider_id, 901)
        self.assertEqual([item.args[1] for item in upstream.call_args_list], [FIREWALL, INSTANCE])

    def test_unknown_upstream_create_result_cannot_be_retried(self):
        upstream = Mock(side_effect=[(200, b'{"id":61}'), OSError("connection failed")])
        relay = Relay("fixture", label=FIELDS["label"], region=FIELDS["region"], size=FIELDS["type"], forward=upstream)
        firewall = {"label": "pilot-local-fw", "rules": {"inbound_policy": "DROP"}}
        relay.route("POST", FIREWALL, "Bearer fixture", json.dumps(firewall).encode())
        request = json.dumps(dict(FIELDS, firewall_id=61)).encode()
        with self.assertRaises(OSError):
            relay.route("POST", INSTANCE, "Bearer fixture", request)
        self.assertEqual(relay.route("POST", INSTANCE, "Bearer fixture", request), (409, b""))
        self.assertIsNone(relay.dropped_provider_id)
        self.assertEqual(upstream.call_count, 2)

    def test_failed_receipt_commit_keeps_the_create_spent(self):
        upstream = Mock(side_effect=[(200, b'{"id":61}'), (200, json.dumps(dict(FIELDS, id=901)).encode())])
        relay = Relay("fixture", label=FIELDS["label"], region=FIELDS["region"], size=FIELDS["type"],
                      forward=upstream, record=Mock(side_effect=Refused("receipt refused")))
        firewall = {"label": "pilot-local-fw", "rules": {"inbound_policy": "DROP"}}
        relay.route("POST", FIREWALL, "Bearer fixture", json.dumps(firewall).encode())
        request = json.dumps(dict(FIELDS, firewall_id=61)).encode()
        with self.assertRaises(Refused):
            relay.route("POST", INSTANCE, "Bearer fixture", request)
        self.assertEqual(relay.route("POST", INSTANCE, "Bearer fixture", request), (409, b""))
        self.assertIsNone(relay.dropped_provider_id)
        self.assertEqual(upstream.call_count, 2)


if __name__ == "__main__":
    unittest.main()
