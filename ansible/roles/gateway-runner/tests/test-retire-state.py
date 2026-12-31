#!/usr/bin/env python3
"""Run the installed sandbox script with a fake OpenTofu boundary.

No credentials, systemd, provider or remote backend. Assert exact read commands,
unchanged fixture state and secret-free success/failure output.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

FILES = Path(__file__).resolve().parent.parent / "files"
SECRET = "synthetic-secret-must-not-leave-sandbox"


class RetireStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.top = Path(self.temp.name)
        self.state = self.top / "saved.json"
        self.log = self.top / "commands.jsonl"
        self.cred = self.top / "creds"
        self.cred.mkdir()
        (self.cred / "provider").write_text("AWS_ACCESS_KEY_ID=fixture-id\nAWS_SECRET_ACCESS_KEY=" + SECRET + "\n")
        (self.cred / "state-passphrase").write_text(SECRET)
        self.state.write_text(json.dumps({"version": 4, "serial": 19, "resources": [], "outputs": {"secret": SECRET}}))
        self.bin = self.top / "bin"
        self.bin.mkdir()
        self.fail = ""
        self.payload = io.BytesIO()
        with tarfile.open(fileobj=self.payload, mode="w") as tar:
            info = tarfile.TarInfo("tofu/retire/versions.tf")
            body = b"# synthetic backend fixture"
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
            info.name = "tofu/console/versions.tf"
            tar.addfile(info, io.BytesIO(body))

    def test_console_plan_scope(self):
        source = (FILES / "platform-tofu").read_text()
        plan = source.split("\nplan() {", 1)[1].split("\n}", 1)[0]
        script = """set -eu
die() { exit 1; }
usage() { exit 2; }
stack_name() { echo console; }
role_shared() { :; }
state_passphrase() { :; }
credentials() { echo "$@"; }
sandbox() { echo "$1 $2 $3"; }
tmp=/private
plan() {""" + plan + "\n}\nplan tofu/console --console-baseline"
        settings = self.top / "runner.json"
        env = dict(CONFIG=str(self.top), LOCK_DIR=str(self.top))
        settings.write_text(json.dumps({"repo": "o/code", "data_repo": "o/private"}))
        result = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                                env=dict(env, SUDO_USER="samuel", workspace=""))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        settings.write_text(json.dumps({"repo": "o/code"}))
        for user, workspace, accepted in (("samuel", "", True), ("other", "", False), ("samuel", "box", False)):
            result = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                                    env=dict(env, SUDO_USER=user, workspace=workspace))
            self.assertEqual(result.returncode == 0, accepted, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [
                "plan console /private/provider.env backend-only", "console-baseline tofu/console console"
            ] if accepted else [])

    def test_console_baseline(self):
        args = ["console-baseline", "tofu/console"]
        worker = dict(account_id='fdc03af65091401927c0557d895df743', script_name="arcforge-console", bindings=[SECRET],
                      content_sha256="a"*64, assets=dict(asset_manifest_sha256="b"*64))
        instance = dict(index_key="console", attributes=worker)
        resource = dict(mode="managed", name="console", type="cloudflare_workers_script", instances=[instance])
        self.state.write_text(json.dumps(dict(version=4, serial=12, resources=[resource])))
        result = self.run_worker(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(serial=12, worker="a"*64, assets="b"*64))
        for wrong in (args + ["extra"], ["console-baseline", "tofu/retire"]):
            self.assertEqual(self.run_worker(wrong).returncode, 2)
        worker["content_sha256"] = SECRET
        self.state.write_text(json.dumps(dict(version=4, serial=12, resources=[resource])))
        self.assertNotEqual(self.run_worker(args).returncode, 0)

    def run_worker(self, args=None):
        fake = self.bin / "tofu"
        fake.write_text("#!/usr/bin/python3\n" +
            "import json,sys\nfrom pathlib import Path\n" +
            "args=sys.argv[1:]\n" +
            "with open(" + repr(str(self.log)) + ", 'a') as f:f.write(json.dumps(args)+'\\n')\n" +
            "if args[0]==" + repr(self.fail) + ":print(" + repr(SECRET) + ",file=sys.stderr);sys.exit(1)\n" +
            "if args==['state','pull']:print(Path(" + repr(str(self.state)) + ").read_text())\n" +
            "elif args!=['init','-input=false','-lockfile=readonly','-no-color']:sys.exit(9)\n")
        fake.chmod(0o755)
        body = (FILES / "platform-tofu-sandbox").read_text()
        body = body.replace("export PATH=/opt/platform-tools/bin:/usr/bin:/bin", "export PATH=" + str(self.bin) + ":/usr/bin:/bin")
        body = body.replace("/tmp/plan.XXXXXX", str(self.top / "plan.XXXXXX"))
        body = body.replace("/tmp/home.XXXXXX", str(self.top / "home.XXXXXX"))
        worker = self.top / "sandbox"
        worker.write_text(body)
        before = hashlib.sha256(self.state.read_bytes()).hexdigest()
        result = subprocess.run(["bash", str(worker), *(args or ["retire-state", "tofu/retire"])],
            input=self.payload.getvalue(), capture_output=True,
            env={"PATH": "/usr/bin:/bin", "CREDENTIALS_DIRECTORY": str(self.cred)})
        self.assertEqual(before, hashlib.sha256(self.state.read_bytes()).hexdigest())
        self.assertNotIn(SECRET.encode(), result.stdout + result.stderr)
        return result

    def test_absence_reads_saved_state_only(self):
        r = self.run_worker()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {"state_serial": 19, "entries": []})
        self.assertEqual([json.loads(x) for x in self.log.read_text().splitlines()],
            [["init", "-input=false", "-lockfile=readonly", "-no-color"], ["state", "pull"]])

    def test_root_owner_filters_provider_keys_before_any_provider_token_mint(self):
        secrets = self.top / "secrets/plan"
        secrets.mkdir(parents=True)
        (secrets / "retire.env").write_text("AWS_ACCESS_KEY_ID=fixture-id\nAWS_SECRET_ACCESS_KEY=" + SECRET + "\nGITHUB_APP_PERMISSIONS=administration=write\nCLOUDFLARE_API_TOKEN=" + SECRET + "\nTF_VAR_linode_retire_token=" + SECRET + "\n")
        text = (FILES / "platform-tofu").read_text()
        function = text[text.index("credentials() {"):text.index("stack_name() {")]
        output = self.top / "filtered.env"
        script = 'set -euo pipefail\nSECRETS=' + str(secrets.parent) + '\nCONFIG=' + str(self.top / "absent") + '\nLIBEXEC=/nonexistent\nALLOWED=".*"\n' + function + '\ncredentials plan retire ' + str(output) + ' backend-only\n'
        r = subprocess.run(["bash", "-c", script], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(output.read_text(), "AWS_ACCESS_KEY_ID=fixture-id\nAWS_SECRET_ACCESS_KEY=" + SECRET + "\n")
        self.assertNotIn(SECRET.encode(), r.stdout + r.stderr)

    def test_all_families_and_unexpected_index_are_reported_without_attributes(self):
        data = json.loads(self.state.read_text())
        for name, identity, index in (("golden", "108467671", "108467671"), ("postgres", "105170134", None),
                                      ("unknown", "999", SECRET)):
            data["resources"].append({"mode": "managed", "type": "linode_instance", "name": name,
                "instances": [{"index_key": index, "attributes": {"id": identity, "root_pass": SECRET, "label": SECRET}}]})
        data["resources"].append({"mode": "managed", "type": "b2_bucket", "name": "hub", "instances": [{"attributes": {"id": SECRET}}]})
        self.state.write_text(json.dumps(data))
        r = self.run_worker()
        self.assertEqual(r.returncode, 0, r.stderr)
        entries = json.loads(r.stdout)["entries"]
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[-1], {"resource": "linode_instance.unknown", "id": "999", "module_present": False, "deposed": False, "unsupported_index": True})

    def test_failure_output_never_leaks_init_or_pull_errors(self):
        for fail in ("init", "state"):
            with self.subTest(fail=fail):
                self.fail = fail
                r = self.run_worker()
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(r.stdout, b"")

    def test_malformed_state_or_secret_identity_refuses_without_partial_receipt(self):
        for data in ({"version": 4, "serial": 19}, {"version": 4, "serial": 19, "resources": [
            {"mode": "managed", "type": "linode_instance", "name": "unknown", "instances": [
                {"attributes": {"id": "123"}}, {"attributes": {"id": SECRET}}]}]}):
            with self.subTest(data=data):
                self.state.write_text(json.dumps(data))
                r = self.run_worker()
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(r.stdout, b"")

    def test_other_stack_workspace_or_flags_refuse_before_tofu(self):
        for args in (["retire-state", "tofu/customers"], ["retire-state", "tofu/retire", "box-c235hc"],
                     ["retire-state", "tofu/retire", "", "-refresh"]):
            with self.subTest(args=args):
                r = self.run_worker(args)
                self.assertNotEqual(r.returncode, 0)
                self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
