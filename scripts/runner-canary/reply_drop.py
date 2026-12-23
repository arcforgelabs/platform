"""Single-forward Linode relay. The legacy path always drops the create reply."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from hmac import compare_digest
import json
import os
import re
import socket
import threading
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from recovery import NoRedirect
from writer import Refused


API = "https://api.linode.com"
INSTANCE = "/v4/linode/instances"
FIREWALL = "/v4/networking/firewalls"
MAX_BODY = 2 * 1024 * 1024
READ_PATH = re.compile(r"/v4/(linode/types|regions|images)(/[a-z0-9/_-]+)?$")


def call_linode(method, path, payload, headers):
    request = Request(API + path, data=payload, headers=headers, method=method)
    try:
        response = build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=25)
    except HTTPError as error:
        response = error
    with response:
        content = response.read(MAX_BODY + 1)
        if len(content) > MAX_BODY:
            raise OSError("Linode response exceeded the relay limit")
        return response.code, content


def _object(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise Refused("ambiguous provider fields")
        return result
    return json.loads(raw, object_pairs_hook=unique)


class Relay:
    def __init__(self, token, *, label, region, size, forward=call_linode, record=lambda _: None):
        if not token or not token.isascii() or any(character.isspace() for character in token):
            raise Refused("reply-drop relay needs the pilot Linode credential")
        self.bearer = "Bearer " + token
        self.expected = {"label": label, "region": region, "type": size}
        self.forward = forward
        self.record = record
        self.firewall_attempted = False
        self.firewall_id = None
        self.create_attempted = False
        self.dropped_provider_id = None

    def _read_instance(self, path, headers):
        return 403, b""

    def _created(self, identity, status, body):
        self.record(identity)
        self.dropped_provider_id = identity
        return None

    def route(self, method, path, token, payload=None, query_filter=None):
        if not token or not token.isascii() or not compare_digest(token, self.bearer):
            return 403, b""
        parsed = urlsplit(path)
        if parsed.scheme or parsed.netloc or parsed.fragment or parsed.geturl() != path:
            return 403, b""
        headers = {"Authorization": self.bearer, "Accept": "application/json"}
        if method == "GET":
            firewall = f"{FIREWALL}/{self.firewall_id}"
            if not READ_PATH.fullmatch(parsed.path) and (
                self.firewall_id is None or parsed.path not in (firewall, firewall + "/devices", firewall + "/rules")
            ):
                return self._read_instance(path, headers) if not payload and not query_filter else (403, b"")
            if query_filter:
                headers["X-Filter"] = query_filter
            return self.forward(method, path, None, headers)
        if method != "POST" or parsed.query or parsed.path not in (FIREWALL, INSTANCE):
            return 403, b""
        headers["Content-Type"] = "application/json"
        settings = _object(payload)
        if not isinstance(settings, dict):
            return 400, b""
        if parsed.path == FIREWALL:
            if self.firewall_attempted or settings.get("label") != self.expected["label"] + "-fw":
                return 409, b""
            if settings.get("rules", {}).get("inbound_policy") != "DROP":
                return 403, b""
            self.firewall_attempted = True
            status, body = self.forward(method, path, payload, headers)
            if 200 <= status < 300:
                identity = _object(body)["id"]
                if type(identity) is not int or identity <= 0:
                    return 502, b""
                self.firewall_id = identity
            return status, body
        if self.create_attempted:
            return 409, b""
        if (any(settings.get(key) != value for key, value in self.expected.items())
                or type(settings.get("firewall_id")) is not int or settings["firewall_id"] != self.firewall_id):
            return 403, b""
        # An unknown upstream result still consumes the single forward.
        self.create_attempted = True
        status, body = self.forward(method, path, payload, headers)
        if not 200 <= status < 300:
            return status, body
        created = _object(body)
        identity = created["id"]
        if (type(identity) is not int or identity <= 0
                or any(created.get(key) != value for key, value in self.expected.items())):
            return 502, b""
        return self._created(identity, status, body)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def handle_request(self):
        self.connection.settimeout(30)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= MAX_BODY:
                outcome = (413, b"")
            else:
                payload = self.rfile.read(size) if size else None
                outcome = self.server.relay.route(
                    self.command, self.path, self.headers.get("Authorization"),
                    payload, self.headers.get("X-Filter"),
                )
        except (OSError, KeyError, ValueError, TypeError, AttributeError, Refused):
            outcome = (502, b"")
        if outcome is None:
            self.close_connection = True
            self.connection.shutdown(socket.SHUT_RDWR)
            return
        status, body = outcome
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = handle_request


@contextmanager
def listen(relay):
    # A single listener serializes the one-firewall and one-instance forwarding.
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.relay = relay
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


class DropReceipt:
    def __init__(self, path, effect):
        self.path, self.effect = path, str(effect)

    def record(self, provider_id):
        # The enclosing workspace belongs to the writer. Never replace proof
        # for an earlier provider result.
        with self.path.open("x") as receipt:
            json.dump({"effect": self.effect, "provider_id": provider_id}, receipt)
            receipt.flush()
            os.fsync(receipt.fileno())
        parent = os.open(self.path.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)

    def matches(self, provider_id):
        try:
            return json.loads(self.path.read_bytes()) == {"effect": self.effect, "provider_id": provider_id}
        except (OSError, ValueError):
            return False
