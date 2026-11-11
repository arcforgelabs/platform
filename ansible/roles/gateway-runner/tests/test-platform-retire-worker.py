#!/usr/bin/env python3
"""Offline tests for platform-retire-worker (#1047). No credentials, sudo or provider.

Only the installed-path and external boundaries (mint-token, the Cloudflare
read, platform-tofu) are replaced. Gate: the plan checks stop any change but
the two imports and the two single deletes, and apply/retire.env is put back.
"""
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parent.parent / "files"
SHA = "c" * 40
DOMAIN = "1" * 32
ZONE = "2" * 32


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


rw = load("retire_worker", FILES / "platform-retire-worker")


def change(address, actions, importing=False):
    body = {"actions": actions}
    if importing:
        body["importing"] = {"id": "x"}
    return {"address": address, "change": body}


HOOKS_DOMAIN = f'cloudflare_workers_custom_domain.hooks["{DOMAIN}"]'
HOOKS_SCRIPT = 'cloudflare_workers_script.hooks["arcforge-sentry-clickup"]'
GOOD_IMPORT = {"resource_changes": [change(HOOKS_DOMAIN, ["no-op"], True), change(HOOKS_SCRIPT, ["no-op"], True)]}


class PlanChecks(unittest.TestCase):
    def test_import_plan_takes_exactly_the_two_imports(self):
        rw.check_import_plan(GOOD_IMPORT, {HOOKS_DOMAIN, HOOKS_SCRIPT})
        with_forget = {"resource_changes": GOOD_IMPORT["resource_changes"] + [change("b2_bucket.hub", ["forget"])]}
        rw.check_import_plan(with_forget, {HOOKS_DOMAIN, HOOKS_SCRIPT})

    def test_import_plan_refuses_any_other_change(self):
        bad = [
            GOOD_IMPORT["resource_changes"][:1],
            GOOD_IMPORT["resource_changes"] + [change('linode_instance.postgres["9"]', ["delete"])],
            GOOD_IMPORT["resource_changes"] + [change("cloudflare_workers_script.xero_connect[\"arcforge-xero-connect\"]", ["no-op"], True)],
            [change(HOOKS_DOMAIN, ["update"], True), change(HOOKS_SCRIPT, ["no-op"], True)],
            GOOD_IMPORT["resource_changes"] + [change("linode_instance.golden[\"1\"]", ["forget"])],
            GOOD_IMPORT["resource_changes"] + [change("b2_bucket.hub", ["delete"])],
        ]
        for rows in bad:
            with self.subTest(rows=rows), self.assertRaises(rw.Refused):
                rw.check_import_plan({"resource_changes": rows}, {HOOKS_DOMAIN, HOOKS_SCRIPT})

    def test_delete_plan_is_exactly_one_delete(self):
        rw.check_delete_plan({"resource_changes": [change(HOOKS_DOMAIN, ["delete"]), change(HOOKS_SCRIPT, ["no-op"])]}, HOOKS_DOMAIN)
        for rows in ([], [change(HOOKS_SCRIPT, ["delete"])],
                     [change(HOOKS_DOMAIN, ["delete"]), change(HOOKS_SCRIPT, ["delete"])],
                     [change(HOOKS_DOMAIN, ["delete", "create"])]):
            with self.subTest(rows=rows), self.assertRaises(rw.Refused):
                rw.check_delete_plan({"resource_changes": rows}, HOOKS_DOMAIN)

    def test_arguments_are_fixed(self):
        for argv in ([], ["hooks"], ["other", SHA], ["hooks", "main"], ["hooks", SHA[:-1]],
                     ["hooks", SHA.upper()], ["hooks", SHA, "--target=x"], ["tofu/retire", SHA]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit):
                rw.main(argv)


class FindDomain(unittest.TestCase):
    def lookup(self, rows):
        body = json.dumps({"result": rows}).encode()

        class Reply:
            def __enter__(self):
                return io.BytesIO(body)

            def __exit__(self, *exc):
                return False
        with patch.object(rw.urllib.request, "urlopen", return_value=Reply()):
            return rw.find_domain("synthetic", rw.TARGETS["hooks"])

    def row(self, **over):
        return {"id": "a" * 40, "zone_id": ZONE, "hostname": "hooks.arcforge.au",
                "service": "arcforge-sentry-clickup", **over}

    def test_live_domain_ids_need_not_be_32_hex(self):
        for domain in ("a" * 40, "0123456789abcdef0123456789abcdef", "AbC-0123456789abcdef"):
            with self.subTest(domain=domain):
                self.assertEqual(self.lookup([self.row(id=domain)]), (domain, ZONE))

    def test_unsafe_ids_are_refused_by_field_without_the_value(self):
        for over, field in (({"id": 'x"]-0123456789abcd'}, "custom domain id"), ({"id": "short"}, "custom domain id"),
                            ({"id": None}, "custom domain id"), ({"zone_id": "AB" * 16}, "zone id"),
                            ({"zone_id": "2" * 31}, "zone id")):
            with self.subTest(over=over), self.assertRaises(rw.Refused) as caught:
                self.lookup([self.row(**over)])
            self.assertIn(field, str(caught.exception))
            for value in over.values():
                if value:
                    self.assertNotIn(value, str(caught.exception))

    def test_needs_exactly_one_matching_row(self):
        for rows in ([], [self.row(), self.row()], [self.row(service="other")]):
            with self.subTest(rows=rows), self.assertRaises(rw.Refused):
                self.lookup(rows)


class Run(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.mkdir(os.path.join(self.root, "apply"), 0o700)
        self.env = os.path.join(self.root, "apply", "retire.env")
        with open(self.env, "w") as f:
            f.write("OLD=kept\n")
        rw.RS = types.SimpleNamespace(PATH="/usr/bin:/bin")
        self.patches = [patch.object(rw, "ENV", self.env)]
        for p in self.patches:
            p.start()
        self.calls = []
        self.mints = []

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def fake_mint(self, argv, **kwargs):
        path = argv[argv.index("--env-file") + 1]
        with open(path, "w") as f:
            n = len(self.mints)
            fields = argv[argv.index("--fields") + 1].split(",")
            if "cf" in fields:
                f.write(f"CLOUDFLARE_API_TOKEN=cf-synthetic-{n}\n")
            if "s3" in fields:
                f.write(f"AWS_ACCESS_KEY_ID=id-{n}\nAWS_SECRET_ACCESS_KEY=secret-{n}\n")
        self.mints.append(argv)
        return subprocess.CompletedProcess(argv, 0)

    def fake_tofu(self, import_plan, delete_plans):
        def tofu(dest, *args, out=None):
            self.calls.append(args[0] if args[0] != "plan" else ("plan-destroy" if "-destroy" in args else "plan"))
            if args[0] == "plan":
                with open(self.env) as f:
                    self.seen_env = f.read()
            if args[0] == "show":
                plan = import_plan if args[2] == "import.tfplan" else delete_plans.pop(0)
                return types.SimpleNamespace(stdout=json.dumps(plan))
            return types.SimpleNamespace(stdout="")
        return tofu

    def test_good_run_imports_then_deletes_domain_then_worker_and_restores_env(self):
        deletes = [{"resource_changes": [change(HOOKS_DOMAIN, ["delete"])]},
                   {"resource_changes": [change(HOOKS_SCRIPT, ["delete"])]}]
        with patch.object(rw.subprocess, "run", side_effect=self.fake_mint), \
             patch.object(rw, "find_domain", return_value=(DOMAIN, ZONE)), \
             patch.object(rw, "tofu", side_effect=self.fake_tofu(GOOD_IMPORT, deletes)):
            self.assertEqual(rw.run("hooks", SHA, self.root), 0)
        self.assertEqual(self.calls, ["init", "plan", "show", "apply", "plan-destroy", "show", "apply", "plan-destroy", "show", "apply"])
        self.assertIn(f"TF_VAR_hooks_custom_domain_id={DOMAIN}\n", self.seen_env)
        self.assertIn(f"TF_VAR_hooks_zone_id={ZONE}\n", self.seen_env)
        self.assertNotIn("OLD=kept", self.seen_env)
        self.assertNotIn("xero_connect", self.seen_env)
        with open(self.env) as f:
            self.assertEqual(f.read(), "OLD=kept\n")
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.env))), ["retire.env"])
        state, read, write = self.mints
        # The state key is its own R2-only token (the S3 endpoint refused a mixed one).
        self.assertEqual(state[state.index("--fields") + 1], "s3")
        self.assertEqual(state[state.index("--ttl") + 1], "1d")
        self.assertEqual(state[state.index("--bucket") + 1], "arcforge-platform-tfstate-retire")
        self.assertEqual([state[i + 1] for i, a in enumerate(state) if a == "--perm"],
                         ["Workers R2 Storage Bucket Item Write"])
        self.assertNotIn("--zone", state)
        self.assertIn("AWS_ACCESS_KEY_ID=id-0\nAWS_SECRET_ACCESS_KEY=secret-0\n", self.seen_env)
        self.assertIn("CLOUDFLARE_API_TOKEN=cf-synthetic-2\n", self.seen_env)
        self.assertEqual(read[read.index("--fields") + 1], "cf")
        self.assertEqual(read[read.index("--ttl") + 1], "1h")
        self.assertEqual([read[i + 1] for i, a in enumerate(read) if a == "--perm"], ["Workers Scripts Read"])
        self.assertEqual(write[write.index("--ttl") + 1], "1d")
        self.assertEqual(write[write.index("--fields") + 1], "cf")
        self.assertEqual(write[write.index("--zone") + 1], ZONE)
        self.assertNotIn("--bucket", write)
        self.assertEqual([write[i + 1] for i, a in enumerate(write) if a == "--perm"],
                         ["Workers Scripts Write", "Workers Routes Write"])
        for argv in self.mints:
            self.assertIn("--job-approval", argv)
            self.assertEqual(argv[argv.index("--allow-ip") + 1], "194.195.127.214/32")

    def test_bad_import_plan_never_applies_and_restores_env(self):
        bad = {"resource_changes": GOOD_IMPORT["resource_changes"] + [change('linode_instance.postgres["9"]', ["delete"])]}
        with patch.object(rw.subprocess, "run", side_effect=self.fake_mint), \
             patch.object(rw, "find_domain", return_value=(DOMAIN, ZONE)), \
             patch.object(rw, "tofu", side_effect=self.fake_tofu(bad, [])):
            with self.assertRaises(rw.Refused):
                rw.run("hooks", SHA, self.root)
        self.assertNotIn("apply", self.calls)
        with open(self.env) as f:
            self.assertEqual(f.read(), "OLD=kept\n")
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.env))), ["retire.env"])

    def test_env_write_failure_puts_the_old_file_back(self):
        with patch.object(rw.subprocess, "run", side_effect=self.fake_mint), \
             patch.object(rw, "find_domain", return_value=(DOMAIN, ZONE)), \
             patch.object(rw, "write_env", side_effect=OSError("disk")), \
             patch.object(rw, "tofu") as tofu:
            with self.assertRaises(OSError):
                rw.run("hooks", SHA, self.root)
        tofu.assert_not_called()
        with open(self.env) as f:
            self.assertEqual(f.read(), "OLD=kept\n")
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.env))), ["retire.env"])

    def test_lookup_failure_writes_nothing(self):
        with patch.object(rw.subprocess, "run", side_effect=self.fake_mint), \
             patch.object(rw, "find_domain", side_effect=rw.Refused("none")), \
             patch.object(rw, "tofu") as tofu:
            with self.assertRaises(rw.Refused):
                rw.run("connect", SHA, self.root)
        tofu.assert_not_called()
        self.assertEqual(len(self.mints), 2)  # state and read keys; no write key without the lookup
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.env))), ["retire.env"])


if __name__ == "__main__":
    unittest.main()
