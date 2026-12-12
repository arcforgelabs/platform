"""Exercise Linux peer authentication with two unprivileged OS identities."""
import json
from io import BytesIO
from pathlib import Path
import pwd
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, call

from bridge import bridge
from transport import WriterSocket


def send_request(path, payload):
    with socket.socket(socket.AF_UNIX) as connection:
        connection.settimeout(5)
        connection.connect(path)
        connection.sendall(payload.encode() + b"\n")
        with connection.makefile("rb") as response:
            return json.loads(response.readline())


def bridged_request(path, payload):
    destination = BytesIO()
    assert bridge(BytesIO(payload.encode() + b"\n"), destination, path) == 0
    return json.loads(destination.getvalue())


class Identity(unittest.TestCase):
    def test_only_the_peer_uid_supplies_identity(self):
        first = pwd.getpwnam("daemon")
        second = pwd.getpwnam("nobody")
        writer = Mock()
        writer.create.side_effect = ["reconcile", "hold"]
        writer.reconcile.return_value = "completed"
        with tempfile.TemporaryDirectory(prefix="runner-canary-auth-", dir="/tmp") as directory:
            root = Path(directory)
            root.chmod(0o711)
            endpoint = root / "writer.sock"
            with WriterSocket(endpoint, writer, {first.pw_uid: "runner_a", second.pw_uid: "runner_b"}) as server:
                # The fixture needs both UIDs to connect. Deploy uses a
                # dedicated socket group and a protected runtime directory.
                endpoint.chmod(0o666)
                thread = threading.Thread(target=server.serve_forever)
                thread.start()
                self.addCleanup(thread.join, 5)

                def submit(user, payload):
                    response = subprocess.run(
                        [sys.executable, str(Path(__file__).resolve()), "request", str(endpoint), payload],
                        user=user.pw_uid, group=user.pw_gid, extra_groups=[], check=True,
                        capture_output=True, text=True, timeout=10,
                    )
                    return json.loads(response.stdout)["status"]

                try:
                    self.assertEqual(send_request(str(endpoint), '{"generation":1}')["status"], "refused")
                    self.assertEqual(submit(first, '{"generation":1,"runner":"runner_b"}'), "refused")
                    self.assertEqual(submit(first, '{"generation":1}'), "reconcile")
                    self.assertEqual(submit(second, '{"generation":2}'), "hold")
                    self.assertEqual(submit(second, '{"generation":2,"operation":"reconcile"}'), "completed")
                    self.assertEqual(writer.create.call_args_list, [call("runner_a", 1), call("runner_b", 2)])
                    writer.reconcile.assert_called_once_with("runner_b", 2)
                finally:
                    server.shutdown()


if __name__ == "__main__":
    if sys.argv[1:2] == ["request"]:
        print(json.dumps(bridged_request(*sys.argv[2:])))
    else:
        unittest.main()
