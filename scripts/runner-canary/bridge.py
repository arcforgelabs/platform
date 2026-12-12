"""Forward one request from a restricted runner SSH session to the writer."""
from pathlib import Path
import socket
import sys

from transport import MAX_REQUEST


SOCKET = Path("/run/arcforge-runner-canary/writer.sock")


def bridge(source, destination, endpoint=SOCKET):
    request = source.readline(MAX_REQUEST + 1)
    if not request.endswith(b"\n") or len(request) > MAX_REQUEST:
        return 1
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(620)
            connection.connect(str(endpoint))
            connection.sendall(request)
            with connection.makefile("rb") as result:
                response = result.readline(MAX_REQUEST + 1)
    except OSError:
        return 1
    if not response.endswith(b"\n") or len(response) > MAX_REQUEST:
        return 1
    destination.write(response)
    destination.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(bridge(sys.stdin.buffer, sys.stdout.buffer))
