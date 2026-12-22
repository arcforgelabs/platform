import unittest
from unittest.mock import patch
import signer_runtime as runtime


class Boundary(unittest.TestCase):
    def test_private_metadata_only(self):
        receipt = dict(run="37", source="f"*40, start=100, end=400)
        paths = runtime.jobs.paths("37", receipt["source"])
        metadata = paths[0].replace("/data/", "/metadata/")
        with patch.object(runtime, "HTTPSConnection") as connect, patch.object(runtime.time, "time", return_value=110) as clock:
            client = runtime._reader("cleanup", 1, {}, receipt, "private")
            for method, path in [("GET", paths[0]), ("GET", metadata.replace("37-", "38-")),
                                 ("POST", metadata), ("DELETE", metadata)]:
                with self.assertRaises(Exception):
                    client(method, path, None)
            connect.assert_not_called()
            clock.return_value = 411
            conn = connect.return_value
            conn.getresponse.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                client("DELETE", metadata, None)
            with self.assertRaises(Exception):
                client("DELETE", metadata, None)
            connect.assert_called_once_with("127.0.0.1", 1055, timeout=4)
            conn.set_tunnel.assert_called_once_with(runtime.NODES[1], 8200)
            conn.close.assert_called_once()

    def test_deadline_crossings(self):
        receipt = dict(run="37", source="f"*40, start=100, end=400)
        path = runtime.jobs.paths("37", receipt["source"])[0].replace("/data/", "/metadata/")
        with patch.object(runtime, "HTTPSConnection") as connect, patch.object(runtime.time, "time") as clock:
            client = runtime._reader("cleanup", 1, {}, receipt, "private")
            clock.side_effect = [559, 560]
            conn = connect.return_value
            with self.assertRaises(Exception):
                client("DELETE", path, None)
            conn.request.assert_not_called()
            installed = {"accessors": {k: "auth_jwt_" + str(i) for i, k in enumerate(runtime.jobs.LANES)}}
            client = runtime._reader("inspector", 1, installed, receipt, "private")
            clock.side_effect = [218, 219, 220]
            reply = conn.getresponse.return_value
            reply.status, reply.read.return_value = 200, b'{}'
            with self.assertRaises(Exception):
                client("GET", runtime.jobs.STORE + "/config", None)
            reply.read.assert_called_once()

    def test_inspector(self):
        installed = {"accessors": {k: "auth_jwt_" + str(i) for i, k in enumerate(runtime.jobs.LANES)}}
        with patch.object(runtime, "HTTPSConnection") as connect, patch.object(runtime.time, "time", return_value=110) as clock:
            client = runtime._reader("inspector", 1, installed, {"start": 100}, "private")
            path = runtime.jobs.STORE + "/config"
            reply = connect.return_value.getresponse.return_value
            reply.status, reply.read.return_value = 200, b'{}'
            self.assertEqual(client("GET", path, None), (200, {}))
            for method, key in [("DELETE", path), ("GET", "sys/auth"), ("GET", path + "?list=true")]:
                with self.assertRaises(Exception):
                    client(method, key, None)
            clock.return_value = 220
            with self.assertRaises(Exception):
                client("GET", path, None)
            self.assertEqual(connect.call_count, 1)


if __name__ == "__main__":
    unittest.main()
