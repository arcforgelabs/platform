"""Map an authenticated local Unix peer to its canary runner identity."""
import json
from pathlib import Path
import socket
import socketserver
import struct

from writer import Refused


MAX_REQUEST = 128


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        peer = self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _, uid, _ = struct.unpack("3i", peer)
        runner = self.server.runners.get(uid)
        if runner is None:
            return self.reply("refused")
        try:
            line = self.rfile.readline(MAX_REQUEST + 1)
            if not line.endswith(b"\n") or len(line) > MAX_REQUEST:
                return self.reply("refused")
            request = json.loads(line)
            if (not isinstance(request, dict) or set(request) not in ({"generation"}, {"generation", "operation"})
                    or type(request["generation"]) is not int
                    or not 1 <= request["generation"] < 2**63):
                return self.reply("refused")
            operation = request.get("operation", "create")
            if operation == "create":
                result = self.server.writer.create(runner, request["generation"])
            elif operation == "reconcile":
                result = self.server.writer.reconcile(runner, request["generation"])
            else:
                return self.reply("refused")
        except (ValueError, TimeoutError, Refused):
            return self.reply("refused")
        self.reply(result)

    def reply(self, status):
        try:
            self.wfile.write(json.dumps({"status": status}).encode() + b"\n")
        except (BrokenPipeError, ConnectionResetError):
            # The durable permit is the evidence. A broken client connection
            # cannot grant another create or reset the spent permit.
            return


class WriterSocket(socketserver.UnixStreamServer):
    def __init__(self, path: Path, writer, runners: dict[int, str]):
        if len(runners) != 2 or min(runners) < 1 or len(set(runners.values())) != 2:
            raise ValueError("exactly two distinct non-root runner identities are required")
        self.writer = writer
        self.runners = dict(runners)
        super().__init__(str(path), Handler)
