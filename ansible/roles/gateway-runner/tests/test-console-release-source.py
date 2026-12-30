#!/usr/bin/env python3
"""Offline Console release proof. Real files and tar parsing; no provider or keys.

Only installed snapshot custody/UID and GitHub transport are fixture boundaries.
Ordinary snapshot activation remains covered by test-approved-source.py.
"""
import contextlib
import copy
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import types
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parents[1] / "files"


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), str(FILES / name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


release = load("platform-console-release-source")
approved = load("platform-approved-source")
apply = load("platform-reviewed-apply")


def provider_plan():
    """Synthetic values with the field shapes from the pinned 5.29.0 provider."""
    before = {"content_sha256": "a" * 64, "content_file": "bundle/dist-worker/index.js",
              "assets": {"directory": "bundle/dist", "asset_manifest_sha256": "b" * 64},
              "bindings": [{"name": "ACCESS_AUD", "text": "synthetic-audience"}],
              "handlers": ["fetch", "scheduled"], "named_handlers": [{"name": "handleApi"}],
              "migration_tag": None, "placement_mode": None, "placement_status": None,
              "startup_time_ms": 10, "annotations": None, "placement": None, "tail_consumers": []}
    after = copy.deepcopy(before)
    after["content_sha256"] = "12afab6b6fe5c310223bb164ea9ffb7f0a72271fb904e75d666f72d6bdf4180f"
    after["assets"]["asset_manifest_sha256"] = "c" * 64
    unknown = {}
    for name in ("handlers", "named_handlers", "migration_tag", "placement_mode",
                 "placement_status", "startup_time_ms", "annotations", "placement", "tail_consumers"):
        after.pop(name)
        unknown[name] = True
    return {"configuration": {"root_module": {"resources": [{
        "address": 'cloudflare_workers_script.console',
        "expressions": {"content_file": {"constant_value": "bundle/dist-worker/index.js"},
                        "bindings": {"references": ["local.account_bindings"]}}}]}},
        "resource_changes": [{"address": 'cloudflare_workers_script.console["console"]',
            "change": {"actions": ["update"], "before": before, "after": after,
                       "after_unknown": unknown}}]}


class ConsoleRelease(unittest.TestCase):
    def setUp(self):
        previous_umask = os.umask(0o077)
        self.addCleanup(os.umask, previous_umask)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name, "installed")
        self.base.mkdir(mode=0o700)
        for name, data in {"tofu/console/main.tf": b"# installed HCL", "tofu/console/bundle/old.js": b"old",
                           "scripts/owner.py": b"installed code"}.items():
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.files = {release.PREFIX + "/worker.js": b"reviewed Worker", release.PREFIX + "/dist/index.html": b"reviewed assets"}
        digest = hashlib.sha256(json.dumps(release.bundle_manifest(self.files), sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.addCleanup(patch.stopall)
        patch.object(release, "BUNDLE_HASH", digest).start()
        original = os.lstat
        def root_uid(path, *args, **kwargs):
            values = list(original(path, *args, **kwargs)); values[4] = 0
            return os.stat_result(values)
        patch.object(approved.os, "lstat", side_effect=root_uid).start()
        def snapshot(sha):
            if sha != release.BASE:
                raise ValueError("release is not installed code")
            return str(self.base)
        patch.object(approved, "snapshot", side_effect=snapshot).start()
        token = types.SimpleNamespace(installation_token=lambda p: "fixture", github=lambda *a: {})
        fetch = types.SimpleNamespace(tarball=lambda *a: contextlib.closing(self.archive()))
        self.resolved, self.checked = [], []
        self.rs = types.SimpleNamespace(installed_source=lambda: approved, LIBEXEC="/fixture",
             resolve=lambda *a, **k:self.resolved.append((a, k)), ci_gate_passed=lambda *a:self.checked.append(a),
             load=lambda name, path: token if name == "console_release_token" else fetch)
        self.adapter = release.ConsoleSource(self.rs)
        self.stack = {k:v for k,v in approved.manifest(str(self.base)).items()
                      if (k == "tofu/console" or k.startswith("tofu/console/")) and not release.bundle_path(k)}

    def archive(self, extra=(), omit=(), edits=None):
        buffer = io.BytesIO()
        entries = [(k, b"", "dir", 0o755) for k,v in self.stack.items() if v[0] == "dir"]
        entries += [("tofu/console/main.tf", b"# installed HCL", "file", 0o644)]
        entries += [(k,v,"file",0o644) for k,v in self.files.items()]
        entries += list(extra)
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            for name, data, kind, mode in entries:
                if name in omit: continue
                data = (edits or {}).get(name, data)
                item = tarfile.TarInfo("arcforgelabs-platform-" + release.RELEASE + "/" + name)
                item.mode = mode
                item.type = {"file":tarfile.REGTYPE,"dir":tarfile.DIRTYPE,"link":tarfile.SYMTYPE,"hardlink":tarfile.LNKTYPE,"fifo":tarfile.FIFOTYPE}[kind]
                item.linkname = "/outside"
                item.size = len(data) if kind == "file" else 0
                archive.addfile(item, io.BytesIO(data) if kind == "file" else None)
        buffer.seek(0)
        return buffer

    def test_3045_reader_is_separate_from_installed_authority(self):
        self.assertFalse(release.eligible(release.RELEASE_3045, "tofu/console"))
        with self.assertRaises(ValueError):
            release.checked_3045_bundle(self.archive(), self.stack)
        with patch.object(release, "RELEASE", release.RELEASE_3045):
            with self.assertRaises(ValueError):
                release.checked_3045_bundle(self.archive(), self.stack)

    def test_exact_bundle_preserves_installed_code_and_marker(self):
        dest = str(Path(self.temp.name, "job"))
        self.adapter.checkout(release.RELEASE, dest)
        self.assertEqual(approved.source_identity(dest), release.BASE)
        self.assertEqual(Path(dest,"scripts/owner.py").read_bytes(),b"installed code")
        self.assertFalse(Path(dest, release.PREFIX, "old.js").exists())
        self.assertEqual(Path(dest, release.PREFIX, "worker.js").read_bytes(),b"reviewed Worker")
        self.assertTrue(self.resolved and self.checked)
        with self.assertRaises(ValueError): approved.snapshot(release.RELEASE)
        self.assertFalse(any(Path(self.temp.name).glob("*.json")))

    def test_hcl_change_rejected_before_checkout(self):
        with self.assertRaisesRegex(ValueError,"infrastructure"):
            release.checked_bundle(self.archive(edits={"tofu/console/main.tf":b"provider injection"}),self.stack)

    def test_artifact_mutations_are_rejected(self):
        for edits, omit in [({next(iter(self.files)):b"different"},()), ({},(next(iter(self.files)),))]:
            with self.subTest(edits=edits,omit=omit), self.assertRaises(ValueError):
                release.checked_bundle(self.archive(edits=edits,omit=omit),self.stack)

    def test_links_special_executable_traversal_duplicates_rejected(self):
        for name,kind,mode in [(release.PREFIX+"/link","link",0o644), (release.PREFIX+"/hard","hardlink",0o644),
                               (release.PREFIX+"/fifo","fifo",0o644),(release.PREFIX+"/run","file",0o755),
                               (release.PREFIX+"/../escape","file",0o644),(next(iter(self.files)),"file",0o644)]:
            with self.subTest(name=name,kind=kind),self.assertRaises(ValueError):
                release.checked_bundle(self.archive(extra=[(name,b"x",kind,mode)]),self.stack)

    def test_copy_changes_outside_bundle_and_bundle_are_rejected(self):
        for name in ("scripts/owner.py","tofu/console/main.tf",release.PREFIX+"/worker.js"):
            dest=Path(self.temp.name,"job")
            if dest.exists():shutil.rmtree(dest)
            self.adapter.checkout(release.RELEASE,str(dest))
            (dest/name).write_bytes(b"changed")
            with self.subTest(name=name),self.assertRaises(ValueError):self.adapter.verify_job_copy(release.RELEASE,str(dest))

    def test_other_release_or_stack_uses_ordinary_installed_authority(self):
        for sha,stack in ((release.RELEASE,"tofu/customers"),("a"*40,"tofu/console")):
            self.assertIs(release.source(self.rs,sha,stack),approved)
            with self.assertRaises(ValueError):release.source(self.rs,sha,stack).snapshot(sha)

    def test_plan_accepts_only_worker_update_and_empty_postcheck(self):
        before = {"content_sha256":"a"*64, "content_file":"bundle/dist-worker/index.js",
                  "assets":{"directory":"bundle/dist", "asset_manifest_sha256":"b"*64,
                            "config":{"run_worker_first":["/*"]}},
                  "bindings":[{"name":"ACCESS_AUD", "text":"current-audience"}],
                  "compatibility_date":"2026-10-01"}
        after = copy.deepcopy(before)
        after["content_sha256"] = "12afab6b6fe5c310223bb164ea9ffb7f0a72271fb904e75d666f72d6bdf4180f"
        after["assets"]["asset_manifest_sha256"] = "c"*64
        valid = {"resource_changes":[{"address":'cloudflare_workers_script.console["console"]',
                 "change":{"actions":["update"],"before":before,"after":after,"after_unknown":{}}}]}
        with patch.object(apply,"CONSOLE_RELEASE_MODE",True):
            self.assertEqual(apply.counts(valid,"tofu/console"),(0,1))
            for field in ("bindings", "compatibility_date", "assets", "content_sha256", "unknown-binding", "unknown-config"):
                candidate = copy.deepcopy(valid)
                change = candidate["resource_changes"][0]["change"]
                if field == "bindings":change["after"]["bindings"][0]["text"] = "other-audience"
                elif field == "compatibility_date":change["after"][field] = "2026-12-01"
                elif field == "assets":change["after"]["assets"]["config"]["run_worker_first"] = []
                elif field == "content_sha256":change["after"][field] = "d"*64
                elif field == "unknown-binding":change["after_unknown"] = {"bindings":[{"text":True}]}
                else:change["after_unknown"] = {"assets":{"config":True}}
                with self.subTest(field=field),self.assertRaises(apply.Refused):
                    apply.counts(candidate,"tofu/console")
            self.assertEqual(apply.counts({"resource_changes":[]},"tofu/console"),(0,0))
            for plan in ({"resource_changes":[{"address":"other","change":{"actions":["update"]}}]},
                         {"resource_drift":[{}]}, {"output_changes":{"x":{"actions":["update"]}}}):
                with self.subTest(plan=plan),self.assertRaises(apply.Refused):apply.counts(plan,"tofu/console")

    def test_plan_refusal_names_the_failed_check_without_private_values(self):
        cases = [("errored", True), ("deferred_changes", [{"secret": "private-sentinel"}]),
                 ("output_changes", {"private-sentinel": {"actions": ["update"]}}),
                 ("resource_drift", [{"address": 'cloudflare_workers_script.console["console"]',
                    "change": {"before": {"startup_time_ms": 10, "private-sentinel": "old-secret"},
                               "after": {"startup_time_ms": 11, "private-sentinel": "new-secret"}}}]),
                 ("resource_drift", [{"address": "private-sentinel", "change": None}]),
                 ("resource_drift", True)]
        with patch.object(apply, "CONSOLE_RELEASE_MODE", True):
            for reason, value in cases:
                plan = provider_plan()
                plan[reason] = value
                with self.subTest(reason=reason, value=value), self.assertRaises(apply.Refused) as caught:
                    apply.counts(plan, "tofu/console")
                message = str(caught.exception)
                self.assertIn("effects: {", message)
                detail = json.loads(message.split(": ", 1)[1])
                self.assertEqual(detail[reason], True)
                self.assertNotIn("private-sentinel", message)
                self.assertNotIn("old-secret", message)
                self.assertNotIn("new-secret", message)
                if reason == "resource_drift" and isinstance(value, list) and value[0]["change"]:
                    self.assertEqual(detail["drift"], [{"resource": "console_worker",
                        "fields": ["startup_time_ms"], "other_fields": True}])

    def test_provider_metadata_reaches_saved_apply_but_settings_never_do(self):
        def run(plan):
            calls = []
            shown = iter([plan, {"resource_changes": []}])
            def tofu(dest, stack, *args, **kwargs):
                calls.append(args)
                return types.SimpleNamespace(stdout=json.dumps(next(shown)) if args[0] == "show" else "")
            with patch.object(apply, "tofu", side_effect=tofu), patch.object(apply, "CONSOLE_RELEASE_MODE", True), \
                    patch.object(apply, "SOURCE_SHA", release.RELEASE, create=True), \
                    patch.object(apply, "RS", types.SimpleNamespace(record=lambda *a: None)):
                try:
                    result = apply.run("tofu/console", (0, 1), self.temp.name)
                except apply.Refused:
                    self.assertFalse(any(args[0] == "apply" for args in calls))
                    raise
            return result, calls
        result, calls = run(provider_plan())
        self.assertEqual(result, 0)
        self.assertEqual([args for args in calls if args[0] == "apply"],
                         [("apply", "-input=false", "-no-color", apply.PLAN)])
        self.assertEqual(sum(args[0] == "plan" for args in calls), 2)
        # The provider can refresh an absent optional set as an empty set.
        # Only that representation change may reach the saved apply.
        for old, new in ((None, []), ([], None)):
            candidate = provider_plan()
            change = candidate["resource_changes"][0]["change"]
            change["before"]["tail_consumers"] = new
            prior = copy.deepcopy(change["before"])
            prior["tail_consumers"] = old
            candidate["resource_drift"] = [{"address": 'cloudflare_workers_script.console["console"]',
                "change": {"actions": ["update"], "before": prior,
                           "after": copy.deepcopy(change["before"]), "after_unknown": {}}}]
            with self.subTest(empty_drift=(old, new)):
                result, calls = run(candidate)
                self.assertEqual(result, 0)
                self.assertTrue(any(args[0] == "apply" for args in calls))
            for mutation in ("old_consumer", "new_consumer", "configured", "other_field",
                             "other_resource", "unknown", "missing_configuration", "disconnected",
                             "extra_drift", "wrong_action", "moved", "imported"):
                invalid = copy.deepcopy(candidate)
                row = invalid["resource_drift"][0]
                body = row["change"]
                if mutation == "old_consumer": body["before"]["tail_consumers"] = [{"service": "private-reader"}]
                elif mutation == "new_consumer": body["after"]["tail_consumers"] = [{"service": "private-reader"}]
                elif mutation == "configured":
                    invalid["configuration"]["root_module"]["resources"][0]["expressions"]["tail_consumers"] = {"constant_value": []}
                elif mutation == "other_field": body["before"]["bindings"][0]["text"] = "other-audience"
                elif mutation == "other_resource": row["address"] = "other"
                elif mutation == "unknown": body["after_unknown"] = {"tail_consumers": True}
                elif mutation == "missing_configuration": del invalid["configuration"]
                elif mutation == "disconnected": body["after"]["content_file"] = "other.js"
                elif mutation == "extra_drift": invalid["resource_drift"].append(copy.deepcopy(row))
                elif mutation == "wrong_action": body["actions"] = ["delete", "create"]
                elif mutation == "moved": row["previous_address"] = "other"
                else: body["importing"] = {"id": "other"}
                with self.subTest(empty_drift=(old, new), mutation=mutation), self.assertRaises(apply.Refused):
                    run(invalid)
        for field in ("annotations", "placement", "tail_consumers"):
            for mutation in ("configured", "existing", "new", "no_configuration"):
                candidate = provider_plan()
                change = candidate["resource_changes"][0]["change"]
                if mutation == "configured":
                    candidate["configuration"]["root_module"]["resources"][0]["expressions"][field] = {"constant_value": None}
                elif mutation == "existing":
                    change["before"][field] = [{"service": "private-log-reader"}]
                elif mutation == "new":
                    change["after"][field] = {"mode": "smart"}
                else:
                    del candidate["configuration"]
                with self.subTest(field=field, mutation=mutation), self.assertRaises(apply.Refused):
                    run(candidate)
        for mutation in ("binding", "unknown_binding", "unknown_field"):
            candidate = provider_plan()
            change = candidate["resource_changes"][0]["change"]
            if mutation == "binding":
                change["after"]["bindings"][0]["text"] = "changed-audience"
            elif mutation == "unknown_binding":
                change["after_unknown"]["bindings"] = True
            else:
                change["after_unknown"]["future_config"] = True
            with self.subTest(mutation=mutation), self.assertRaises(apply.Refused):
                run(candidate)


if __name__ == "__main__":unittest.main()
