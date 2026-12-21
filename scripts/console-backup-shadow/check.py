"""Linux entry point. No network, provider key or general runner token."""
import json
from pathlib import Path
import runpy
import socket
import stat
import sys

ROOT = Path(__file__).resolve().parent
SOCKET = Path("/run/arcforge-console-check/inspect.sock")
STATE = Path("/var/lib/arcforge-console-shadow")
MAX_REPLY = 512 * 1024


class Inspection:
    """Only the two local requests below. The broker is a separate approval."""

    def __init__(self, endpoint):
        self.endpoint = endpoint

    def exchange(self, request):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(120)
            client.connect(str(self.endpoint))
            client.sendall(json.dumps(request).encode("ascii") + b"\n")
            client.shutdown(socket.SHUT_WR)
            with client.makefile("rb") as stream:
                raw = stream.read(MAX_REPLY + 1)
        if len(raw) > MAX_REPLY:
            raise ValueError
        return json.loads(raw)

    def list_copies(self):
        reply = self.exchange({"op": "list"})
        if reply == {"status": "unavailable"}:
            return None
        if reply is None:
            raise ValueError
        return reply

    def test_copy(self, body):
        if set(body) != {"object", "write"} or body["write"] is not False:
            raise ValueError
        return self.exchange({"op": "test", "object": body["object"], "write": False})


def main():
    try:
        for path in (SOCKET.parent, SOCKET):
            meta = path.lstat()
            expected = stat.S_ISSOCK if path == SOCKET else stat.S_ISDIR
            if not expected(meta.st_mode) or meta.st_uid != 0 or (path == SOCKET.parent and meta.st_mode & 0o022):
                raise ValueError
        observe = runpy.run_path(str(ROOT / "observer.py"))["observe"]
        receipt = observe(STATE, Inspection(SOCKET))
        print(json.dumps(receipt, sort_keys=True))
        return 0 if receipt["result"] == "passed" else 1
    except Exception:
        print("Console backup observation unavailable", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
