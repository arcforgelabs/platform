#!/usr/bin/env python3
"""Offline tests for platform-backup-runner (platform#1052). No console, box or key.

python3 -I ansible/roles/gateway-runner/tests/test-platform-backup-runner.py
"""
import runpy
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()

FILES = Path(__file__).resolve().parent.parent / "files"
loader = importlib.machinery.SourceFileLoader("backup_runner", str(FILES / "platform-backup-runner"))
br = importlib.util.module_from_spec(importlib.util.spec_from_loader("backup_runner", loader))
loader.exec_module(br)

ASK = "11111111-1111-4111-8111-111111111111"
ASK2 = "22222222-2222-4222-8222-222222222222"
KEY = "20261117T060000Z-a1b2c3d4.tar.gz"
OLD = "20261116T000000Z-0000beef.tar.gz"
TOKEN = {"client_id": "runner.access", "client_secret": "SYNTHETIC"}


class FakeConsole:
    """The runner API as ui/worker/runner.ts answers it; records each call."""

    def __init__(self, asks):
        self.asks, self.calls, self.parts = asks, [], []

    def __call__(self, method, url, headers, data=None, content_type=""):
        assert headers["CF-Access-Client-Id"] == "runner.access"
        path = url.removeprefix(br.CONSOLE)
        if method == "PUT":
            self.parts.append(data)
            self.calls.append((method, path.split("?")[0], len(data)))
            return {"part": len(self.parts), "etag": f"e{len(self.parts)}"}
        body = json.loads(data) if data else None
        self.calls.append((method, path, body))
        if path == "/api/runner/backups":
            return {"requests": self.asks}
        if path.endswith("/devices/refused"):
            return {"devices": getattr(self, "refused", [])}
        if path.endswith("/upload"):
            return {"upload": "u-1", "part_bytes": 5 * 1024 * 1024}
        if path.endswith("/upload/done"):
            box = next(a["box_id"] for a in self.asks if a["id"] in path)
            return {"object": f"exports/{box}/{path.split('/')[4]}.tar.gz"}
        return {}


class BackupRunnerTests(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp()
        self.imports = tempfile.mkdtemp()
        self.jobs = []

    def tearDown(self):
        shutil.rmtree(self.out)
        shutil.rmtree(self.imports)

    def job(self, rc=0, export_bytes=b"", listed=(KEY, OLD), state="on", result=None):
        def run(argv):
            self.jobs.append(argv)
            box = os.path.join(self.out, argv[1])
            shutil.rmtree(box, ignore_errors=True)  # platform-customer-gateway: a fresh folder per job
            os.makedirs(box)
            if argv[0] == "backup-now":
                return rc  # its tags write no list
            with open(os.path.join(box, "list.json"), "w") as f:
                json.dump({"state": state, "list": json.dumps({"backups": [{"key": k} for k in listed]})}, f)
            if argv[0] == "import":
                # platform-customer-gateway moves the upload into the job folder; the role leaves its report.
                os.rename(os.path.join(self.imports, argv[1], "import.tar.gz"), os.path.join(box, "import.tar.gz"))
                with open(os.path.join(box, "import-report.json"), "w") as f:
                    json.dump(result if result is not None else {
                        "result": "ok", "assets": 2, "state_files": 40, "state_bytes": 9000, "agents": 1,
                        "imported": "main", "plugins": ["voice-call"], "channels": ["telegram"],
                        "extra": "never reported"}, f)
            if argv[0] == "export" and rc == 0:
                with open(os.path.join(box, "export.tar.gz"), "wb") as f:
                    f.write(export_bytes)
            return rc
        return run

    def tick(self, asks, download=None, **job):
        console = FakeConsole(asks)
        self.downloads = []

        def fetch(url, headers, path):
            self.downloads.append((url.removeprefix(br.CONSOLE), oct(os.stat(os.path.dirname(path)).st_mode & 0o777)))
            if download is not None:
                raise download
            with open(path, "wb") as f:
                f.write(b"stock archive")
            return 13

        br.run(br.Console(TOKEN, send=console, download=fetch), job=self.job(**job), out=self.out,
               imports=self.imports)
        return console

    def test_support_receipt_sends_only_the_fixed_get_and_allowlists_output(self):
        row = {
            "request_id": ASK, "box_id": TEAM_BOX, "kind": "support", "state": "done",
            "requested_at": 1795089547000, "updated_at": 1795089548000,
        }
        endpoint = br.CONSOLE + "/api/runner/support-receipt-1534"
        for request_id in (None, ASK):
            lookup = "candidate" if request_id is None else "matched"
            send = mock.Mock(return_value={"lookup": lookup, "request": {**row, "report": "private"}})
            console = br.Console(TOKEN, send=send)
            self.assertEqual(console.support_receipt(request_id), {"lookup": lookup, "request": row})
            send.assert_called_once_with("GET", endpoint + ("/" + ASK if request_id else ""), console.headers)
        for request_id in (None, ASK2):
            with self.assertRaises(br.Refused):
                console.support_receipt(request_id)
        for bad in ("run", "c0test", ASK + "?kind=now", ASK + "/upload"):
            send.reset_mock()
            with self.assertRaises(br.Refused):
                console.support_receipt(bad)
            send.assert_not_called()
        for field, value in (("box_id", "c0test"), ("kind", "export"), ("state", "private"), ("updated_at", True)):
            with self.subTest(field=field):
                send.return_value = {"lookup": "matched", "request": {**row, field: value}}
                with self.assertRaises(br.Refused):
                    console.support_receipt(ASK)

    def test_support_receipt_cli_does_not_run_the_queue(self):
        with mock.patch.object(br.os, "geteuid", return_value=0), \
                mock.patch("builtins.open", mock.mock_open(read_data=json.dumps(TOKEN))) as token, \
                mock.patch.object(br, "Console") as console, \
                mock.patch.object(br, "run") as run, mock.patch("builtins.print") as output:
            console.return_value.support_receipt.return_value = {"lookup": "ambiguous"}
            self.assertEqual(br.main(["support-receipt-1534", ASK]), 0)
            token.assert_called_once_with(br.RUNNER_API_TOKEN)
            console.return_value.support_receipt.assert_called_once_with(ASK)
            self.assertEqual(json.loads(output.call_args.args[0]), {"lookup": "ambiguous"})
            with self.assertRaises(SystemExit):
                br.main(["support-receipt-1534", "run"])
            run.assert_not_called()

    def test_support_receipt_never_prints_malformed_credential_detail(self):
        with mock.patch.object(br.os, "geteuid", return_value=0), \
                mock.patch("builtins.open", mock.mock_open(read_data=json.dumps(TOKEN))), \
                mock.patch.object(br.Console, "support_receipt", side_effect=ValueError("SYNTHETIC header detail")), \
                mock.patch("builtins.print") as output:
            self.assertEqual(br.main(["support-receipt-1534", ASK]), 1)
            output.assert_called_once_with("platform-backup-runner: refused: support receipt unavailable", file=br.sys.stderr)

    def test_an_ask_runs_one_fixed_job_then_reports_and_lists(self):
        c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": "off", "point": None}])
        self.assertEqual(self.jobs, [["backup-off", "cqrs00", "main"]])
        self.assertEqual(c.calls[1:], [
            ("POST", f"/api/runner/backups/{ASK}", {"state": "running"}),
            ("POST", f"/api/runner/backups/{ASK}", {"state": "done"}),
            ("POST", "/api/runner/boxes/cqrs00/backups", {"state": "on", "points": [
                {"id": KEY, "at": "2026-11-17T06:00:00Z", "kind": "scheduled"},
                {"id": OLD, "at": "2026-11-16T00:00:00Z", "kind": "scheduled"}]}),
        ])

    def test_an_export_goes_up_in_parts_and_leaves_no_archive_on_the_gateway(self):
        archive = os.urandom(5 * 1024 * 1024 + 10)
        c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": "export", "point": None}], export_bytes=archive)
        self.assertEqual(b"".join(c.parts), archive)
        self.assertEqual([x[2] for x in c.calls if x[0] == "PUT"], [5 * 1024 * 1024, 10])
        done = [x for x in c.calls if x[1].endswith("/upload/done")][0]
        self.assertEqual(done[2], {"upload": "u-1", "parts": [{"part": 1, "etag": "e1"}, {"part": 2, "etag": "e2"}]})
        self.assertIn(("POST", f"/api/runner/backups/{ASK}", {"state": "done", "object": f"exports/cqrs00/{ASK}.tar.gz"}),
                      c.calls)
        self.assertFalse(os.path.exists(os.path.join(self.out, "cqrs00", "export.tar.gz")))

    def test_a_failed_upload_leaves_the_ask_running_for_the_next_tick(self):
        console = FakeConsole([{"id": ASK, "box_id": "cqrs00", "kind": "export", "point": None}])
        def refuse_part(method, url, headers, data=None, content_type=""):
            if method == "PUT":
                raise br.Refused("HTTP 500")
            return console(method, url, headers, data, content_type)
        with self.assertRaises(br.Refused):
            br.run(br.Console(TOKEN, send=refuse_part), job=self.job(export_bytes=b"x"), out=self.out)
        self.assertNotIn(("POST", f"/api/runner/backups/{ASK}", {"state": "failed"}), console.calls)
        self.assertFalse(os.path.exists(os.path.join(self.out, "cqrs00", "export.tar.gz")))

    def test_paused_backup_requests_cannot_dispatch_from_an_old_queue(self):
        for kind in ("on", "now"):
            c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": kind, "point": None}])
            self.assertEqual(self.jobs, [])
            self.assertEqual(c.calls[1:], [("POST", f"/api/runner/backups/{ASK}", {"state": "failed"})])

    def test_an_update_ask_runs_the_update_job_and_reports_no_backup_list(self):
        for kind, rc, state in (("update", 0, "done"), ("update", 1, "failed"), ("support", 0, "done"), ("support", 1, "failed")):
            self.jobs = []
            c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": kind, "point": None}], rc=rc)
            self.assertEqual(self.jobs, [[kind, "cqrs00", "main"]])
            self.assertEqual(c.calls[1:], [
                ("POST", f"/api/runner/backups/{ASK}", {"state": "running"}),
                ("POST", f"/api/runner/backups/{ASK}", {"state": state}),
            ])

    def test_one_job_at_a_time_on_a_box_and_an_unknown_kind_fails_without_a_job(self):
        c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": "delete", "point": None},
                       {"id": ASK2, "box_id": "cqrs00", "kind": "off", "point": None}])
        self.assertEqual(self.jobs, [])
        self.assertEqual(c.calls[1:], [("POST", f"/api/runner/backups/{ASK}", {"state": "failed"})])

    def test_a_restore_ask_runs_nothing_support_restores_in_v0(self):
        for point in (None, KEY):
            c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": "restore", "point": point}])
            self.assertEqual(c.calls[1:], [("POST", f"/api/runner/backups/{ASK}", {"state": "failed"})])
        self.assertEqual(self.jobs, [])

    def test_an_import_downloads_the_upload_runs_the_job_and_reports_counts_and_names(self):
        c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": "import", "point": None}])
        self.assertEqual(self.downloads, [(f"/api/runner/backups/{ASK}/import", "0o700")])
        self.assertEqual(self.jobs, [["import", "cqrs00", "main"]])
        self.assertIn(("POST", f"/api/runner/backups/{ASK}", {"state": "done", "report": {
            "result": "ok", "assets": 2, "state_files": 40, "state_bytes": 9000, "agents": 1,
            "imported": "main", "plugins": ["voice-call"], "channels": ["telegram"]}}), c.calls)
        # No copy of the upload stays on the gateway.
        self.assertEqual(os.listdir(self.imports), [])
        self.assertEqual(sorted(os.listdir(os.path.join(self.out, "cqrs00"))), ["list.json"])

    def test_an_import_the_box_refused_reports_failed_with_its_reason(self):
        c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": "import", "point": None}], rc=2,
                      result={"result": "failed", "reason": "the archive has 2 agents; an import brings exactly 1"})
        self.assertIn(("POST", f"/api/runner/backups/{ASK}", {"state": "failed", "report": {
            "result": "failed", "reason": "the archive has 2 agents; an import brings exactly 1"}}), c.calls)
        self.assertEqual(os.listdir(self.imports), [])

    def test_an_import_whose_upload_cannot_be_read_runs_no_job(self):
        c = self.tick([{"id": ASK, "box_id": "cqrs00", "kind": "import", "point": None}],
                      download=br.Refused("HTTP 404"))
        self.assertEqual(self.jobs, [["backup-list", "cqrs00", "main"]])
        self.assertIn(("POST", f"/api/runner/backups/{ASK}", {"state": "failed", "report": {
            "result": "failed", "reason": "the uploaded archive could not be read"}}), c.calls)

    def test_bad_data_from_the_console_stops_the_tick(self):
        for ask in ({"id": "x", "box_id": "cqrs00", "kind": "now"}, {"id": ASK, "box_id": "../x", "kind": "now"}):
            with self.assertRaises(br.Refused):
                self.tick([ask])
        self.assertEqual(self.jobs, [])

    def test_off_without_its_marker_and_root_only(self):
        with mock.patch.object(br.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
            br.main(["run"])
        with mock.patch.object(br.os, "geteuid", return_value=0), \
                mock.patch.object(br, "ENABLED", os.path.join(self.out, "none")), \
                mock.patch.object(br, "Console") as console:
            self.assertEqual(br.main(["run"]), 0)
        console.assert_not_called()
        with self.assertRaises(SystemExit):
            br.main(["run", "--now"])

REQ = "0f8fad5b-d9cb-469f-a165-70867728950e"
REQ2 = "1b4e28ba-2fa1-41d2-883f-0016d3cca427"
DEV, DEV2 = "ab" * 32, "cd" * 32


class DeviceJobTests(unittest.TestCase):
    """Connect a computer (platform#1729): device asks run device modes and report the box's list."""

    def setUp(self):
        self.devices, self.refused_dir = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.jobs = []

    def tearDown(self):
        shutil.rmtree(self.devices)
        shutil.rmtree(self.refused_dir)

    def job(self, requests=(), result="ok", rc=0):
        def run(argv):
            self.jobs.append(argv)
            box = os.path.join(self.devices, argv[1])
            shutil.rmtree(box, ignore_errors=True)
            os.makedirs(box)
            with open(os.path.join(box, "devices.json"), "w") as f:
                json.dump({"result": result, "requests": list(requests), "devices": []}, f)
            return rc
        return run

    def run_ask(self, ask, refused=(), now=None, **kw):
        fake = FakeConsole([ask])
        fake.refused = list(refused)
        console = br.Console(TOKEN, send=fake)
        state = br.device_job(console, ask["id"], ask["box_id"], ask["kind"], ask.get("point"), self.job(**kw),
                              self.devices, self.refused_dir, now=now)
        reports = [c[2] for c in fake.calls if c[0] == "POST"]
        return state, reports

    def request(self, rid=REQ, dev=DEV, at=2000):
        return {"id": rid, "device_id": dev, "name": "Mac", "platform": "macos", "roles": ["node"], "requested_at": at}

    def test_a_read_runs_device_list_with_the_refused_ids_and_reports_the_list(self):
        state, reports = self.run_ask({"id": ASK, "box_id": "cqrs00", "kind": "devices", "point": None},
                                      refused=[DEV2], requests=[self.request()])
        self.assertEqual(state, "done")
        self.assertEqual(self.jobs, [["device-list", "cqrs00", "main"]])
        with open(os.path.join(self.refused_dir, "cqrs00.json")) as f:
            self.assertEqual(json.load(f), [DEV2])
        self.assertEqual(reports[-1]["state"], "done")
        self.assertEqual(reports[-1]["report"]["requests"][0]["id"], REQ)
        self.assertNotIn("result", reports[-1]["report"])

    def test_approve_refuse_remove_pass_one_checked_id(self):
        for kind, point, mode in (("device-approve", REQ, "device-approve"), ("device-refuse", REQ, "device-reject"),
                                  ("device-remove", DEV, "device-remove")):
            self.jobs = []
            state, _ = self.run_ask({"id": ASK, "box_id": "cqrs00", "kind": kind, "point": point})
            self.assertEqual((state, self.jobs), ("done", [[mode, "cqrs00", "main", point]]))
        # An id of the wrong form runs no job.
        self.jobs = []
        state, reports = self.run_ask({"id": ASK, "box_id": "cqrs00", "kind": "device-approve", "point": "x; rm"})
        self.assertEqual((state, self.jobs, reports[-1]["state"]), ("failed", [], "failed"))

    def test_an_approval_of_a_request_that_is_gone_fails(self):
        state, _ = self.run_ask({"id": ASK, "box_id": "cqrs00", "kind": "device-approve", "point": REQ}, result="gone")
        self.assertEqual(state, "failed")

    def test_auto_approves_the_one_new_request_and_names_its_device(self):
        ask = {"id": ASK, "box_id": "cqrs00", "kind": "device-auto", "point": "1000"}
        state, reports = self.run_ask(ask, now=lambda: 5000, requests=[self.request(at=500), self.request(REQ2, DEV2)])
        self.assertEqual(state, "done")
        self.assertEqual(self.jobs, [["device-list", "cqrs00", "main"], ["device-approve", "cqrs00", "main", REQ2]])
        self.assertEqual(reports[-1]["report"]["approved"], DEV2)

    def test_auto_waits_while_none_asks_and_approves_none_of_two_or_a_refused_one(self):
        ask = {"id": ASK, "box_id": "cqrs00", "kind": "device-auto", "point": "1000"}
        state, reports = self.run_ask(ask, now=lambda: 5000, requests=[])
        self.assertEqual((state, [r["state"] for r in reports]), ("running", ["running"]))
        self.jobs = []
        state, reports = self.run_ask(ask, now=lambda: 5000, requests=[self.request(), self.request(REQ2, DEV2)])
        self.assertEqual(state, "done")
        self.assertEqual(self.jobs, [["device-list", "cqrs00", "main"]])
        self.assertNotIn("approved", reports[-1]["report"])
        self.jobs = []
        state, _ = self.run_ask(ask, refused=[DEV], now=lambda: 5000, requests=[self.request()])
        self.assertEqual((state, self.jobs), ("running", [["device-list", "cqrs00", "main"]]))
        # The window closes after 10 minutes.
        state, reports = self.run_ask(ask, now=lambda: 1000 + br.AUTO_WINDOW_MS + 1, requests=[])
        self.assertEqual(state, "done")
        self.assertNotIn("approved", reports[-1]["report"])


if __name__ == "__main__":
    unittest.main()
