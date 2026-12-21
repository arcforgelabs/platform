"""Offline verification only. No external transport or credential required."""
import importlib.util
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
import io
import socket
import threading
import json

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("observer", HERE / "observer.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
NOW = 1800000100
NEW = {"object": "console/2027/01/15/20270115T080000Z.acpg", "bytes": 1024, "key_id": "a"*16,
       "uploaded": 1800000000000, "tables": 1, "rows": 4}
OLD = dict(NEW, object="console/2027/01/14/20270114T080000Z.acpg", uploaded=1799913600000)
TABLE = {"table": "sample", "backup": 4, "postgres": 4, "match": True}
OK = {"object": NEW["object"], "written": False, "match": True, "tables": [TABLE]}


class Fixture:
    def __init__(self):
        self.listing = {"backups": [OLD, NEW]}
        self.answer = OK
        self.requests = []

    def list_copies(self):
        return self.listing

    def test_copy(self, request):
        self.requests.append(request)
        return self.answer


class Monitor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / m.FILE
        self.api = Fixture()

    def observe(self, now=NOW):
        return m.observe(self.folder, self.api, lambda: now)

    def values(self):
        return [int(line.split()[1]) for line in self.path.read_text().splitlines()]

    def test_newest_named_once_without_write(self):
        receipt = self.observe()
        self.assertEqual(receipt["result"], "passed")
        self.assertEqual(self.api.requests, [{"object": NEW["object"], "write": False}])
        self.assertEqual(self.values(), [1800000000, NOW, NOW, 1])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)
        for value in [str(receipt), self.path.read_text()]:
            for forbidden in (NEW["object"], NEW["key_id"], "sample", "arcforge_console_pg_"):
                self.assertNotIn(forbidden, value)

    def test_local_socket_protocol(self):
        endpoint = self.folder / "inspect.sock"
        client = runpy.run_path(str(HERE / "check.py"))["Inspection"](endpoint)
        log = []
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(str(endpoint))
            server.listen()
            server.settimeout(3)

            def broker():
                for answer in (self.api.listing, OK):
                    with server.accept()[0] as conn:
                        conn.settimeout(3)
                        with conn.makefile("rb") as stream:
                            log.append(json.loads(stream.read(1024)))
                        conn.sendall(json.dumps(answer).encode())

            worker = threading.Thread(target=broker)
            worker.start()
            result = m.observe(self.folder, client, lambda: NOW)
            worker.join(4)
        self.assertEqual(result["result"], "passed")
        self.assertEqual(log, [{"op": "list"}, {"op": "test", "object": NEW["object"], "write": False}])
        with self.assertRaises(ValueError):
            client.test_copy({"object": NEW["object"], "write": True})

    def test_broker_unavailability_and_null(self):
        client = runpy.run_path(str(HERE / "check.py"))["Inspection"](self.folder / "absent.sock")
        with patch.object(client, "exchange", return_value={"status": "unavailable"}):
            self.assertEqual(m.observe(self.folder, client)["result"], "unavailable")
        with patch.object(client, "exchange", return_value=None), self.assertRaises(ValueError):
            m.observe(self.folder, client)
        self.assertFalse(self.path.exists())

    def test_temporary_tables_and_new_empty_table(self):
        self.api.answer = dict(OK, tables=[TABLE, dict(TABLE, table="later", backup=0, postgres=0)])
        self.assertEqual(self.observe()["result"], "passed")

    def test_extra_nonempty_table_rejected_even_when_total_matches(self):
        self.api.answer = dict(OK, tables=[dict(TABLE, table=name, backup=2, postgres=2)
                                            for name in ("sample", "later")])
        self.assertEqual(self.observe()["result"], "test_failed")
        self.assertEqual(self.values(), [1800000000, 0, NOW, 0])

    def test_same_second_upload(self):
        self.api.listing = {"backups": [dict(NEW, uploaded=NOW*1000+500)]}
        with self.assertRaises(m.Refused):
            self.observe(NOW+0.25)
        self.assertEqual(self.observe(NOW+0.75)["result"], "passed")

    def test_disabled_does_not_refresh(self):
        self.observe()
        original = self.path.read_bytes()
        self.api.listing = None
        self.assertEqual(self.observe(NOW+86400)["result"], "unavailable")
        self.assertEqual(original, self.path.read_bytes())
        self.assertEqual(len(self.api.requests), 1)

    def test_empty_list(self):
        self.api.listing = {"backups": []}
        self.assertEqual(self.observe()["result"], "empty")
        self.assertEqual(self.values(), [0, 0, NOW, 0])
        self.assertEqual(self.api.requests, [])

    def test_bad_input_no_refresh(self):
        self.observe()
        original = self.path.read_bytes()
        for bad in ({"uploaded": (NOW+1)*1000}, {"bytes": 0}, {"tables": True}, {"rows": -1},
                    {"object": OLD["object"].replace("/14/", "/16/")}, {"key_id": ""}, {"extra": "unexpected"}):
            self.api.listing = {"backups": [dict(NEW, **bad)]}
            with self.assertRaises(m.Refused):
                self.observe(NOW)
        self.api.listing = {"backups": [NEW, NEW]}
        with self.assertRaises(m.Refused):
            self.observe()
        self.assertEqual(len(self.api.requests), 1)
        self.assertEqual(original, self.path.read_bytes())

    def test_false_success_rejected_after_restart(self):
        self.observe()
        self.api = Fixture()
        for change in ({"object": OLD["object"]}, {"written": True}, {"match": False}, {"tables": []},
                       {"tables": [dict(TABLE, match=False)]}, {"tables": [dict(TABLE, postgres=2)]},
                       {"tables": [dict(TABLE, backup=2, postgres=2)]}, {"tables": [TABLE, TABLE]},
                       {"tables": [dict(TABLE, rows=[])]}, {"payload": []}):
            self.api.answer = dict(OK, **change)
            self.assertEqual(self.observe(NOW+86400)["result"], "test_failed")
            self.assertEqual(self.values(), [1800000000, NOW, NOW+86400, 0])

    def test_timeout_publishes_freshness_first(self):
        def fail(_):
            self.assertEqual(self.values(), [1800000000, 0, NOW, 0])
            raise TimeoutError
        self.api.test_copy = fail
        self.assertEqual(self.observe()["result"], "test_failed")

    def test_overlapping_tick(self):
        def second(_):
            with self.assertRaises(BlockingIOError):
                self.observe()
            return OK
        self.api.test_copy = second
        self.assertEqual(self.observe()["result"], "passed")

    def test_previous_clock_regression(self):
        self.observe()
        with self.assertRaises(m.Refused):
            self.observe(NOW-1)

    def test_failed_publish_leaves_file_intact(self):
        self.observe()
        original = self.path.read_bytes()
        with patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
            self.observe(NOW+1)
        self.assertEqual(original, self.path.read_bytes())
        self.assertEqual(len(self.api.requests), 1)

    def test_corrupt_previous_refused(self):
        self.path.write_text("invalid\n")
        with self.assertRaises(m.Refused):
            self.observe()
        self.assertEqual(self.api.requests, [])

    def test_alert_boundaries(self):
        for threshold in (93600, 180000):
            self.assertFalse(m.overdue(NOW, NOW+threshold, threshold))
            self.assertTrue(m.overdue(NOW, NOW+threshold+1, threshold))
            self.assertTrue(m.overdue(0, NOW, threshold))

    def test_source_parity(self):
        source = HERE.parents[1] / "ansible/roles/gateway-runner/files/platform-console"
        if not source.exists():
            self.skipTest("run in Platform to compare against its gateway source")
        legacy = runpy.run_path(str(source))
        original = self.folder / "legacy.prom"

        def call(method, path, *args):
            if (method, path) == ("GET", "/api/runner/pg/backups"):
                return self.api.listing
            self.assertEqual((method, path, args), ("POST", "/api/runner/pg/restore", ({"write": False},)))
            return self.api.answer

        for index, answer in enumerate([OK, dict(OK, match=False), None]):
            if answer is None:
                self.api.listing = {"backups": []}
            self.api.answer = answer
            now = NOW+index*86400
            legacy["pg_watch"](call, str(original), now, io.StringIO())
            self.observe(now)
            legacy_values = [int(line.split()[1]) for line in original.read_text().splitlines()
                             if not line.startswith("#")]
            self.assertEqual(legacy_values, self.values()[:3])


if __name__ == "__main__":
    unittest.main()
