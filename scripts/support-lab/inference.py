"""Private loopback relay for the synthetic lab's single API model."""
from hmac import compare_digest
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import sys
import time

HOST = "api.openai.com"
MODEL = "gpt-6.2-sol"
ROUTE = "/v1/chat/completions"
PORT = 32904
MAX_BYTES = 48_000
MAX_REQUESTS = 24
MAX_INPUT_BUDGET = 240_000
MAX_OUTPUT = 640
MAX_RESPONSE = 1_000_000


def payload(raw):
    incoming = json.loads(raw)
    if incoming["model"] != MODEL:
        raise ValueError("model")
    messages = []
    for msg in incoming["messages"]:
        role, content = msg["role"], msg["content"]
        if role not in ("system", "developer", "user", "assistant") or msg.get("tool_calls"):
            raise ValueError("role")
        if isinstance(content, list):
            if any(p["type"] != "text" or not isinstance(p["text"], str) for p in content):
                raise ValueError("text only")
            content = "".join(p["text"] for p in content)
        if not isinstance(content, str):
            raise ValueError("text only")
        messages.append({"role": role, "content": content})
    stream = incoming.get("stream") is True
    # The gateway can declare internal tools even when the lab denies tools.
    # Only text messages go upstream, regardless of the caller's declarations.
    request = {
        "model": MODEL, "messages": messages, "reasoning_effort": "low",
        "max_completion_tokens": MAX_OUTPUT, "store": False, "service_tier": "default",
        "stream": stream,
    }
    if stream:
        request["stream_options"] = {"include_usage": True}
    return request


class ProviderConnection(HTTPSConnection):
    def connect(self):
        # No runtime DNS, redirects, proxy environment or user-defined destination.
        for address in self.addresses:
            try:
                sock = socket.create_connection((address, 443), self.timeout)
            except OSError:
                continue
            try:
                self.sock = self.context.wrap_socket(sock, server_hostname=HOST)
            except OSError:
                sock.close()
                raise
            return
        raise OSError("Provider unavailable")

    def __init__(self, addresses):
        super().__init__(HOST, timeout=45)
        self.addresses = addresses
        self.context = ssl.create_default_context()


class Relay(HTTPServer):
    def __init__(self, key, token, addresses):
        super().__init__(("127.0.0.1", PORT), Handler)
        self.key, self.token, self.addresses = key, token, addresses
        self.calls = self.reserved = 0

    def reserve(self, size):
        # Count retries and failed requests too. Keep extra room for framing tokens.
        charge = size + 2048
        if self.calls >= MAX_REQUESTS or self.reserved + charge > MAX_INPUT_BUDGET:
            return False
        self.calls += 1
        self.reserved += charge
        return True


def read_completion(response, stream, deadline):
    """Hold the small private draft until the provider completes its response."""
    if not stream:
        body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE:
            raise ValueError("incomplete completion")
        item = json.loads(body)
        if not any(choice.get("finish_reason") == "stop" for choice in item.get("choices", [])):
            raise ValueError("incomplete completion")
        return body, item.get("usage")
    body = bytearray()
    usage = None
    finished = False
    while len(body) < MAX_RESPONSE and time.monotonic() < deadline:
        line = response.readline(MAX_RESPONSE - len(body))
        if not line:
            break
        body.extend(line)
        if not line.startswith(b"data:"):
            continue
        event = line[5:].strip()
        if event == b"[DONE]":
            if finished and line.endswith(b"\n"):
                return bytes(body) + b"\n", usage
            break
        item = json.loads(event)
        if item.get("error"):
            break
        if any(choice.get("finish_reason") == "stop" for choice in item.get("choices", [])):
            finished = True
        if isinstance(item.get("usage"), dict):
            usage = item["usage"]
    raise ValueError("incomplete stream")


class Handler(BaseHTTPRequestHandler):
    timeout = 50

    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path != "/healthz":
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"support-lab-api:gpt-6.2-sol:low\n")

    def do_POST(self):
        if self.path != ROUTE or not compare_digest(
            self.headers.get("Authorization", "").encode(), self.server.token
        ):
            self.send_error(403)
            return
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= MAX_BYTES:
                raise ValueError("size")
            request = payload(self.rfile.read(size))
            outbound = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode()
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            reason = str(error)
            if reason not in {"model", "role", "text only", "size"}:
                reason = type(error).__name__
            print("Relay rejected request:", reason, flush=True)
            self.send_error(400)
            return
        if not self.server.reserve(len(outbound)):
            self.send_error(429)
            return
        started = time.monotonic()
        usage = {}
        conn = ProviderConnection(self.server.addresses)
        try:
            conn.request("POST", ROUTE, outbound, {
                "Authorization": "Bearer " + self.server.key,
                "Content-Type": "application/json",
            })
            response = conn.getresponse()
            if response.status != 200:
                self.send_error(429 if response.status == 429 else 502)
                return
            body, count = read_completion(response, request["stream"], started + 80)
            if isinstance(count, dict):
                usage = {k: count[k] for k in ("prompt_tokens", "completion_tokens")
                         if type(count.get(k)) is int and count[k] >= 0}
        except (HTTPException, OSError, ValueError, AttributeError, TypeError):
            try:
                self.send_error(502)
            except OSError:
                pass
        else:
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream" if request["stream"] else "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass  # The caller disconnected.
        finally:
            conn.close()
            print(json.dumps({"request": self.server.calls, "seconds": round(time.monotonic() - started, 2),
                              "usage": usage}), flush=True)


def main():
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    key = (credentials / "provider-key").read_text().strip()
    token = (credentials / "relay-token").read_bytes().strip()
    addresses = [str(ipaddress.IPv4Address(value)) for value in sys.argv[1:]]
    if not key.startswith("sk-") or not token or not addresses or not all(
        ipaddress.IPv4Address(value).is_global for value in addresses
    ):
        raise SystemExit("Invalid Support Lab inference credentials or endpoint")
    with Relay(key, b"Bearer " + token, addresses) as relay:
        relay.serve_forever()


if __name__ == "__main__":
    main()
