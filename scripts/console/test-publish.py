"""Exercise Console traffic decisions offline. Provider acceptance needs a live receipt."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy
import unittest
from unittest.mock import patch

publish = runpy.run_path(str(Path(__file__).with_name("publish.py")))
old, new = ("11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222")


def deployment(version, receipt):
    return {"deployments": [{"id": receipt, "versions": [{"version_id": version, "percentage": 100}]}]}


class Traffic(unittest.TestCase):
    def setUp(self):
        self.promote = publish["promote"]
        self.requests = []
        self.responses = []
        self.enterContext(patch.dict(os.environ, CLOUDFLARE_ACCOUNT_ID="a"*32, CLOUDFLARE_API_TOKEN="fixture"))
        self.enterContext(patch.dict(self.promote.__globals__, urlopen=self.respond))
        self.enterContext(patch("time.sleep"))

    def respond(self, request, timeout):
        from io import BytesIO
        self.requests.append(request)
        self.assertTrue(request.full_url.endswith("/workers/scripts/arcforge-console/deployments"))
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return BytesIO(json.dumps({"success": True, "result": result}).encode())

    def test_same_version_redeployed_by_another_writer_blocks_the_write(self):
        self.responses = [deployment(old, "other")]
        with self.assertRaises(SystemExit):
            self.promote(new, (old, "initial"))
        self.assertEqual([r.get_method() for r in self.requests], ["GET"])

    def test_lost_response_only_repeats_reads(self):
        initial = deployment(old, "initial")
        self.responses = [initial, TimeoutError(), initial, deployment(new, "live")]
        self.assertEqual(self.promote(new, (old, "initial")), (new, "live"))
        self.assertEqual([r.get_method() for r in self.requests], ["GET", "POST", "GET", "GET"])
        self.assertEqual(json.loads(self.requests[1].data), {
            "strategy": "percentage", "versions": [{"version_id": new, "percentage": 100}]})

    def test_no_evidence_of_promotion_stops_without_another_write(self):
        initial = deployment(old, "initial")
        self.responses = [initial, TimeoutError()] + [initial] * 50
        with self.assertRaises(SystemExit):
            self.promote(new, (old, "initial"))
        self.assertEqual(sum(r.get_method() == "POST" for r in self.requests), 1)


class Release(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        bundle = root / "tofu/console/bundle"
        (bundle / "dist/assets").mkdir(parents=True)
        (bundle / "dist-worker").mkdir()
        (bundle / "dist-worker/index.js").write_bytes(b"worker")
        (bundle / "dist/index.html").write_bytes(b'<script src="/assets/index-new.js"></script>')
        (bundle / "dist/assets/index-new.js").write_bytes(b"approved")
        self.enterContext(patch.dict(os.environ, RUNNER_TEMP=str(root), PREVIOUS_VERSION=old))
        self.main = publish["main"]
        self.writes = []
        self.live = (old, "initial")
        self.connections = {old: {"db": "original"}, new: {"db": "original"}}
        self.enterContext(patch.dict(self.main.__globals__, current=lambda: self.live,
                                     upload=lambda *args: new, bindings=self.connections.__getitem__,
                                     public_file=self.read_site, promote=self.move))
        self.enterContext(patch("time.sleep"))

    def read_site(self, path):
        if path == "buy":
            return b'src="/assets/index-new.js"' if self.live[0] == new else b'src="/assets/index-old.js"'
        return {"assets/index-old.js": b"healthy", "assets/index-new.js": b"wrong bytes"}[path]

    def move(self, version, expected):
        self.assertEqual(expected, self.live)
        self.writes.append(version)
        self.live = (version, str(len(self.writes)))
        return self.live

    def test_changed_database_stops_before_traffic(self):
        self.connections[new]["db"] = "different"
        with self.assertRaisesRegex(SystemExit, "Connection mismatch"):
            self.main()
        self.assertEqual(self.writes, [])

    def test_wrong_public_bytes_restore_prior_version_and_fail_release(self):
        with self.assertRaisesRegex(SystemExit, "Rolled back"):
            self.main()
        self.assertEqual(self.writes, [new, old])


if __name__ == "__main__":
    unittest.main()
