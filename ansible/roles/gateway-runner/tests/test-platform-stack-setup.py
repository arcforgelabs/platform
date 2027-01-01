#!/usr/bin/python3 -I
"""Offline tests for platform-stack-setup (#1196). No credentials, sudo or provider.

Gate: the job takes one fixed mode, one stack name of its own table and one
full main SHA, runs only as root, and takes its locks and resolves the commit
on main before its dispatch. The state key is made once. The key job mints
exactly the scopes of the table, only for a missing file, and never adds to a
file. Only the process boundary (subprocess) is replaced.
"""
import contextlib
from datetime import datetime, timezone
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

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("stack_setup", str(FILES / "platform-stack-setup"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
RESERVATION = b"retire-read-key reserved; reconcile before any new attempt\n"
SHA = "b" * 40
STACK = "clawrouter-access"
CIPHER = b'passphrase: ENC[AES256_GCM,synthetic]\nsops:\n    mac: ENC[AES256_GCM,synthetic]\n'


class Inputs(unittest.TestCase):
    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["state-key"], ["state-key", STACK], ["state-key", STACK, "main"], ["state-key", STACK, SHA[:-1]],
                         ["state-key", STACK, "B" * 40], ["state-key", STACK, SHA + "\n"], ["state-key", STACK, SHA, "x"],
                         ["state-key", "tofu/" + STACK, SHA], ["state-key", "stripe", SHA], ["state-key", "../" + STACK, SHA],
                         ["keys", "bootstrap", SHA], ["keys", STACK, SHA, "--any-ip"], ["mint", STACK, SHA],
                         ["state-key", "retire", SHA], ["keys", "retire", SHA],
                         ["retire-read-key", STACK, SHA], ["retire-read-key", "tofu/retire", SHA],
                         ["retire-read-key", "retire", "main"], ["retire-read-key", "retire", SHA[:-1]],
                         ["retire-read-key", "retire", "B" * 40], ["retire-read-key", "retire", SHA + "\n"],
                         ["retire-read-key", "retire", SHA, "--ttl=90d"],
                         ["apply", STACK, SHA], [STACK, "keys", SHA]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["keys", STACK, SHA])
            self.assertEqual(set(m.RETIRE_MODES), {"retire-read-key", "retire-read-key-resend"})
            for mode in m.RETIRE_MODES:
                for argv in ([mode], [mode, "retire"], [mode, STACK, SHA], [mode, "tofu/retire", SHA],
                             [mode, "../retire", SHA], [mode, "retire", "main"], [mode, "retire", SHA[:-1]],
                             [mode, "retire", "B" * 40], [mode, "retire", SHA + "\n"],
                             [mode, "retire", SHA, "--ttl=90d"]):
                    with self.subTest(argv=argv), self.assertRaises(SystemExit):
                        m.main(argv)
                with self.subTest(mode=mode), patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                    m.main([mode, "retire", SHA])
            load.assert_not_called()

    def test_locks_and_main_ancestry_precede_the_fixed_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen, ran = [], []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            rs.load = lambda name, path: tt if name == "platform_github_token" else ps
            rs.resolve = lambda github, repo, token, ref: ref
            rs.unpack = lambda stream, dest, tops: Path(dest, "SOURCE").write_text(tops[0])
            rs.installed_source = lambda: types.SimpleNamespace(checkout=lambda sha, dest: rs.unpack(None, dest, ("arcforgelabs-platform-" + sha, "arcforgelabs-platform-" + sha[:7])))
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory

            def run(mode, stack, dest):
                self.assertEqual(seen, [("stack-setup", False), ("gateway-role", True)])
                self.assertIn("arcforgelabs-platform-" + SHA, Path(dest, "SOURCE").read_text())
                ran.append((mode, stack))
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), \
                 patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), \
                 patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), \
                 patch.object(m, "run", side_effect=run), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(m.main(["keys", STACK, SHA]), 0)
            self.assertEqual(ran, [("keys", STACK)])
            self.assertNotIn("private-token", err.getvalue())

    def test_retirement_main_checks_locks_repository_and_both_source_owners_before_mint(self):
        # Real main -> run -> retirement owner; only installed-owner/source I/O is synthetic.
        for mode in m.RETIRE_MODES:
            for case in ("equal", "repository", "self", "mint", "main"):
                with self.subTest(mode=mode, case=case), tempfile.TemporaryDirectory() as work:
                    root = Path(work)
                    if mode == "retire-read-key-resend":
                        (root / "job").mkdir(mode=0o700)
                        m.exclusive(root / "job/retire-read-key.attempt", RESERVATION)
                    (root / "plan").mkdir(mode=0o700)
                    config = root / "config.json"
                    config.write_text(json.dumps({"repo": "other/platform" if case == "repository" else "arcforgelabs/platform"}))
                    installed_mint = root / "mint-token"
                    installed_mint.write_bytes(b"synthetic installed mint owner")
                    seen = []
                    rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
                    rs.host_lock = lambda name, shared=False: seen.append((name, shared))
                    locks = [("stack-setup", False), ("retire", False), ("gateway-role", True)]

                    def token(permissions):
                        self.assertEqual(seen, locks)
                        self.assertEqual(permissions, {"contents": "read"})
                        return "synthetic-token"

                    def resolve(github, repo, credential, ref, *, trains):
                        self.assertEqual(seen, locks)
                        self.assertEqual((repo, credential, ref, trains), ("arcforgelabs/platform", "synthetic-token", SHA, False))
                        if case == "main":
                            raise m.Refused("not on main")
                        return SHA

                    def unpack(stream, dest, tops):
                        self.assertEqual(tops, ("arcforgelabs-platform-" + SHA, "arcforgelabs-platform-" + SHA[:7]))
                        for path, data in (("ansible/roles/gateway-runner/files/platform-stack-setup",
                                            b"different" if case == "self" else Path(m.__file__).read_bytes()),
                                           ("scripts/cloudflare/mint-token", b"different" if case == "mint" else installed_mint.read_bytes())):
                            selected = Path(dest) / path
                            selected.parent.mkdir(parents=True, exist_ok=True)
                            selected.write_bytes(data)

                    tt = types.SimpleNamespace(installation_token=token, github=object())
                    ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
                    rs.load = lambda name, path: tt if name == "platform_github_token" else ps
                    rs.resolve, rs.unpack = resolve, unpack
                    rs.installed_source = lambda: types.SimpleNamespace(checkout=lambda sha, dest: rs.unpack(None, dest, ("arcforgelabs-platform-" + sha, "arcforgelabs-platform-" + sha[:7])))
                    fake_loader = types.SimpleNamespace(name="retire_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
                    fake_spec = importlib.util.spec_from_loader("retire_owner", loader=None)
                    temporary_directory = tempfile.TemporaryDirectory

                    def popen(*args, **kwargs):
                        self.assertEqual(seen, locks)
                        self.assertTrue((root / ("job/retire-read-key.resend-attempt" if mode.endswith("-resend") else "job/retire-read-key.attempt")).is_file())
                        raise OSError("synthetic process boundary")

                    real_uid = os.geteuid()
                    def euid():
                        return real_uid if len(seen) == len(locks) else 0
                    with patch.object(m.os, "geteuid", side_effect=euid), \
                         patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), \
                         patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), \
                         patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), \
                         patch.object(m, "SECRETS", root), patch.object(m, "JOB", root / "job"), \
                         patch.object(m, "MINT", str(installed_mint)), patch.object(m, "RS", None), \
                         patch.object(m.subprocess, "Popen", side_effect=popen) as child, contextlib.redirect_stderr(io.StringIO()):
                        # Only the root-only entry gate is synthetic; custody uses the real fixture UID.
                        if case == "equal":
                            with self.assertRaisesRegex(OSError, "synthetic process boundary"):
                                m.main([mode, "retire", SHA])
                        else:
                            with self.assertRaisesRegex(m.Refused, {"repository": "repository", "self": "key owner", "mint": "mint owner", "main": "not on main"}[case]):
                                m.main([mode, "retire", SHA])
                        self.assertEqual(child.call_count, int(case == "equal"))
                    self.assertEqual(seen, locks)
                    marker = root / ("job/retire-read-key.resend-attempt" if mode.endswith("-resend") else "job/retire-read-key.attempt")
                    self.assertEqual(marker.exists(), case == "equal")

    def test_the_table_holds_fixed_groups_and_the_register_row_exists(self):
        self.assertEqual(sorted(m.STACKS), sorted([STACK, "chatwoot-host", "clawrouter-router", "clawrouter-staging", "ci-runner",
                                                  "keycloak-rehearsal", "sure-host", "website"]))
        for stack, kinds in m.STACKS.items():
            self.assertLessEqual({"apply", "plan"}, set(kinds))
            self.assertLessEqual(set(kinds), {"apply", "plan", "zone", "github", "upload", "ttl"})
            if stack == "keycloak-rehearsal":
                self.assertEqual(kinds["ttl"], "2d")
            self.assertTrue(all(p.endswith(" Read") for p in kinds["plan"]))
            # The apply token holds the Write form of each plan group. Only
            # the login methods group may stay Read: a stack that looks up
            # "Arc Forge sign-in" must not get the right to change it.
            self.assertEqual(len(kinds["plan"]), len(kinds["apply"]))
            for read, apply in zip(kinds["plan"], kinds["apply"]):
                if apply == read:
                    self.assertEqual(read, "Access: Organizations, Identity Providers, and Groups Read")
                else:
                    self.assertEqual(apply, read[:-5] + " Write")
            self.assertTrue((FILES.parents[3] / "tofu" / stack).is_dir())
            register = (FILES.parents[3] / "docs/secrets/register.toml").read_text()
            self.assertIn(f'id = "{stack}-stack"', register)


    def test_staging_closed_tree_effect(self):
        import runpy
        effect = runpy.run_path(str(FILES / "platform-role-direct"))["stage_effect"]
        def identify(choices, plan):
            return effect(choices, plan, "a" * 64)
        closed = ["release", "withdraw"]
        worker = dict(address="cloudflare_workers_script.stage",
                      change=dict(actions=["update"], after=dict(content_sha256="a" * 64)))
        with self.assertRaises(ValueError):
            effect(["restore"], dict(resource_changes=[worker]), "b" * 64)
        self.assertEqual(identify(["restore"], dict(resource_changes=[worker])), "restore")
        domain = dict(address="cloudflare_workers_custom_domain.stage[0]", change=dict(actions=["delete"]))
        self.assertEqual(identify(closed, dict(resource_changes=[worker])), "release")
        self.assertEqual(identify(closed, dict(resource_changes=[domain])), "withdraw")
        for choices, rows in ((closed, []), (closed, [worker, domain]), (["release"], [domain]),
                              (["release", "restore"], [worker]), (["withdraw"], [worker])):
            with self.assertRaises(ValueError):
                identify(choices, dict(resource_changes=rows))
        for key in ("errored", "deferred_changes", "resource_drift", "output_changes"):
            with self.assertRaises(ValueError):
                identify(closed, dict(resource_changes=[worker], **{key: True}))

    def test_staging_saved_plan_rejects_production_or_mixed_changes(self):
        script = (FILES / "platform-tofu").read_text()
        start = script.index("check_clawrouter_staging_plan() {")
        guard = script[start:script.index("\napply() {", start)] + "check_clawrouter_staging_plan"
        def check(ok, rule=None, verdict="normal", **extra):
            result = subprocess.run(["bash", "-c", guard], input=json.dumps({"resource_changes": rows, **extra}),
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            if ok:
                self.assertEqual(result.stdout.strip(), verdict)
            if rule:
                self.assertEqual(result.stderr.strip(),
                                 f"platform-tofu: unexpected ClawRouter staging plan ({rule}); nothing applied")
        def resource(address, **attrs):
            attrs["account_id"] = "fdc03af65091401927c0557d895df743"
            return {"mode": "managed", "address": address, "change": {"actions": ["create"], "after": attrs}}
        rows = [
            resource("cloudflare_workers_kv_namespace.policy", title="clawrouter-staging-policy"),
            resource("cloudflare_queue.usage", queue_name="clawrouter-staging-usage"),
            resource("cloudflare_queue.failed", queue_name="clawrouter-staging-failed"),
            resource("cloudflare_queue_consumer.stage", script_name=m.STAGE, dead_letter_queue="clawrouter-staging-failed"),
            resource("cloudflare_workers_script_subdomain.stage", script_name=m.STAGE, enabled=False, previews_enabled=False),
            resource("cloudflare_workers_script.stage", script_name=m.STAGE, logpush=False, observability={"enabled": False}),
        ]
        rows[3]["change"]["after_unknown"] = {"queue_id": True}
        rows[-1]["change"]["after_unknown"] = {"bindings": True}
        check(True)
        rows[3]["change"]["after"]["queue_id"] = "live"
        check(False)
        del rows[3]["change"]["after"]["queue_id"]
        rows[-1]["change"]["after"]["script_name"] = "clawrouter"
        check(False)
        rows[-1]["change"]["after"]["script_name"] = m.STAGE
        rows.append(resource("cloudflare_workers_custom_domain.stage[0]", hostname="clawrouter-staging.arcforge.au", service=m.STAGE))
        check(False)
        for row in rows[:-1]:
            row["change"]["actions"] = ["no-op"]
        rows[0]["change"]["after"]["id"] = "test-kv"
        rows[1]["change"]["after"]["queue_id"] = rows[3]["change"]["after"]["queue_id"] = "test-queue"
        bindings = [{"name": k, "type": "durable_object_namespace"} for k in
                    ("ACCESS_CONTROL", "USAGE_LEDGER", "BUDGET_LEDGER", "GRANT_CREDENTIALS", "CONTENT_CLEANUP")]
        bindings.extend({"name": k, "type": "plain_text"} for k in
                        ("STAFF_KEY", "STAGE_RELEASE", "LARGE_HTTP_ENABLED", "LARGE_HTTP_INGRESS_ENABLED",
                         "CLAWROUTER_DEPLOY_ENV", "CLAWROUTER_CONTENT_RETENTION_DEFAULT"))
        bindings.extend([dict(name="USAGE_QUEUE", type="queue", queue_name="clawrouter-staging-usage"),
                         dict(name="POLICY_KV", type="kv_namespace", namespace_id="test-kv")])
        rows[5]["change"]["after"]["bindings"] = bindings
        check(True)
        domain = rows.pop()
        for row in rows:
            row["change"].pop("after_unknown", None)
            row["change"]["before"] = dict(row["change"]["after"])
        check(True)  # Closed hostname, six existing resources.
        from copy import deepcopy
        # Exercise both directions without authorising a fixture in production.
        original, original_guard = rows, guard
        old = "ffcafa905d70c6940a409cfd80ab152070767f7793af0e10c08a98f0f95166c6"
        new = "b" * 64
        rows = deepcopy(original)
        c = rows[5]["change"]
        c["actions"] = ["update"]
        c["before"] = deepcopy(c["before"])
        for side, value in (("before", old), ("after", new)):
            c[side]["content_sha256"] = value
            next(b for b in c[side]["bindings"] if b["name"] == "STAGE_RELEASE")["text"] = value
        check(False)
        pin = next(line for line in guard.splitlines() if line.startswith("new_release = "))
        guard = guard.replace(pin, "new_release = " + json.dumps(new))
        check(True)
        release_rows, release_guard = rows, guard
        rows = deepcopy(rows)
        live = rows[5]["change"]
        live.update(actions=["no-op"], before=deepcopy(live["after"]))
        rows.append(deepcopy(domain))
        deletion = rows[-1]["change"]
        deletion.update(actions=["delete"], before=dict(deletion["after"], id="stage-only"), after=None)
        check(False)
        guard = guard.replace("withdraw_id = None", 'withdraw_id = "stage-only"')
        check(True)
        for key in ("hostname", "id", "service", "account_id"):
            saved = deletion["before"][key]
            deletion["before"][key] = "other"
            check(False)
            deletion["before"][key] = saved
        check(False, output_changes={"extra": {}})
        rows[-1]["deposed"] = "old"
        check(False)
        del rows[-1]["deposed"]
        rows[0]["change"]["actions"] = ["delete"]
        check(False)
        rows, guard = release_rows, release_guard
        c["before"], c["after"] = c["after"], c["before"]
        check(True)
        check(False, output_changes={"other": {"actions": ["update"]}})
        c["after_unknown"] = {"modified_on": True}
        check(True)
        c["after_unknown"] = {"bindings": True}
        check(False)
        c["after_unknown"] = {}
        role = next(b for b in c["after"]["bindings"] if b["name"] == "STAGE_RELEASE")
        role["text"] = new
        check(False)
        role["text"] = old
        staff = next(b for b in c["after"]["bindings"] if b["name"] == "STAFF_KEY")
        staff["text"] = "changed"
        check(False)
        del staff["text"]
        c["after"]["migrations"] = {"new_tag": "different"}
        check(False)
        del c["after"]["migrations"]
        rows.append(domain)
        check(False)
        rows.pop()
        c["after"]["content_sha256"] = "d" * 64
        check(False)
        rows, guard = original, original_guard
        original = rows
        rows = deepcopy(rows)
        for row in rows:
            row["change"]["after_unknown"] = {}
        queue, failed, consumer, worker = [rows[i]["change"]["after"] for i in (1, 2, 3, 5)]
        settings = dict(batch_size=10, max_concurrency=None, max_retries=3,
                        max_wait_time_ms=5000, retry_delay=None, visibility_timeout_ms=None)
        consumer.update(type="worker", consumer_id="test-consumer",
                        settings=dict(settings, email=None, pagerduty=None, webhooks=None))
        reader = dict(consumer_id="test-consumer", type="worker", settings=settings,
                      script_name=m.STAGE, dead_letter_queue=m.STAGE + "-failed")
        queue.update(consumers=[reader],
                     producers=[{"type": "worker", "script": m.STAGE}],
                     consumers_total_count=1, producers_total_count=1)
        failed.update(consumers=[], producers=[], consumers_total_count=0, producers_total_count=0)
        worker["tail_consumers"] = []
        for row in rows:
            row["change"]["before"] = deepcopy(row["change"]["after"])
        refresh = deepcopy([rows[i] for i in (1, 2, 5)])
        for row in refresh:
            row["change"]["actions"] = ["update"]
        refresh[0]["change"]["before"].update(consumers=[], producers=[], consumers_total_count=0,
                                               producers_total_count=0)
        refresh[1]["change"]["before"].update(consumers=None, producers=None)
        refresh[2]["change"]["before"]["tail_consumers"] = None
        check(True, verdict="readback", resource_drift=refresh)
        # Run the actual dispatch with a fake tofu show. Fallthrough is failure.
        call = script.index('  if [ "$name" = clawrouter-access ]; then\n    tofu plan')
        dispatch = script[call:script.index('\n  if [ "$name" = customers ]; then', call)]
        shell = (guard.removesuffix("check_clawrouter_staging_plan") +
                 '\nset -eo pipefail\nname=clawrouter-staging\ndie() { exit 51; }\n'
                 'tofu() { case "$1:$2" in plan:*) echo private; echo private >&2 ;; '
                 'show:-json) if [ "$fail" = 1 ]; then echo private >&2; return 1; fi; cat ;; show:*) if [ "$fail" = 2 ]; then echo private; echo private >&2; return 1; fi; echo saved-plan ;; *) exit 53 ;; esac; }\nverify() {\n' +
                 dispatch + '\n exit 52\n}\nverify\n')
        for differences, code in ((refresh, 0), (refresh[:1], 51), ([], 52)):
            result = subprocess.run(["bash", "-c", shell], capture_output=True, text=True,
                                    input=json.dumps({"resource_changes": rows, "resource_drift": differences}))
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertNotIn("private", result.stdout + result.stderr)
            self.assertEqual("saved-plan" in result.stdout, code == 52)
            self.assertEqual("Nothing applied" in result.stdout, code == 0)
        for fail in (1, 2):
            failure = subprocess.run(["bash", "-c", f"fail={fail}; " + shell], capture_output=True,
                                     text=True, input=json.dumps({"resource_changes": rows}))
            self.assertEqual(failure.returncode, 51)
            self.assertNotIn("private", failure.stdout + failure.stderr)
        for channel in ("logs", "traces"):
            saved, bad = rows, deepcopy(refresh)
            rows = deepcopy(rows)
            for side in ("before", "after"):
                for item in (rows[5], bad[2]):
                    item["change"][side]["observability"][channel] = {"destinations": ["live"]}
            check(False, resource_drift=bad)
            rows = saved
        check(False, resource_drift=refresh + refresh[:1])
        check(False, resource_drift=refresh, output_changes={"private": {"actions": ["update"]}})
        rows.append(domain)
        check(False, resource_drift=refresh)
        rows.pop()
        for side in ("before", "after"):
            rows[3]["change"][side]["settings"]["webhooks"] = ["unexpected"]
        check(False, resource_drift=refresh)
        for side in ("before", "after"):
            rows[3]["change"][side]["settings"]["webhooks"] = None
        for index, field, value in [
                (0, "consumers", [dict(reader, settings=dict(settings, batch_size=11))]),
                (0, "consumers", [dict(reader, consumer_id="other")]),
                (0, "consumers", [dict(reader, script_name="live")]),
                (0, "consumers", [dict(reader, dead_letter_queue=None)]),
                (0, "consumers", [dict(reader, dead_letter_queue="live")]),
                (0, "consumers", [{k: v for k, v in reader.items() if k != "dead_letter_queue"}]),
                (0, "producers", [{"type": "worker", "script": "live"}]),
                (0, "producers_total_count", 2),
                (1, "consumers", [{"type": "http_pull"}]),
                (2, "tail_consumers", [{"service": "live"}])]:
            bad = deepcopy(refresh)
            bad[index]["change"]["after"][field] = value
            saved = rows
            rows = deepcopy(rows)
            current = rows[(1, 2, 5)[index]]["change"]
            for side in ("before", "after"):
                current[side][field] = value
            check(False, resource_drift=bad)
            rows = saved
        rows[3]["change"]["after_unknown"] = {"consumer_id": True}
        check(False, resource_drift=refresh)
        rows = original
        check(False, "complete", errored=True)
        check(False, "deferred", deferred_changes=[{"reason": "private"}])
        drift = [{"address": "cloudflare_queue.usage", "change": {
            "actions": ["update"], "before": {"consumers": [], "producers": None},
            "after": {"consumers": [{"script_name": "private"}], "producers": [], "private": 3}}},
            {"address": "cloudflare_workers_script.stage", "change": {
                "actions": ["update"], "before": {"bindings": []}, "after": {"bindings": ["private"]}}}]
        check(False, "drift usage:consumers,other,producers worker:bindings", resource_drift=drift)
        drift[0]["change"]["after"] = {
            "consumers": [{"type": "worker", "script_name": m.STAGE, "dead_letter_queue": m.STAGE + "-failed"}],
            "producers": [{"type": "worker", "script": m.STAGE}]}
        check(False, "drift usage:consumers,producers,single-stage-consumer,single-stage-producer",
              resource_drift=drift[:1])
        drift[0]["address"] = "private"
        drift[1]["change"]["actions"] = ["delete"]
        check(False, "drift other:unexpected worker:unexpected", resource_drift=drift)
        check(False, "deferred", deferred_changes=[{}], resource_drift=drift)
        bindings[0]["script_name"] = "untrusted-value"
        check(False, "durable-object")
        del bindings[0]["script_name"]
        rows.append(domain)
        bindings[-1]["namespace_id"] = "live"
        check(False, "namespace")
        bindings[-1]["namespace_id"] = "test-kv"
        rows[0]["change"]["actions"] = ["delete"]
        check(False)


class Effects(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("plan", "apply", "keys", "source"):
            (self.root / name).mkdir(mode=0o700)
        for name, value in (("SECRETS", self.root), ("JOB", self.root / "job"), ("STATE_KEYS", self.root / "keys"),
                            ("RS", types.SimpleNamespace(PATH="/fixed/bin"))):
            p = patch.object(m, name, value); p.start(); self.addCleanup(p.stop)

    def test_the_state_key_is_made_once_and_a_second_run_gives_the_same_ciphertext(self):
        calls = []
        def run(cmd, **kwargs):
            calls.append(cmd)
            self.assertEqual(cmd, [m.PLATFORM_TOFU, "new-state-key", "tofu/" + STACK])
            self.assertEqual((kwargs["stdin"], kwargs["stderr"]), (subprocess.DEVNULL, subprocess.DEVNULL))
            self.assertEqual(kwargs["cwd"], str(self.root / "source"))
            return types.SimpleNamespace(returncode=0, stdout=CIPHER)
        with patch.object(m.subprocess, "run", side_effect=run):
            first = m.state_key(STACK, str(self.root / "source"))
            second = m.state_key(STACK, str(self.root / "source"))
        self.assertEqual((first, second, len(calls)), (CIPHER, CIPHER, 1))
        # After the role run installs it, the installed file is the answer.
        m.exclusive(self.root / "keys" / (STACK + ".sops.yaml"), CIPHER)
        with patch.object(m.subprocess, "run") as never:
            self.assertEqual(m.state_key(STACK, str(self.root / "source")), CIPHER)
            never.assert_not_called()

    def test_the_state_key_job_never_makes_a_second_key_or_prints_plain_text(self):
        source = str(self.root / "source")
        for stdout, code in ((b"passphrase: synthetic-plain\n", 0), (b"", 1), (CIPHER + b"other: synthetic-plain\n", 0)):
            with self.subTest(stdout=stdout), tempfile.TemporaryDirectory() as job, patch.object(m, "JOB", Path(job) / "job"):
                with patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(returncode=code, stdout=stdout)) as run:
                    with self.assertRaises(m.Refused):
                        m.state_key(STACK, source)
                    # The reserved file stays, so the next run makes no key.
                    with self.assertRaises(m.Refused):
                        m.state_key(STACK, source)
                    self.assertEqual(run.call_count, 1)
        # Main already holds the key: a role run installs it; this job makes none.
        held = self.root / "source/secrets/tofu-state"; held.mkdir(parents=True)
        (held / (STACK + ".sops.yaml")).write_bytes(CIPHER)
        with patch.object(m.subprocess, "run") as never, self.assertRaises(m.Refused):
            m.state_key(STACK, source)
        never.assert_not_called()

    def batch(self, approve=True, stop_at=None, code=1):
        """A stand-in for `mint-token --job-approval batch`: its protocol, and the file a mint writes."""
        test = self
        class Child:
            pid = 77
            def __init__(self, argv, **kwargs):
                test.assertEqual(argv, [m.MINT, "--job-approval", "batch"])
                test.assertEqual((kwargs["stdin"], kwargs["stdout"], kwargs["stderr"]),
                                 (subprocess.PIPE, subprocess.PIPE, subprocess.DEVNULL))
                test.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "LANG": "C.UTF-8"})
                test.children.append(self)
                self.steps, self.ran, self.out, self.closed, self.returncode = None, [], [], False, None
                self.stdin = self.stdout = self
            def write(self, data):
                if self.closed:
                    raise ValueError("closed")
                if self.steps is None:
                    self.steps = json.loads(data)
                    self.out.append(json.dumps({"batch_ready": len(self.steps)}) if approve else "")
                    return
                test.assertEqual(data, b"next\n")
                step = self.steps[len(self.ran)]
                if len(self.ran) + 1 == stop_at:
                    self.out.append("")
                    return
                self.ran.append(step)
                if step[0] == "mint":
                    fields = step[step.index("--fields") + 1]
                    test.assertIn(fields, ("s3", "cf,s3"))
                    names = (step[step.index("--s3-names") + 1].split(",") if "--s3-names" in step
                             else ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"])
                    data = b"CLOUDFLARE_API_TOKEN=synthetic-a\n" if fields == "cf,s3" else b""
                    data += f"{names[0]}=synthetic-b\n{names[1]}=synthetic-c\n".encode()
                    if "--ttl" in step and step[step.index("--ttl")+1] == "1h":
                        data = data.replace(b"synthetic-b", (b"c" if step[1].endswith("-apply") else b"b") * 32)
                    m.exclusive(Path(step[step.index("--env-file") + 1]),
                                data)
                self.out.append(json.dumps({"batch_step": len(self.ran), "of": len(self.steps), "done": step[0]}))
            def flush(self):
                pass
            def readline(self):
                return (self.out.pop(0) + "\n").encode() if self.out and self.out[0] else b""
            def close(self):
                self.closed = True
            def wait(self):
                self.returncode = 0 if approve and stop_at is None else code
                return self.returncode
        self.children = []
        return Child

    def test_retirement_mints_one_fixed_read_key_and_keeps_its_durable_attempt(self):
        for resend in (False, True):
            with self.subTest(resend=resend):
                # Each variant owns an isolated target and journal.
                self.root = Path(self.tmp.name) / ("resend" if resend else "original")
                self.root.mkdir(mode=0o700)
                for directory in ("plan", "apply", "source"):
                    (self.root / directory).mkdir(mode=0o700)
                self.enterContext(patch.object(m, "SECRETS", self.root))
                self.enterContext(patch.object(m, "JOB", self.root / "job"))
                original = self.root / "job/retire-read-key.attempt"
                if resend:
                    m.custody()
                    m.exclusive(original, RESERVATION)
                original_info = original.stat() if resend else None
                target = self.root / "plan/retire.env"
                marker = self.root / ("job/retire-read-key.resend-attempt" if resend else "job/retire-read-key.attempt")
                Child = self.batch()
                synced, fsync = [], os.fsync
                def sync(fd):
                    synced.append(os.fstat(fd).st_ino)
                    fsync(fd)
                def start(*args, **kwargs):
                    self.assertTrue(marker.is_file())
                    self.assertEqual(marker.stat().st_mode & 0o777, 0o600)
                    self.assertIn(marker.stat().st_ino, synced)
                    self.assertIn(marker.parent.stat().st_ino, synced)
                    return Child(*args, **kwargs)
                with patch.object(m.os, "fsync", side_effect=sync), patch.object(m.subprocess, "Popen", side_effect=start), \
                     patch.object(m.subprocess, "run") as no_apply, contextlib.redirect_stdout(io.StringIO()) as out, \
                     contextlib.redirect_stderr(io.StringIO()) as err:
                    m.run("retire-read-key-resend" if resend else "retire-read-key", "retire", str(self.root / "source"))
                    no_apply.assert_not_called()
                want = [["mint", "platform-retire-state-read-v1", "--perm", "Workers R2 Storage Bucket Item Read",
                         "--bucket", "arcforge-platform-tfstate-retire", "--ttl", "1d", "--allow-ip", "194.195.127.214/32",
                         "--env-file", str(target), "--fields", "s3"]]
                self.assertEqual(len(self.children), 1)
                self.assertEqual(self.children[0].steps, want)
                self.assertEqual(self.children[0].ran, want)
                self.assertEqual(m.names_of(target), {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"})
                self.assertEqual(len(target.read_text().splitlines()), 2)
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)
                self.assertTrue(marker.is_file())
                self.assertEqual(marker.read_bytes(), RESERVATION)
                if resend:
                    self.assertEqual(original.read_bytes(), RESERVATION)
                    self.assertEqual((original.stat().st_ino, original.stat().st_mtime_ns, original.stat().st_mode),
                                     (original_info.st_ino, original_info.st_mtime_ns, original_info.st_mode))
                self.assertEqual(list((self.root / "apply").iterdir()), [])
                self.assertNotIn("synthetic-", out.getvalue() + err.getvalue())
                with patch.object(m.subprocess, "Popen") as never, self.assertRaises(m.Refused):
                    m.retire_read_key(resend=resend)
                never.assert_not_called()

    def test_retirement_existing_destinations_refuse_before_reserving_or_starting(self):
        for resend in (False, True):
            with self.subTest(resend=resend):
                for kind in ("file", "empty", "symlink", "dangling"):
                    with self.subTest(kind=kind), tempfile.TemporaryDirectory() as work:
                        root = Path(work); (root / "plan").mkdir(mode=0o700)
                        if resend:
                            (root / "job").mkdir(mode=0o700)
                            m.exclusive(root / "job/retire-read-key.attempt", RESERVATION)
                        target = root / "plan/retire.env"
                        if kind in ("file", "empty"):
                            target.write_bytes(b"" if kind == "empty" else b"AWS_ACCESS_KEY_ID=synthetic\n")
                        else:
                            referent = root / "referent"
                            if kind == "symlink":
                                referent.write_bytes(b"synthetic")
                            target.symlink_to(referent)
                        with patch.object(m, "SECRETS", root), patch.object(m, "JOB", root / "job"), \
                             patch.object(m.subprocess, "Popen") as never, self.assertRaisesRegex(m.Refused, "file already exists"):
                            m.retire_read_key(resend=resend)
                        never.assert_not_called()
                        self.assertEqual((root / "job").exists(), resend)
                        self.assertFalse((root / "job/retire-read-key.resend-attempt").exists())
                        self.assertTrue(os.path.lexists(target))

    def test_retirement_attempt_survives_failed_or_uncertain_batch_and_blocks_retry(self):
        for resend in (False, True):
            with self.subTest(resend=resend):
                cases = [("approval", code) for code in (1, 2, 3)] + [("step", code) for code in (1, 2, 3)] + [
                    ("malformed", None), ("unknown", None), ("ack-loss", 0)]
                for fault, code in cases:
                    with self.subTest(fault=fault, code=code), tempfile.TemporaryDirectory() as work:
                        root = Path(work); (root / "plan").mkdir(mode=0o700)
                        if resend:
                            (root / "job").mkdir(mode=0o700)
                            m.exclusive(root / "job/retire-read-key.attempt", RESERVATION)
                        Child = self.batch(approve=fault != "approval", stop_at=1 if fault == "step" else None, code=code)
                        class Fault(Child):
                            def readline(child):
                                # Mint has written its file, but its success receipt can be lost or invalid.
                                if child.ran:
                                    if fault == "malformed":
                                        return b"not JSON\n"
                                    if fault == "unknown":
                                        return b'{"batch_step":1,"of":1,"done":"unknown"}\n'
                                    if fault == "ack-loss":
                                        return b""
                                return super().readline()
                        with patch.object(m, "SECRETS", root), patch.object(m, "JOB", root / "job"), \
                             patch.object(m.subprocess, "Popen", Fault), contextlib.redirect_stderr(io.StringIO()), \
                             self.assertRaises(m.Stopped) as stopped:
                            m.retire_read_key(resend=resend)
                        self.assertIn(f"exit {code}", str(stopped.exception))
                        marker = root / ("job/retire-read-key.resend-attempt" if resend else "job/retire-read-key.attempt")
                        self.assertTrue(marker.is_file())
                        self.assertEqual(marker.read_bytes(), RESERVATION)
                        self.assertEqual((root / "job/retire-read-key.attempt").read_bytes(), RESERVATION)
                        self.assertTrue(self.children[0].closed)
                        # Remove only the synthetic output, if any: the marker alone must forbid a retry.
                        target = root / "plan/retire.env"
                        if target.exists():
                            target.unlink()
                        with patch.object(m, "SECRETS", root), patch.object(m, "JOB", root / "job"), \
                             patch.object(m.subprocess, "Popen") as never, self.assertRaisesRegex(m.Refused, "attempt exists"):
                            m.retire_read_key(resend=resend)
                        never.assert_not_called()

    def test_resend_requires_exact_private_original_and_never_resets_either_marker(self):
        for kind in ("missing", "empty", "changed", "no-newline", "public", "foreign", "directory", "symlink", "dangling"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as work:
                root = Path(work); (root / "plan").mkdir(mode=0o700)
                job = root / "job"; job.mkdir(mode=0o700)
                original = job / "retire-read-key.attempt"
                if kind in ("symlink", "dangling"):
                    referent = root / "referent"
                    if kind == "symlink":
                        m.exclusive(referent, RESERVATION)
                    original.symlink_to(referent)
                elif kind == "directory":
                    original.mkdir(mode=0o700)
                elif kind != "missing":
                    data = {"empty": b"", "changed": b"other", "no-newline": RESERVATION.rstrip()}.get(kind, RESERVATION)
                    m.exclusive(original, data)
                    if kind == "public":
                        original.chmod(0o640)
                    if kind == "no-newline":
                        # Exercise a read across an access-time boundary without sleeping.
                        os.utime(original, ns=(1, original.stat().st_mtime_ns))
                before = original.lstat() if os.path.lexists(original) else None
                with patch.object(m, "SECRETS", root), patch.object(m, "JOB", job), \
                     patch.object(m.subprocess, "Popen") as never:
                    # A different effective owner models a foreign root-custody file without chown.
                    owner = patch.object(m.os, "geteuid", return_value=os.geteuid() + 1) if kind == "foreign" else contextlib.nullcontext()
                    with owner, self.assertRaises((m.Refused, OSError)):
                        m.run("retire-read-key-resend", "retire", str(self.root / "source"))
                never.assert_not_called()
                self.assertFalse((job / "retire-read-key.resend-attempt").exists())
                self.assertFalse((root / "plan/retire.env").exists())
                if before is None:
                    self.assertFalse(os.path.lexists(original))
                else:
                    # Reading may update atime. Even a subsecond rewrite must still fail.
                    after = original.lstat()
                    for field in ("st_mode", "st_ino", "st_dev", "st_nlink", "st_uid", "st_gid",
                                  "st_size", "st_mtime_ns", "st_ctime_ns"):
                        self.assertEqual(getattr(after, field), getattr(before, field), field)
                    if kind not in ("symlink", "dangling", "directory"):
                        self.assertEqual(original.read_bytes(), data)
                # The original route never treats any existing marker as permission to reset it.
                if before is not None:
                    with patch.object(m, "SECRETS", root), patch.object(m, "JOB", job), \
                         patch.object(m.subprocess, "Popen") as never, self.assertRaisesRegex(m.Refused, "attempt exists"):
                        m.retire_read_key()
                    never.assert_not_called()

    def test_resend_fixed_batch_is_accepted_by_selected_mint_and_collision_never_writes(self):
        # Real selected mint parser/check_mint/cmd_mint, not a reimplementation of its API.
        # Provider replies are the external fixture; this is not live provider acceptance.
        loader = importlib.machinery.SourceFileLoader("selected_mint", str(FILES.parents[3] / "scripts/cloudflare/mint-token"))
        mint = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mint)
        m.custody()
        original = m.JOB / "retire-read-key.attempt"
        m.exclusive(original, RESERVATION)
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        target = self.root / "plan/retire.env"
        class Provider:
            base, account = "https://provider.invalid/tokens", "synthetic-account"
            def request(provider, method, url, body=None):
                self.assertEqual((method, url, body), ("GET", provider.base + "/permission_groups", None))
                return {"result": [{"id": "read-group", "name": "Workers R2 Storage Bucket Item Read",
                                    "scopes": ["com.cloudflare.edge.r2.bucket"]}]}
            def tokens(provider):
                return [{"id": "existing-id", "name": "platform-retire-state-read-v1"}]
        Child = self.batch(stop_at=1, code=1)
        class SelectedMint(Child):
            def write(child, data):
                if child.steps is None:
                    super().write(data)
                    child.listed = mint.load_batch(data.decode(), now)
                    self.assertEqual(len(child.listed), 1)
                    args, checked = child.listed[0]
                    self.assertEqual((args.name, checked["expires_on"], checked["fields"]),
                                     ("platform-retire-state-read-v1", "2026-12-02T00:00:00Z", ["s3"]))
                    return
                self.assertEqual(data, b"next\n")
                args, checked = child.listed[0]
                try:
                    mint.cmd_mint(Provider(), args, checked)
                except SystemExit as refused:
                    self.assertEqual(refused.code, 1)
                    child.out.append("")  # Real batch exits before a step receipt on refusal.
                else:
                    self.fail("existing fixed token name must refuse")
        with patch.object(m.subprocess, "Popen", SelectedMint), \
             contextlib.redirect_stderr(io.StringIO()), self.assertRaises(m.Stopped):
            m.retire_read_key(resend=True)
        self.assertFalse(target.exists())
        self.assertEqual(original.read_bytes(), RESERVATION)
        self.assertEqual((m.JOB / "retire-read-key.resend-attempt").read_bytes(), RESERVATION)
        self.assertTrue(self.children[0].closed)
        with patch.object(m.subprocess, "Popen") as never, self.assertRaisesRegex(m.Refused, "attempt exists"):
            m.retire_read_key(resend=True)
        never.assert_not_called()

    def test_resend_reservation_is_exclusive_even_when_another_writer_wins(self):
        m.custody()
        original = m.JOB / "retire-read-key.attempt"
        marker = m.JOB / "retire-read-key.resend-attempt"
        m.exclusive(original, RESERVATION)
        exclusive = m.exclusive

        def competing_writer(path, data):
            self.assertEqual(path, marker)
            exclusive(path, b"another reservation")
            exclusive(path, data)  # O_EXCL must refuse, never truncate the winner.

        with patch.object(m, "exclusive", side_effect=competing_writer), \
             patch.object(m.subprocess, "Popen") as never, self.assertRaises(FileExistsError):
            m.retire_read_key(resend=True)
        never.assert_not_called()
        self.assertEqual(marker.read_bytes(), b"another reservation")
        self.assertEqual(original.read_bytes(), RESERVATION)
        with patch.object(m.subprocess, "Popen") as never, self.assertRaisesRegex(m.Refused, "attempt exists"):
            m.retire_read_key(resend=True)
        never.assert_not_called()

    def test_keys_mints_the_fixed_scopes_only_for_a_missing_file_under_one_approval(self):
        bucket = "arcforge-platform-tfstate-" + STACK
        want = {
            "plan": ["mint", "platform-clawrouter-access-plan", "--perm", "Access: Apps and Policies Read", "--perm", "Access: Service Tokens Read",
                     "--perm", "Workers R2 Storage Bucket Item Read", "--bucket", bucket, "--ttl", "90d",
                     "--allow-ip", "194.195.127.214/32", "--env-file", str(self.root / "plan" / (STACK + ".env")), "--fields", "cf,s3"],
            "apply": ["mint", "platform-clawrouter-access-apply", "--perm", "Access: Apps and Policies Write", "--perm", "Access: Service Tokens Write",
                      "--perm", "Workers R2 Storage Bucket Item Write", "--bucket", bucket, "--ttl", "90d",
                      "--allow-ip", "194.195.127.214/32", "--env-file", str(self.root / "apply" / (STACK + ".env")), "--fields", "cf,s3"],
        }
        def revoke(kind):
            return ["revoke", f"platform-clawrouter-access-{kind}", "--only-ip", "194.195.127.214/32", "--missing-ok"]
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()) as err:
            m.keys(STACK)
        self.assertEqual(len(self.children), 1)
        self.assertEqual(self.children[0].ran, [revoke("plan"), want["plan"], revoke("apply"), want["apply"]])
        lines = [l for l in err.getvalue().splitlines() if "approval" in l]
        self.assertEqual(lines[0], "platform-stack-setup: approval process 77")
        self.assertEqual(lines[1:], ["platform-stack-setup: this one approval covers step 1 of 4: revoke platform-clawrouter-access-plan",
                                     "platform-stack-setup: this one approval covers step 2 of 4: mint platform-clawrouter-access-plan",
                                     "platform-stack-setup: this one approval covers step 3 of 4: revoke platform-clawrouter-access-apply",
                                     "platform-stack-setup: this one approval covers step 4 of 4: mint platform-clawrouter-access-apply"])
        self.assertNotIn("--any-ip", str(self.children[0].steps))
        # A run that stopped after the plan key goes on at the apply key only.
        (self.root / "apply" / (STACK + ".env")).unlink()
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()) as out, \
             contextlib.redirect_stderr(io.StringIO()):
            m.keys(STACK)
        self.assertEqual(self.children[0].ran, [revoke("apply"), want["apply"]])
        self.assertNotIn("synthetic-", out.getvalue())
        # Both files there: no approval at all.
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()):
            m.keys(STACK)
        self.assertEqual(self.children, [])
        # A file with other names is never added to, and nothing asks for an approval.
        (self.root / "apply" / (STACK + ".env")).unlink()
        m.exclusive(self.root / "apply" / (STACK + ".env"), b"CLOUDFLARE_API_TOKEN=synthetic-a\n")
        with patch.object(m.subprocess, "Popen", self.batch()), self.assertRaises(m.Refused):
            m.keys(STACK)
        self.assertEqual(self.children, [])

    def test_stage_pair_bound_release(self):
        approvals = []
        def call(mode, source="a"*40):
            m.run(mode, m.STAGE, "", delivery=lambda child, action: approvals.append(child.steps), source=source)
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()):
            call("stage-pair")
            with self.assertRaises(m.Refused):
                call("stage-pair")
            with self.assertRaises(m.Refused):
                call("stage-pair-end", "d"*40)
            for kind in ("apply", "plan"):
                path = self.root / kind / "clawrouter-staging.env"
                old = path.read_bytes()
                path.write_bytes(old + b"changed")
                with self.assertRaises(m.Refused):
                    call("stage-pair-end")
                path.write_bytes(old)
            call("stage-pair-end")
            with self.assertRaises(m.Refused):
                call("stage-pair")
        mint, revoke = approvals
        self.assertEqual([step[0] for step in mint], ["mint", "mint"])
        for step in mint:
            self.assertEqual(step[step.index("--ttl")+1], "1h")
            self.assertEqual(step[step.index("--allow-ip")+1], m.GATEWAY_IP)
        self.assertEqual([arg for arg in mint[0] if arg.endswith(" Write")], [])
        self.assertEqual([arg for arg in mint[1] if arg.endswith(" Write")],
                         ["Workers Scripts Write", "Workers R2 Storage Bucket Item Write"])
        self.assertEqual([row[:-2] for row in revoke], [["revoke", "platform-clawrouter-staging-"+kind,
                                   "--only-ip", m.GATEWAY_IP, "--expected-id", expected*32]
                                  for kind, expected in (("apply", "c"), ("plan", "b"))])
        for kind in ("apply", "plan"):
            self.assertFalse((self.root / kind / "clawrouter-staging.env").exists())

    def test_stage_pair_interrupted(self):
        approvals = []
        def call(mode):
            m.run(mode, m.STAGE, "", delivery=lambda child, action: approvals.append(child.steps), source="a"*40)
        with patch.object(m.subprocess, "Popen", self.batch(stop_at=2)), self.assertRaises(m.Stopped):
            call("stage-pair")
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(m.Refused, "incomplete"):
                call("stage-pair-end")
        self.assertEqual([row[:-2] for row in approvals[1]], [["revoke", "platform-clawrouter-staging-plan", "--only-ip",
                                        m.GATEWAY_IP, "--expected-id", "b"*32]])

    def test_staging_pair_resume(self):
        def run(mode, stop=None):
            with patch.object(m.subprocess, "Popen", self.batch(stop_at=stop)):
                m.run(mode, m.STAGE, "", delivery=lambda *args: None, source="a"*40)
        run("stage-pair")
        with self.assertRaises(m.Stopped):
            run("stage-pair-end", 2)
        self.assertFalse((self.root / "apply" / "clawrouter-staging.env").exists())
        receipt = m.pair_record("apply").with_suffix(".removed")
        saved = receipt.read_bytes()
        receipt.unlink()
        with self.assertRaises(FileNotFoundError):
            run("stage-pair-end")
        m.exclusive(receipt, b"wrong")
        with self.assertRaises(m.Refused):
            run("stage-pair-end")
        receipt.write_bytes(saved)
        run("stage-pair-end")
        self.assertEqual(len(self.children[-1].steps), 1)
        self.assertEqual(self.children[-1].steps[0][1], "platform-clawrouter-staging-plan")

    def test_pair_unrecorded_mint_requires_reconciliation(self):
        original = m.exclusive
        def stop(path, data):
            if path == m.pair_record("apply"):
                raise OSError("interrupted")
            original(path, data)
        with patch.object(m.subprocess, "Popen", self.batch()), patch.object(m, "exclusive", stop):
            with self.assertRaises(OSError):
                m.run("stage-pair", m.STAGE, "", delivery=lambda *args: None, source="a"*40)
            with self.assertRaises(FileNotFoundError):
                m.run("stage-pair-end", m.STAGE, "", delivery=lambda *args: None, source="a"*40)
        self.assertEqual(len(self.children), 1)

    def test_staging_read_only_then_end(self):
        for mode in ("stage-read", "stage-read-end"):
            with self.assertRaises(SystemExit):
                m.main([mode, "clawrouter-router", "a" * 40])
            with self.assertRaises(m.Refused):
                m.run(mode, m.STAGE, "")
        approvals = []
        def delivery(child, action):
            approvals.append(child.steps)
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()):
            m.run("stage-read", m.STAGE, "", delivery=delivery, source="a"*40)
            with self.assertRaises(m.Refused):
                m.run("stage-read", m.STAGE, "", delivery=delivery, source="a"*40)
            def end():
                m.run("stage-read-end", m.STAGE, "", delivery=delivery, source="a"*40)
            path = self.root / "plan" / "clawrouter-staging.env"
            record = m.JOB / "clawrouter-stage-plan-02.attempt"
            original = path.read_bytes()
            path.write_bytes(original + b"changed")
            with self.assertRaises(m.Refused):
                end()
            path.write_bytes(original)
            with self.assertRaises(m.Refused):
                m.run("stage-read-end", m.STAGE, "", delivery=delivery, source="c"*40)
            with patch.object(m.time, "time", return_value=m.time.time()+3601), self.assertRaises(m.Refused):
                end()
            saved = record.read_bytes()
            record.unlink()
            with self.assertRaises(FileNotFoundError):
                end()
            m.exclusive(record, saved)
            end()
            self.assertFalse(path.exists())
            with self.assertRaises(m.Refused):
                m.run("stage-read", m.STAGE, "", delivery=delivery, source="a"*40)
        (mint,), (end,) = approvals
        name = "platform-clawrouter-staging-plan"
        target = str(self.root / "plan" / "clawrouter-staging.env")
        self.assertEqual(mint[:2], ["mint", name])
        self.assertEqual([mint[i+1] for i, arg in enumerate(mint) if arg == "--perm"],
                         ["Workers Scripts Read", "Workers KV Storage Read", "Queues Read",
                          "Zone Read", "Workers Routes Read", "Workers R2 Storage Bucket Item Read"])
        for flag, value in (("--ttl", "1h"), ("--allow-ip", m.GATEWAY_IP), ("--env-file", target),
                            ("--bucket", "arcforge-platform-tfstate-clawrouter-staging"),
                            ("--zone-name", "arcforge.au")):
            self.assertEqual(mint[mint.index(flag) + 1], value)
        self.assertEqual(end, ["revoke", name, "--only-ip", m.GATEWAY_IP, "--expected-id", "b"*32])
        loader = importlib.machinery.SourceFileLoader("selected_mint", str(FILES.parents[3] / "scripts/cloudflare/mint-token"))
        tool = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(tool)
        args = tool.parser().parse_args(end)
        token = dict(name=name, id="b"*32, condition={"request_ip": {"in": [m.GATEWAY_IP]}})
        from unittest.mock import Mock
        for rows in ([], [dict(token, id="c"*32)], [token, token]):
            api = Mock()
            api.tokens.return_value = rows
            with self.assertRaises(SystemExit):
                tool.cmd_revoke(api, args)
            api.request.assert_not_called()
        api = Mock()
        api.tokens.side_effect = [[token], []]
        tool.cmd_revoke(api, args)
        api.request.assert_called_once()
        self.assertEqual(api.tokens.call_count, 2)

        # An interrupted deletion needs two complete inventories. After expiry
        # even a matching token cannot be deleted by this order.
        def page(rows):
            return dict(result=rows, result_info=dict(count=len(rows), total_count=len(rows), page=1, per_page=50))
        args.stage_cleanup_until = int(m.time.time()) + 3600
        api = Mock()
        api.request.side_effect = [page([token]), {}, OSError("lost readback")]
        with self.assertRaises(OSError):
            tool.cmd_revoke(api, args)
        args.stage_cleanup_until = int(m.time.time()) - 1
        for inventory in ([token], [dict(token, name="different")], [dict(token, id="e"*32)]):
            api = Mock()
            api.request.return_value = page(inventory)
            with self.assertRaises(SystemExit):
                tool.cmd_revoke(api, args)
            self.assertEqual([c.args[0] for c in api.request.call_args_list], ["GET"])
        api = Mock()
        api.request.side_effect = [page([]), page([])]
        tool.cmd_revoke(api, args)
        self.assertEqual([c.args[0] for c in api.request.call_args_list], ["GET", "GET"])

    def test_staging_only_attended_one_day_then_revoke_apply_first(self):
        with self.assertRaises(SystemExit):
            m.main(["revoke-staging", "clawrouter-router", "a" * 40])
        with self.assertRaises(m.Refused):
            m.keys(m.STAGE)
        approvals = []
        def delivery(child, action):
            approvals.append(child.steps)
            self.assertEqual(child.ran, [])
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()):
            m.keys(m.STAGE, delivery=delivery)
            m.run("revoke-staging", m.STAGE, "", delivery=delivery)
        mint, revoke = approvals
        self.assertEqual(len(mint), 4)
        self.assertEqual(len(revoke), 2)
        for i, kind in enumerate(("plan", "apply")):
            step = mint[i * 2 + 1]
            self.assertEqual(step[:2], ["mint", f"platform-clawrouter-staging-{kind}"])
            for flag, value in (("--ttl", "1d"), ("--allow-ip", m.GATEWAY_IP),
                                ("--bucket", "arcforge-platform-tfstate-clawrouter-staging"),
                                ("--zone-name", "arcforge.au")):
                self.assertEqual(step[step.index(flag) + 1], value)
            self.assertEqual(revoke[1-i], ["revoke", step[1], "--only-ip", m.GATEWAY_IP, "--missing-ok",
                                           "--env-file", str(self.root / kind / "clawrouter-staging.env")])

    def test_sure_delivery_follows_the_fixed_batch_list_and_precedes_every_step(self):
        calls = []
        def delivery(child, action):
            calls.append(action)
            self.assertEqual([step[1] for step in child.steps],
                             ["platform-sure-host-plan"] * 2 + ["platform-sure-host-apply"] * 2)
            self.assertEqual(child.ran, [])
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()):
            m.keys("sure-host", delivery=delivery)
        self.assertEqual(calls, ["batch"])
        self.assertEqual(len(self.children[0].ran), 4)

    def test_website_keys_add_zone_github_and_one_upload_key_to_both_files(self):
        files = {k: self.root / k / "website.env" for k in ("plan", "apply")}
        upload = self.root / "plan" / "website-upload.env"
        Child = self.batch()
        class Upload(Child):
            def write(self, data):
                super().write(data)
                step = self.ran[-1] if self.ran else None
                # The upload mint writes its own file: the S3 pair only.
                if step and step[1] == "arcforge-website-upload" and step[0] == "mint" and upload.exists():
                    upload.unlink()
                    m.exclusive(upload, b"TF_VAR_upload_access_key_id=synthetic-d\nTF_VAR_upload_secret_access_key=synthetic-e\n")
        self.children = []
        with patch.object(m.subprocess, "Popen", Upload), contextlib.redirect_stdout(io.StringIO()) as out, \
             contextlib.redirect_stderr(io.StringIO()):
            m.keys("website")
        steps = self.children[0].ran
        self.assertEqual([s[:2] for s in steps], [["revoke", "platform-website-plan"], ["mint", "platform-website-plan"],
                                                  ["revoke", "platform-website-apply"], ["mint", "platform-website-apply"],
                                                  ["revoke", "arcforge-website-upload"], ["mint", "arcforge-website-upload"]])
        plan, apply, up = steps[1], steps[3], steps[5]
        for step, right in ((plan, "Read"), (apply, "Write")):
            self.assertEqual(step[step.index("--zone-name") + 1], "arcforge.au")
            self.assertIn("Zone Read", step)
            self.assertIn(f"GITHUB_APP_PERMISSIONS=website:secrets={right.lower()}", step)
            self.assertNotIn("--any-ip", step)
        self.assertIn("Workers Routes Write", apply); self.assertNotIn("Workers Routes Write", plan)
        self.assertEqual(up[up.index("--bucket") + 1], "arcforge-website")
        self.assertIn("--any-ip", up); self.assertNotIn("Zone Read", up)
        self.assertEqual(up[up.index("--s3-names") + 1], "TF_VAR_upload_access_key_id,TF_VAR_upload_secret_access_key")
        # Both files end with the same upload pair; the upload file is gone.
        for path in files.values():
            text = path.read_bytes()
            self.assertTrue(text.endswith(b"TF_VAR_upload_access_key_id=synthetic-d\nTF_VAR_upload_secret_access_key=synthetic-e\n"))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(upload.exists())
        self.assertNotIn("synthetic-", out.getvalue())

    def test_website_part_made_files_are_refused_before_any_approval(self):
        m.exclusive(self.root / "plan" / "website.env", b"CLOUDFLARE_API_TOKEN=synthetic-a\n")
        with patch.object(m.subprocess, "Popen", self.batch()), self.assertRaises(m.Refused):
            m.keys("website")
        self.assertEqual(self.children, [])

    def test_a_stop_names_its_step_and_exit_code_and_runs_no_later_step(self):
        for approve, stop_at, code, where, left in (
                (False, None, 1, "at the approval, before step 1", "the token can still exist"),  # step 1 is a revoke
                (True, 2, 3, "at step 2 of 4 (mint)", "a token can exist with no key file"),
                (True, 1, 1, "at step 1 of 4 (revoke)", "the token can still exist")):
            with self.subTest(stop_at=stop_at), patch.object(m.subprocess, "Popen", self.batch(approve, stop_at, code)), \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(m.Stopped) as stopped:
                m.keys(STACK)
            text = str(stopped.exception)
            self.assertIn(where, text); self.assertIn(f"exit {code}", text); self.assertIn(left, text)
            child = self.children[0]
            self.assertTrue(child.closed)
            self.assertFalse(any(step[0] == "mint" for step in child.ran))
            self.assertFalse((self.root / "plan" / (STACK + ".env")).exists())
            self.assertFalse((self.root / "apply" / (STACK + ".env")).exists())
        batch = m.Batch([["revoke", "a"], ["mint", "a"]])
        with self.assertRaises(m.Refused):
            batch.step(["mint", "a"])
        self.assertIsNone(batch.child)


if __name__ == "__main__":
    unittest.main()
