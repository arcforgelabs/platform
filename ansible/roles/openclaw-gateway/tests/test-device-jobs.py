#!/usr/bin/env python3
"""Offline tests for files/device-jobs.py (platform#1729): stock pairing calls, cut output. No Gateway.

python3 -I ansible/roles/openclaw-gateway/tests/test-device-jobs.py
"""
import importlib.machinery
import importlib.util
from pathlib import Path
import unittest

FILES = Path(__file__).resolve().parent.parent / "files"
loader = importlib.machinery.SourceFileLoader("device_jobs", str(FILES / "device-jobs.py"))
dj = importlib.util.module_from_spec(importlib.util.spec_from_loader("device_jobs", loader))
loader.exec_module(dj)

REQ, REQ2 = "0f8fad5b-d9cb-469f-a165-70867728950e", "1b4e28ba-2fa1-41d2-883f-0016d3cca427"
DEV, DEV2, DEV3 = "ab" * 32, "cd" * 32, "ef" * 32


class FakeGateway:
    def __init__(self, node_after=0):
        self.calls, self.node_after = [], node_after
        self.pending = [
            {"requestId": REQ, "deviceId": DEV, "publicKey": "k", "displayName": "Mac", "platform": "macos",
             "roles": ["node"], "ts": 5},
            {"requestId": REQ2, "deviceId": DEV2, "publicKey": "k", "displayName": "Old phone", "role": "node", "ts": 6},
            {"requestId": "2c1b3a4d-1111-4222-8333-444455556666", "deviceId": DEV3, "publicKey": "k",
             "displayName": "Browser", "roles": ["operator"], "ts": 7},
        ]
        self.paired = [{"deviceId": DEV3, "displayName": "PC", "roles": ["node"],
                        "tokens": [{"token": "SECRET", "role": "node", "lastUsedAtMs": 9}]}]

    def __call__(self, method, params=None):
        self.calls.append((method, params))
        if method == "device.pair.list":
            return {"pending": self.pending, "paired": self.paired}
        if method == "device.pair.reject":
            self.pending = [p for p in self.pending if p["requestId"] != params["requestId"]]
        if method == "node.pair.list":
            self.node_after -= 1
            return {"pending": [{"requestId": "n-1", "nodeId": DEV}] if self.node_after < 0 else [], "paired": []}
        if method == "node.list":
            return {"nodes": [{"nodeId": DEV3, "connected": True}]}
        return {}


class DeviceJobs(unittest.TestCase):
    def test_list_refuses_refused_computers_first_and_cuts_tokens(self):
        gw = FakeGateway()
        out = dj.run("list", "", [DEV2], gw)
        self.assertIn(("device.pair.reject", {"requestId": REQ2}), gw.calls)
        self.assertEqual([r["id"] for r in out["requests"]], [REQ])  # node requests only
        self.assertEqual(out["devices"], [{"id": DEV3, "name": "PC", "platform": "", "roles": ["node"],
                                           "connected": True, "last_seen": 9}])
        self.assertNotIn("SECRET", repr(out))

    def test_approve_approves_the_device_then_its_node_request(self):
        gw = FakeGateway(node_after=1)
        out = dj.run("approve", REQ, [], gw, wait=lambda s: None)
        self.assertEqual(out["result"], "ok")
        names = [c for c in gw.calls if c[0] in ("device.pair.approve", "node.pair.approve")]
        self.assertEqual(names, [("device.pair.approve", {"requestId": REQ}), ("node.pair.approve", {"requestId": "n-1"})])

    def test_approve_of_a_gone_or_refused_request_approves_nothing(self):
        for target, refused, result in (("2c1b3a4d-0000-4222-8333-444455556666", [], "gone"), (REQ, [DEV], "refused")):
            gw = FakeGateway()
            self.assertEqual(dj.run("approve", target, refused, gw, wait=lambda s: None)["result"], result)
            self.assertFalse([c for c in gw.calls if c[0] == "device.pair.approve"])

    def test_remove_and_reject_use_the_stock_calls(self):
        gw = FakeGateway()
        dj.run("remove", DEV3, [], gw)
        self.assertIn(("device.pair.remove", {"deviceId": DEV3}), gw.calls)
        gw = FakeGateway()
        dj.run("reject", REQ, [], gw)
        self.assertIn(("device.pair.reject", {"requestId": REQ}), gw.calls)

    def test_arguments_are_checked(self):
        for argv in (["approve", "x"], ["remove", REQ], ["list", REQ], ["list", "--refused", "nothex"], []):
            with self.assertRaises(SystemExit, msg=argv):
                dj.parse(argv)
        self.assertEqual(dj.parse(["approve", REQ, "--refused", DEV]), ("approve", REQ, [DEV]))


if __name__ == "__main__":
    unittest.main()
