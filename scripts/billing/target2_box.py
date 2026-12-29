"""Single-turn local OpenClaw adapter for the isolated Target 2 machine."""
import hmac
import http.server
import json
import os
import re
import socket
import time
import uuid

import target2_pair as pair

ADDRESS = ("127.0.0.1", 18647)
PATH = "/v1/chat/completions"
MAX_BODY = 524288


def challenge(payload):
    pair.require(payload["model"] == pair.MODEL and payload["stream"] is True
                 and type(payload.get("n", 1)) is int and payload.get("n", 1) == 1)
    # No history, tool calls, system instructions or attachments leave the box.
    messages = payload["messages"]
    pair.require(type(messages) is list and messages and messages[-1]["role"] == "user"
                 and all(m["role"] in ("system", "developer") for m in messages[:-1]))
    content = messages[-1]["content"]
    if type(content) is list:
        part, = content
        pair.require(part["type"] == "text")
        content = part["text"]
    return pair.text(content)


def stream(reply):
    request = "chatcmpl-" + uuid.uuid4().hex
    stamp = int(time.time())
    def chunk(delta, reason=None):
        obj = dict(id=request, object="chat.completion.chunk", created=stamp, model=pair.MODEL,
                   choices=[dict(index=0, delta=delta, finish_reason=reason)])
        return "data: " + json.dumps(obj) + "\n\n"
    return (chunk(dict(role="assistant", content=pair.text(reply))) + chunk({}, "stop")
            + "data: [DONE]\n\n").encode()


class Local(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_error(self, *args, **kwargs):
        self.close_connection = True
        self.send_response_only(400)
        self.end_headers()

    def do_POST(self):
        self.close_connection = True
        try:
            pair.require(self.client_address[0] == ADDRESS[0] and self.path == PATH
                         and self.requestline == "POST " + PATH + " HTTP/1.1")
            for field in ("Host", "Content-Type", "Content-Length", "Authorization"):
                pair.require(len(self.headers.get_all(field, [])) == 1)
            pair.require(self.headers["Host"] == "127.0.0.1:18647"
                         and self.headers.get_content_type() == "application/json"
                         and not any(k in self.headers for k in
                                     ("Origin", "Transfer-Encoding", "Content-Encoding", "Expect"))
                         and hmac.compare_digest(self.headers["Authorization"], "Bearer " + self.server.bearer))
            length = self.headers["Content-Length"]
            pair.require(re.fullmatch("[1-9][0-9]{0,5}", length) and int(length) <= MAX_BODY)
            raw = self.rfile.read(int(length))
            pair.require(len(raw) == int(length))
            prompt = challenge(json.loads(raw.decode("utf-8")))
            pair.active(self.server.pin)
            pair.require(not self.server.claimed)
            self.server.claimed = True
            body = stream(self.server.exchange(self.server.pin, self.server.credentials, prompt))
            pair.active(self.server.pin)
        except Exception:
            self.send_error(400)
            return
        self.send_response_only(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Single(http.server.HTTPServer):
    def handle_error(self, *args):
        pass

    def get_request(self):
        conn, peer = super().get_request()
        conn.settimeout(5)
        return conn, peer


def serve(config, exchange=pair.box):
    p, bearer, credentials = (config[k] for k in ("pin", "bearer", "access"))
    pair.require(set(config) == {"pin", "bearer", "access"}
                 and set(p) == {"account_id", "sku", "order_id", "hold", "candidate", "start", "expires"}
                 and re.fullmatch("[a-f0-9]{64}", bearer)
                 and set(credentials) == {"client_id", "client_secret"}
                 and bearer not in credentials.values())
    pair.active(p)
    with Single(ADDRESS, Local) as server:
        server.pin, server.bearer, server.credentials = p, bearer, credentials
        server.exchange, server.claimed, server.timeout = exchange, False, 1
        # Report readiness only after this process owns the loopback socket.
        address = os.environ["NOTIFY_SOCKET"]
        if address.startswith("@"):
            address = "\0" + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as ready:
            ready.sendto(b"READY=1", address)
        while not server.claimed and time.time() < p["expires"]:
            server.handle_request()


if __name__ == "__main__":
    try:
        with open(os.environ["CREDENTIALS_DIRECTORY"] + "/trial.json", "rb") as source:
            serve(json.load(source))
    except Exception:
        raise SystemExit(1) from None
