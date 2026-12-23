"""Verify five rendered contexts with no builder, registry or network access."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cloud_images as images
import cloud_jobs
import cloud_network


class Context(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.mapping = root / "mapping"
        self.out = root / "contexts"
        clients = {k: "A"*17 + "-" + str(i)*17 for i, k in enumerate(cloud_jobs.LANES)}
        data = dict(project="arcforge-runner-2059", tag=cloud_network.TAG, scope="auth_keys",
                    issuer="https://accounts.google.com", client=clients)
        self.mapping.write_text(json.dumps(data))
        self.args = [self.out, self.mapping, images.UBUNTU, images.TAILSCALE,
                     images.SNAPSHOT, sha256(self.mapping.read_bytes()).hexdigest()]

    def test_imports(self):
        images.render(*self.args)
        pins = {k: f"sha256:{i:064x}" for i, k in enumerate(cloud_jobs.LANES, 1)}
        self.assertEqual(len(list(self.out.iterdir())), 5)
        for lane, (_, job) in cloud_jobs.requests(pins).items():
            directory = self.out / ("writer-" + lane)
            modules = {p.stem for p in (directory / "modules").glob("*.py")}
            self.assertIn("cloud_release", modules)
            self.assertTrue({"dispatch_channel", "dispatch_jwks", "dispatch_launch"}.isdisjoint(modules))
            spec = (directory / "Dockerfile").read_text()
            args = json.loads(spec.split("ENTRYPOINT ")[1])
            self.assertEqual(args, job["template"]["template"]["containers"][0]["command"])
            self.assertEqual((directory / "native").exists(), lane == "requester")
            self.assertEqual(spec.count("@sha256:"), 2)
            self.assertEqual((directory / "entry.py").read_bytes(), (images.ROOT / "cloud_entry.py").read_bytes())
            subprocess.run([sys.executable, "-I", "-B", "-c", """
import runpy, sys
from pathlib import Path
sys.path.insert(0, str(Path("modules").resolve()))
import first_install, install_service
assert len(first_install.policies()) == 2 and install_service.release_digest() == sys.argv[1]
entry = runpy.run_path("entry.py")
assert entry["DISPATCH_KEY"] is None and not entry["writer_release"].RELEASES
if Path("native").exists():
    native = runpy.run_path("native")
    assert all(callable(native[k]) for k in ("encode", "exact_json", "wait_for_approval"))
""", images.release_digest()], cwd=directory, check=True, timeout=10)

    def test_invalid_pin(self):
        self.args[2] = "latest"
        with self.assertRaises(RuntimeError):
            images.render(*self.args)
        self.assertFalse(self.out.exists())

    def test_mismatched_mapping(self):
        self.mapping.write_text("{}")
        with self.assertRaises(RuntimeError):
            images.render(*self.args)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
