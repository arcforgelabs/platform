#!/usr/bin/env python3
"""Offline #1184 owner proof. Real files/parsers; replace provider/process boundaries.

Gate: exact Gandalf creates, preserved custody, and no apply before full-plan
validation. No fixture supplies the guard or cleanup being asserted.
"""
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import types
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch
from jinja2 import Template

FILES = Path(__file__).resolve().parent.parent / "files"
loader = importlib.machinery.SourceFileLoader("widgets", str(FILES / "platform-gateway-widgets"))
w = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(w)
SHA = "b" * 40
CIPHER = b'passphrase: ENC[AES256_GCM,synthetic]\nsops:\n  mac: ENC[AES256_GCM,synthetic]\n'
DNS = {"address": "cloudflare_dns_record.gandalf_widgets", "mode": "managed", "change": {
    "actions": ["create"], "after": {"name": "gandalf-widgets.arcforge.au", "type": "CNAME",
    "content": "6597e99e-3abb-4856-a430-f5b984eabc82.cfargotunnel.com", "proxied": True, "ttl": 1}}}
TUNNEL = {"address": "cloudflare_zero_trust_tunnel_cloudflared_config.gandalf", "mode": "managed", "change": {
    "actions": ["create"], "after": {"account_id": "fdc03af65091401927c0557d895df743",
    "tunnel_id": "6597e99e-3abb-4856-a430-f5b984eabc82", "source": "cloudflare", "config": {"ingress": [
        {"hostname": "gandalf.arcforge.au", "service": "http://127.0.0.1:19189", "origin_request": None},
        {"hostname": "gandalf-widgets.arcforge.au", "service": "http://127.0.0.1:19190", "origin_request": None},
        {"hostname": None, "service": "http_status:404", "origin_request": None}]}}}}
BUCKET = {"address": 'cloudflare_r2_bucket.state["gateway-widgets"]', "mode": "managed", "change": {
    "actions": ["create"], "after": {"account_id": "fdc03af65091401927c0557d895df743",
    "name": "arcforge-platform-tfstate-gateway-widgets", "location": "oc", "storage_class": "Standard"}}}


def plan(*rows):
    return {"resource_changes": [copy.deepcopy(row) for row in rows if row]}


def edge():
    """The stack's one good plan: Gandalf's tunnel rules and its widget name."""
    return plan(TUNNEL, DNS)


def exports(action):
    rows = [
        ("cloudflare_r2_bucket.box_exports", {"name": "arcforge-box-exports", "location": "oc", "storage_class": "Standard"}),
        ("cloudflare_r2_bucket_lifecycle.box_exports", {"bucket_name": "arcforge-box-exports", "rules": [{
            "id": "delete-after-2-days", "enabled": True, "conditions": {"prefix": ""},
            "delete_objects_transition": {"condition": {"type": "Age", "max_age": 172800, "date": None}},
            "abort_multipart_uploads_transition": {"condition": {"type": "Age", "max_age": 86400}},
            "storage_class_transitions": None,
        }]}),
    ]
    return plan(*({"address": address, "mode": "managed", "change": {"actions": [action], "after": {
        "account_id": "fdc03af65091401927c0557d895df743", "jurisdiction": "default", **values,
    }}} for address, values in rows))


class PlanGate(unittest.TestCase):
    def test_export_plan_rejects_partial_wrong_lifecycle_or_unrelated_effects(self):
        self.assertEqual(w.export_plan_count(exports("create")), 2)
        self.assertEqual(w.export_plan_count(exports("no-op"), empty=True), 0)
        def modified(fn):
            bad = exports("create")
            fn(bad["resource_changes"])
            return bad
        for bad in (exports("delete"), exports("update"), plan(),
                    modified(lambda r: r.pop(0)), modified(lambda r: r.append(r[0])),
                    modified(lambda r: r[0]["change"].update(actions=["delete", "create"])),
                    modified(lambda r: r[1]["change"].update(importing={"id": "other"})),
                    modified(lambda r: r[1].update(previous_address="old.resource")),
                    modified(lambda r: r[1]["change"].update(after_unknown={"rules": True})),
                    modified(lambda r: r[1]["change"]["after"].update(bucket_name="wrong")),
                    modified(lambda r: r[1]["change"]["after"]["rules"][0]["delete_objects_transition"]["condition"].update(max_age=86400)),
                    modified(lambda r: r[1]["change"]["after"]["rules"][0].pop("abort_multipart_uploads_transition")),
                    modified(lambda r: r.append(copy.deepcopy(BUCKET))),
                    {**exports("create"), "resource_drift": [BUCKET]},
                    {**exports("create"), "output_changes": {"unexpected": {"actions": ["create"]}}}):
            with self.subTest(bad=bad), self.assertRaises(w.Refused):
                w.export_plan_count(bad)

    def test_exact_create_then_no_change_and_reject_other_effects(self):
        for bootstrap, good in ((False, [TUNNEL, DNS]), (True, [BUCKET])):
            w.check_plan(plan(*good), bootstrap)
            w.check_plan(plan(*reversed(good)), bootstrap)
            w.check_plan(plan(), bootstrap, empty=True)
            variants = [plan(*good[:-1]), plan(*good, good[0]), {**plan(*good), "complete": False}, plan(),
                        plan(*good, {"address": "unrelated", "change": {"actions": ["update"]}})]
            for index in range(len(good)):
                def bad(change):
                    rows = copy.deepcopy(good); change(rows[index]); variants.append(plan(*rows))
                for actions in (["update"], ["delete"], ["create", "delete"], ["forget"]):
                    bad(lambda row: row["change"].update(actions=actions))
                for address in ('cloudflare_r2_bucket.state["wit"]', "cloudflare_dns_record.chat"):
                    bad(lambda row: row.update(address=address))
                bad(lambda row: row.update(previous_address="old.resource"))
                bad(lambda row: row["change"].update(importing={"id": "other"}))
                bad(lambda row: row["change"]["after"].update(account_id="other", name="other"))
            if not bootstrap:
                # The tunnel rules must be exactly chat, the sandbox and a 404, with nothing else set.
                for change in (lambda r: r.pop(), lambda r: r.append({"service": "http://127.0.0.1:22"}),
                               lambda r: r[0].update(service="http://127.0.0.1:19190"),
                               lambda r: r[0].update(hostname="other.arcforge.au"),
                               lambda r: r[1].update(origin_request={"no_tls_verify": True}),
                               lambda r: r.reverse()):
                    rows = copy.deepcopy(good); change(rows[0]["change"]["after"]["config"]["ingress"]); variants.append(plan(*rows))
                rows = copy.deepcopy(good); rows[0]["change"]["after"]["source"] = "local"; variants.append(plan(*rows))
            for bad_plan in variants:
                with self.subTest(bootstrap=bootstrap, bad=bad_plan), self.assertRaises(w.Refused):
                    w.check_plan(bad_plan, bootstrap)

    def test_root_arguments_never_admit_stack_path_counts_or_flags(self):
        for argv in (["plan", "main"], ["wit", SHA], ["apply", SHA, "1", "0"],
                     ["mint", SHA, "/tmp/key"], ["state-key", SHA, "tofu/other"], ["apply", SHA.upper()]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit):
                w.main(argv)

    def test_wrong_uid_and_secret_bearing_errors_are_safe(self):
        with patch.object(w.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
            w.main(["plan", SHA])
        def load(module):
            module.LOCK_DIR = "/tmp"
            def denied(*args, **kwargs):
                raise ValueError("synthetic-private-token")
            module.host_lock = denied
        output = io.StringIO()
        with patch.object(w.os, "geteuid", return_value=0), \
             patch.object(w.importlib.machinery.SourceFileLoader, "exec_module", side_effect=load), redirect_stderr(output):
            self.assertEqual(w.main(["plan", SHA]), 1)
        self.assertIn("ValueError", output.getvalue())
        self.assertNotIn("synthetic-private-token", output.getvalue())


class CustodyAndEffects(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("plan", "apply", "job", "keys"):
            (self.root / name).mkdir(mode=0o700)
        for name, value in (("SECRETS", self.root), ("JOB", self.root / "job"),
                            ("KEY", self.root / "keys/gateway-widgets.sops.yaml"),
                            ("RS", types.SimpleNamespace(PATH="/usr/bin:/bin"))):
            p = patch.object(w, name, value); p.start(); self.addCleanup(p.stop)
        # Production runs as root. Only observed ownership differs in this unprivileged fixture.
        original = os.fstat
        def owned(fd):
            values = list(original(fd)); values[4] = 0; return os.stat_result(values)
        p = patch.object(w.os, "fstat", side_effect=owned); p.start(); self.addCleanup(p.stop)
        self.calls = []

    def boundary(self, plans, fail=None):
        def run(argv, **kwargs):
            self.calls.append(argv)
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
            self.assertNotIn("TF_CLI_ARGS", kwargs["env"])
            if argv[1] == "new-state-key":
                return subprocess.CompletedProcess(argv, 0, stdout=CIPHER)
            out = json.dumps(plans.pop(0)).encode() if argv[3] == "show" else b""
            return subprocess.CompletedProcess(argv, 1 if argv[3] == fail else 0, stdout=out)
        return run

    def test_state_key_returns_same_pending_ciphertext_after_disconnect_and_preserves_installed(self):
        with patch.object(w.subprocess, "run", side_effect=self.boundary([])) as run:
            first = w.state_key(self.root)
            self.assertEqual(w.state_key(self.root), first)
            self.assertEqual(run.call_count, 1)
            w.exclusive(w.KEY, first)
            self.assertEqual(w.state_key(self.root), first)
            self.assertEqual(run.call_count, 1)
        self.assertEqual(first, CIPHER)
        w.KEY.unlink()
        pending = w.KEY.with_name("gateway-widgets.pending.sops.yaml")
        pending.write_bytes(b"")
        with patch.object(w.subprocess, "run") as run, self.assertRaises(w.Refused):
            w.state_key(self.root)
        run.assert_not_called()

    def test_private_file_rejects_symlink_and_public_mode(self):
        file = self.root / "unknown"; file.write_bytes(CIPHER); file.chmod(0o644)
        with self.assertRaises(w.Refused): w.private(file)
        link = self.root / "link"; link.symlink_to(file)
        with self.assertRaises(OSError): w.private(link)
        with self.assertRaises(FileExistsError): w.exclusive(file, b"overwrite")
        self.assertEqual(file.read_bytes(), CIPHER)

    def test_apply_validates_before_effect_then_requires_post_apply_no_change(self):
        for plans, fail, applied, pending in (([edge(), plan()], None, True, False),
                ([plan(BUCKET)], None, False, False), ([edge()], "apply", True, True),
                ([edge(), edge()], None, True, True)):
            self.calls = []
            marker = w.JOB / "apply.pending"
            if marker.exists(): marker.unlink()
            with patch.object(w.subprocess, "run", side_effect=self.boundary(plans, fail)):
                if applied and not pending:
                    w.stack_run(self.root, apply=True)
                else:
                    with self.assertRaises(w.Refused): w.stack_run(self.root, apply=True)
            self.assertEqual(any(c[3] == "apply" for c in self.calls), applied)
            self.assertEqual(marker.exists(), pending)
            if applied:
                self.assertEqual([c[3] for c in self.calls[:4]], ["init", "plan", "show", "apply"])

    def test_plan_uses_only_read_credentials_and_never_applies(self):
        with patch.object(w.subprocess, "run", side_effect=self.boundary([edge()])) as run:
            w.stack_run(self.root)
        self.assertTrue(all(call.kwargs["env"]["PLATFORM_WIDGETS_PLAN"] == "1" for call in run.call_args_list))
        self.assertFalse(any(c[3] == "apply" for c in self.calls))
        self.calls = []
        with patch.object(w.subprocess, "run", side_effect=self.boundary([plan(BUCKET)])):
            w.stack_run(self.root, bootstrap=True, apply=False)
        self.assertFalse(any(c[3] == "apply" for c in self.calls))
        self.assertFalse((w.JOB / "bootstrap-apply.pending").exists())

    def test_mints_separate_bucket_only_and_zone_only_keys_without_overwriting_existing_env(self):
        def attended(args):
            self.calls.append(args)
            path = Path(args[args.index("--env-file") + 1])
            w.exclusive(path, b"AWS_ACCESS_KEY_ID=synthetic-id\nAWS_SECRET_ACCESS_KEY=synthetic-s3\n"
                        if args[-1] == "s3" else b"CLOUDFLARE_API_TOKEN=synthetic-dns\n")
        with patch.object(w, "attended", side_effect=attended):
            w.mint_stack()
        self.assertEqual(len(self.calls), 4)
        for state, dns in zip(self.calls[::2], self.calls[1::2]):
            self.assertIn("--bucket", state); self.assertNotIn("--zone-name", state)
            self.assertIn("--zone-name", dns); self.assertNotIn("--bucket", dns)
            self.assertIn("arcforge.au", dns)
        before = (self.root / "plan/gateway-widgets.env").read_bytes()
        with patch.object(w, "attended") as mint, self.assertRaises(w.Refused): w.mint_stack()
        mint.assert_not_called()
        self.assertEqual((self.root / "plan/gateway-widgets.env").read_bytes(), before)

    def test_reconcile_reads_names_and_token_metadata_and_changes_nothing(self):
        name = "platform-1184-bootstrap-" + "a" * 32
        marker = w.JOB / "bootstrap.pending"
        w.exclusive(marker, json.dumps({"tokens": [name, name + "-state"], "ttl": "1h"}).encode())
        (w.JOB / "Odd Name").write_bytes(b"")
        rows = [{"name": name, "id": "c" * 32, "status": "active", "expires_on": "2026-11-14T03:45:00Z",
                 "allow_ip": ["194.195.127.214/32"], "value": "synthetic-private-token"},
                {"name": "platform-1184-bootstrap-strange", "id": "d" * 32, "status": "active", "expires_on": None, "allow_ip": None}]
        def tree():
            return sorted((p.name, p.read_bytes()) for p in w.JOB.iterdir())
        before = tree()
        for code, out, listed, want in ((0, json.dumps(rows).encode(), "ok", 0), (0, b"[]", "ok", 0), (1, b"", "failed", 1),
                                        (0, b"not json", "failed", 1),
                                        (0, json.dumps([{**rows[0], "id": "synthetic-private-token"}]).encode(), "failed", 1)):
            child = types.SimpleNamespace(pid=4242, returncode=code, communicate=lambda out=out: (out, None))
            printed, errors = io.StringIO(), io.StringIO()
            with patch.object(w.subprocess, "Popen", return_value=child) as popen, patch("sys.stdout", printed), redirect_stderr(errors):
                self.assertEqual(w.reconcile(), want)
            argv, kwargs = popen.call_args.args[0], popen.call_args.kwargs
            self.assertEqual(argv[1:], ["--job-approval", "list", "--prefix", "platform-1184-bootstrap"])
            self.assertEqual((kwargs["stdin"], kwargs["stderr"]), (subprocess.DEVNULL, subprocess.PIPE))
            report = json.loads(printed.getvalue())
            self.assertEqual(report["token_list"], listed)
            self.assertEqual(report["token_list_failure"], {"ok": None, "failed": "exit 1: no stderr line" if code else
                                                            "the list was not in the expected shape"}[listed])
            self.assertEqual(report["job_files"], ["bootstrap.pending"])
            self.assertEqual(report["unsafe_names"], 1)
            self.assertEqual(report["bootstrap_pending"], {"tokens": [name, name + "-state"], "ttl": "1h"})
            self.assertNotIn("synthetic-private-token", printed.getvalue() + errors.getvalue())
            self.assertIn("approval process 4242", errors.getvalue())
            if out == json.dumps(rows).encode():
                self.assertEqual([(t["name"], t["expected_shape"]) for t in report["tokens"]],
                                 [(name, True), ("platform-1184-bootstrap-strange", False)])
                self.assertEqual(set(report["tokens"][0]), {"name", "id", "status", "expires_on", "allow_ip", "expected_shape"})
            elif listed == "ok":
                self.assertEqual(report["tokens"], [])
            else:
                self.assertIsNone(report["tokens"])
            self.assertEqual(tree(), before)
        # A marker of another shape is never printed; every other mode still refuses while it is there.
        marker.unlink(); w.exclusive(marker, b'{"tokens": ["synthetic-private-token"], "ttl": "1h"}')
        child = types.SimpleNamespace(pid=1, returncode=0, communicate=lambda: (b"[]", None))
        printed = io.StringIO()
        with patch.object(w.subprocess, "Popen", return_value=child), patch("sys.stdout", printed), redirect_stderr(io.StringIO()):
            self.assertEqual(w.reconcile(), 0)
        self.assertEqual(json.loads(printed.getvalue())["bootstrap_pending"], "unreadable")
        self.assertNotIn("synthetic-private-token", printed.getvalue())
        for mode in ("state-key", "bootstrap-plan", "bootstrap", "mint", "plan", "apply"):
            with self.assertRaises(w.Refused):
                w.run(mode, str(self.root))

    def test_a_stopped_child_gives_a_safe_reason_and_never_a_key_or_an_id(self):
        key = "cfut_" + "S" * 40
        for code, stderr, want in ((1, b"mint-token: waiting\nmint-token: no approval within the time limit\n",
                                    "exit 1: mint-token: no approval within the time limit"),
                                   (2, ("mint-token: bad <token> " + key + "\n\n").encode(), "exit 2: mint-token: bad token (removed)"),
                                   (1, ("x" * 500 + " y").encode(), "exit 1: (removed) y"), (3, b"", "exit 3: no stderr line"),
                                   (1, None, "exit 1: no stderr line"), (1, b"a\xff b " + b"c " * 300, None)):
            got = w.failure_reason(code, stderr)
            if want:
                self.assertEqual(got, want)
            self.assertLessEqual(len(got), 210)
            self.assertNotIn(key, got)
            self.assertRegex(got, r"\Aexit [0-9]+: [A-Za-z0-9 .,:'()_-]+\Z")
        # attended() prints that reason and still stops the job.
        child = types.SimpleNamespace(pid=7, returncode=1, communicate=lambda: (None, b"mint-token: no approval within the time limit\n"))
        errors = io.StringIO()
        with patch.object(w.subprocess, "Popen", return_value=child), redirect_stderr(errors), self.assertRaises(w.Refused):
            w.attended(["revoke", "platform-1184-bootstrap-x", "--only-ip", w.IP])
        self.assertIn("attended revoke stopped (exit 1: mint-token: no approval within the time limit)", errors.getvalue())

    def test_clear_bootstrap_marker_clears_only_when_neither_token_can_work(self):
        name = "platform-1184-bootstrap-" + "a" * 32
        marker = w.JOB / "bootstrap.pending"
        body = json.dumps({"tokens": [name, name + "-state"], "ttl": "1h"}).encode()
        now = w.datetime(2026, 11, 14, 7, 0, tzinfo=w.timezone.utc)
        def row(n, status="active", expires="2026-11-14T03:45:00Z"):
            return {"name": n, "id": "c" * 32, "status": status, "expires_on": expires, "allow_ip": ["194.195.127.214/32"]}
        def clear(rows, code=0, extra=None, marker_body=body):
            for old in w.JOB.iterdir(): old.unlink()
            if marker_body is not None: w.exclusive(marker, marker_body)
            if extra: w.exclusive(w.JOB / extra, b"UNKNOWN=retained\n")
            child = types.SimpleNamespace(pid=9, returncode=code, communicate=lambda: (json.dumps(rows).encode(), b"mint-token: stop\n"))
            printed = io.StringIO()
            with patch.object(w.subprocess, "Popen", return_value=child) as popen, patch("sys.stdout", printed), redirect_stderr(io.StringIO()):
                result = w.clear_bootstrap_marker(now)
            # One read, the same as reconcile: never a revoke, a mint or a second child.
            self.assertEqual(popen.call_count, 1)
            self.assertEqual(popen.call_args.args[0][1:], ["--job-approval", "list", "--prefix", "platform-1184-bootstrap"])
            report = json.loads(printed.getvalue())
            self.assertEqual((result == 0, report["cleared"]), (not marker.exists() and marker_body is not None,) * 2)
            if extra: self.assertEqual((w.JOB / extra).read_bytes(), b"UNKNOWN=retained\n")
            return report["cleared"], report["why"]
        # Cleared: no token left, both past their expiry, or not active; a strange name is not this marker's.
        for rows in ([], [row(name), row(name + "-state")], [row(name, "disabled", "2099-01-01T00:00:00Z")],
                     [row(name), row("platform-1184-bootstrap-strange", expires="2099-01-01T00:00:00Z")]):
            self.assertEqual(clear(rows), (True, "neither token of the marker can still work"))
        # Kept: a token that can work, or any doubt about its expiry or status.
        for rows in ([row(name, expires="2026-11-14T07:00:01Z")], [row(name), row(name + "-state", expires="2099-01-01T00:00:00Z")],
                     [row(name, expires=None)], [row(name, status=None)], [row(name, expires="2026-11-14T03:45:00")]):
            cleared, why = clear(rows)
            self.assertFalse(cleared); self.assertIn("can still work", why)
        self.assertEqual(clear([], code=1), (False, "the token list failed"))
        self.assertEqual(clear([{"name": name}]), (False, "the token list failed"))
        self.assertEqual(clear([], marker_body=b'{"tokens": ["synthetic-private-token"], "ttl": "1h"}'),
                         (False, "bootstrap.pending is not in its one shape"))
        self.assertEqual(clear([], marker_body=None), (False, "no bootstrap.pending file"))
        for extra in ("bootstrap.env", "bootstrap-state.env", "Odd Name"):
            self.assertFalse(clear([], extra=extra)[0])
        # Another pending file is never removed, and it still blocks every other mode.
        self.assertTrue(clear([], extra="bootstrap-apply.pending")[0])
        self.assertTrue((w.JOB / "bootstrap-apply.pending").exists())
        with self.assertRaises(w.Refused):
            w.run("plan", str(self.root))

    def test_partial_mint_and_unknown_bootstrap_files_never_get_overwritten_or_retried(self):
        with patch.object(w, "attended", side_effect=w.Refused("uncertain")) as mint:
            with self.assertRaises(w.Refused): w.mint_stack()
            with self.assertRaises(FileExistsError): w.mint_stack()
            self.assertEqual(mint.call_count, 1)
        unknown = w.JOB / "bootstrap.env"
        w.exclusive(unknown, b"UNKNOWN=retained\n")
        with patch.object(w, "attended") as mint, self.assertRaises(w.Refused): w.bootstrap(self.root)
        mint.assert_not_called()
        self.assertEqual(unknown.read_bytes(), b"UNKNOWN=retained\n")

    def test_bootstrap_revoke_is_attempted_on_bad_plan_and_preserves_original_env(self):
        original = self.root / "apply/bootstrap.env"; w.exclusive(original, b"UNKNOWN=preserve\n")
        def attended(args):
            self.calls.append(args)
            if args[0] == "mint":
                path = Path(args[args.index("--env-file") + 1])
                w.exclusive(path, b"CLOUDFLARE_API_TOKEN=synthetic-admin\n" if args[-1] == "cf"
                            else b"AWS_ACCESS_KEY_ID=synthetic-id\nAWS_SECRET_ACCESS_KEY=synthetic-s3\n")
        with patch.object(w, "attended", side_effect=attended), \
             patch.object(w.subprocess, "run", side_effect=self.boundary([edge()])):
            with self.assertRaises(w.Refused): w.bootstrap(self.root)
        self.assertEqual([c[0] for c in self.calls[:2]], ["mint", "mint"])
        self.assertEqual([c[0] for c in self.calls[-2:]], ["revoke", "revoke"])
        self.assertFalse(any(len(c) > 3 and c[3] == "apply" for c in self.calls))
        self.assertEqual(original.read_bytes(), b"UNKNOWN=preserve\n")
        self.assertFalse((w.JOB / "bootstrap.env").exists())

    def test_bootstrap_success_and_revoke_uncertainty_remove_broad_secrets_but_keep_journal(self):
        for apply, revoke_fails in ((False, False), (True, False), (True, True)):
            self.calls = []
            def attended(args):
                self.calls.append(args)
                if args[0] == "mint":
                    w.exclusive(Path(args[args.index("--env-file") + 1]),
                                b"CLOUDFLARE_API_TOKEN=synthetic-admin\n" if args[-1] == "cf" else
                                b"AWS_ACCESS_KEY_ID=synthetic-id\nAWS_SECRET_ACCESS_KEY=synthetic-s3\n")
                elif revoke_fails:
                    raise w.Refused("synthetic-private-token")
            with patch.object(w, "attended", side_effect=attended), \
                 patch.object(w.subprocess, "run", side_effect=self.boundary([plan(BUCKET), plan()])):
                if revoke_fails:
                    with self.assertRaises(w.Refused): w.bootstrap(self.root, apply=apply)
                else:
                    w.bootstrap(self.root, apply=apply)
            self.assertEqual([c[0] for c in self.calls[-2:]], ["revoke", "revoke"])
            self.assertEqual(any(len(c) > 3 and c[3] == "apply" for c in self.calls), apply)
            self.assertFalse((w.JOB / "bootstrap.env").exists())
            self.assertFalse((w.JOB / "bootstrap-state.env").exists())
            self.assertEqual((w.JOB / "bootstrap.pending").exists(), revoke_fails)
            if revoke_fails:
                self.assertNotIn(b"synthetic-", (w.JOB / "bootstrap.pending").read_bytes())
                info = list(w.JOB.stat()); info[4] = 0
                with patch.object(Path, "lstat", return_value=os.stat_result(info)), \
                     patch.object(w, "mint_stack") as mint, self.assertRaises(w.Refused):
                    w.run("mint", self.root)
                mint.assert_not_called()

    def batch_child(self, approve=True, stop_at=None, say=b""):
        """A stand-in for `mint-token --job-approval batch`: its protocol, and the files a mint writes."""
        test = self
        class Child:
            pid = 4321
            def __init__(self, argv, **kwargs):
                test.assertEqual(argv[1:], ["--job-approval", "batch"])
                test.children.append(self)
                self.err = kwargs.get("stderr")
                self.steps, self.ran, self.out, self.closed, self.returncode = None, [], [], False, None
                self.stdin = self.stdout = self
            def write(self, data):
                if self.closed:
                    raise ValueError("closed")
                if self.steps is None:
                    self.steps = json.loads(data)
                    self.out.append(json.dumps({"batch_ready": len(self.steps)}) if approve else "")
                    return
                self.assertNext(data)
            def assertNext(self, data):
                test.assertEqual(data, b"next\n")
                step = self.steps[len(self.ran)]
                if len(self.ran) + 1 == stop_at:
                    self.err.write(say)
                    self.out.append("")
                    return
                self.ran.append(step)
                if step[0] == "mint":
                    w.exclusive(Path(step[step.index("--env-file") + 1]),
                                b"CLOUDFLARE_API_TOKEN=synthetic-admin\n" if step[-1] == "cf" else
                                b"AWS_ACCESS_KEY_ID=synthetic-id\nAWS_SECRET_ACCESS_KEY=synthetic-s3\n")
                self.out.append(json.dumps({"batch_step": len(self.ran), "of": len(self.steps), "done": step[0]}))
            def flush(self):
                pass
            def readline(self):
                return (self.out.pop(0) + "\n").encode() if self.out and self.out[0] else b""
            def close(self):
                self.closed = True
            def wait(self):
                self.returncode = 0 if approve and stop_at is None else 1
                return self.returncode
        self.children = []
        return Child

    def owned_job(self):
        info = list(w.JOB.stat()); info[4] = 0
        return patch.object(Path, "lstat", return_value=os.stat_result(info))

    def test_setup_makes_the_bucket_and_four_keys_under_one_listed_approval(self):
        stderr = io.StringIO()
        with patch.object(w.subprocess, "Popen", self.batch_child()), redirect_stderr(stderr), self.owned_job(), \
             patch.object(w.subprocess, "run", side_effect=self.boundary([plan(BUCKET), plan()])):
            w.run("setup", self.root)
        self.assertEqual(len(self.children), 1)
        steps = self.children[0].steps
        self.assertEqual(self.children[0].ran, steps)
        name = steps[0][1]
        self.assertRegex(name, r"^platform-1184-bootstrap-[0-9a-f]{32}$")
        self.assertEqual([s[:2] for s in steps], [
            ["mint", name], ["mint", name + "-state"], ["revoke", name], ["revoke", name + "-state"],
            ["mint", "platform-gateway-widgets-plan-state"], ["mint", "platform-gateway-widgets-plan"],
            ["mint", "platform-gateway-widgets-apply-state"], ["mint", "platform-gateway-widgets-apply"]])
        for step in steps[2:4]:
            self.assertEqual(step[2:], ["--only-ip", w.IP, "--missing-ok"])
        self.assertTrue(all(s[s.index("--ttl") + 1] == ("1h" if i < 2 else "90d") for i, s in enumerate(steps) if s[0] == "mint"))
        # The bucket is applied between the revokes' mints and the long-lived keys, and checked again after.
        self.assertTrue(any(len(c) > 3 and c[2] == "tofu/bootstrap" and c[3] == "apply" for c in self.calls))
        # Both env files are whole; no broad key, piece or marker is left.
        for kind in ("plan", "apply"):
            names = {l.split("=")[0] for l in (self.root / kind / "gateway-widgets.env").read_text().splitlines()}
            self.assertEqual(names, {"CLOUDFLARE_API_TOKEN", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"})
        self.assertEqual(sorted(os.listdir(w.JOB)), [])
        # The job prints one approval process and the whole list, in the client's form, and no key.
        lines = [l for l in stderr.getvalue().splitlines() if "approval" in l]
        self.assertEqual(lines[0], "platform-gateway-widgets: approval process 4321")
        self.assertEqual(len(lines), 9)
        self.assertEqual(lines[8], "platform-gateway-widgets: this one approval covers step 8 of 8: mint platform-gateway-widgets-apply")
        self.assertNotIn("synthetic-", stderr.getvalue())

    def test_export_storage_refuses_before_apply_and_replans_the_same_saved_plan_after_apply(self):
        for mode, plans, expected, pending in (
            ("plan", [exports("create")], ["init", "plan", "show"], False),
            ("apply", [exports("no-op")], ["init", "plan", "show"], False),
            ("apply", [exports("update")], ["init", "plan", "show"], False),
            ("apply", [exports("create"), exports("no-op")], ["init", "plan", "show", "apply", "plan", "show"], False),
            ("apply", [exports("create"), exports("create")], ["init", "plan", "show", "apply", "plan", "show"], True),
        ):
            self.calls.clear()
            refused = pending or plans[0] == exports("update")
            with self.subTest(mode=mode, refused=refused), patch.object(w.subprocess, "Popen", self.batch_child()), \
                 self.owned_job(), patch.object(w.RS, "record", create=True), redirect_stderr(io.StringIO()), \
                 patch.object(w.subprocess, "run", side_effect=self.boundary(plans)):
                if refused:
                    with self.assertRaises(w.Refused):
                        w.run("export-storage-" + mode, self.root, export=(9, SHA))
                else:
                    w.run("export-storage-" + mode, self.root, export=(9, SHA))
            self.assertEqual([call[3] for call in self.calls], expected)
            self.assertEqual(len(self.children), 1)
            steps = self.children[0].ran
            self.assertIn("Workers R2 Storage Read" if mode == "plan" else "Workers R2 Storage Write", steps[0])
            self.assertEqual([step[0] for step in steps], ["mint", "mint", "revoke", "revoke"])
            self.assertEqual(sorted(os.listdir(w.JOB)), ["bootstrap-apply.pending"] if pending else [])

    def test_setup_refuses_before_the_approval_and_never_runs_an_unlisted_step(self):
        w.exclusive(self.root / "apply/gateway-widgets.env", b"KEEP=1\n")
        with patch.object(w.subprocess, "Popen", self.batch_child()), self.owned_job(), \
             patch.object(w.subprocess, "run") as tofu, self.assertRaises(w.Refused):
            w.run("setup", self.root)
        self.assertEqual(self.children, []); tofu.assert_not_called()
        self.assertEqual((self.root / "apply/gateway-widgets.env").read_bytes(), b"KEEP=1\n")
        self.assertEqual(os.listdir(w.JOB), [])
        batch = w.Batch([["revoke", "a"], ["revoke", "b"]])
        with self.assertRaises(w.Refused):
            batch.step(["revoke", "b"])
        self.assertIsNone(batch.child)

    def test_setup_stops_with_no_key_left_when_the_approval_or_a_step_fails(self):
        for approve, stop_at in ((False, None), (True, 2), (True, 5)):
            with self.subTest(approve=approve, stop_at=stop_at):
                for name in os.listdir(w.JOB):
                    (w.JOB / name).unlink()
                with patch.object(w.subprocess, "Popen", self.batch_child(approve, stop_at)), redirect_stderr(io.StringIO()), \
                     self.owned_job(), patch.object(w.subprocess, "run", side_effect=self.boundary([plan(BUCKET), plan()])), \
                     self.assertRaises(w.Refused):
                    w.run("setup", self.root)
                child = self.children[0]
                self.assertTrue(child.closed)
                left = sorted(os.listdir(w.JOB))
                # The broad one-hour key files never stay; no long-lived env file is made.
                self.assertNotIn("bootstrap.env", left); self.assertNotIn("bootstrap-state.env", left)
                for kind in ("plan", "apply"):
                    self.assertFalse((self.root / kind / "gateway-widgets.env").exists())
                if stop_at == 5:
                    # The bucket is made and both one-hour tokens are ended; the first long-lived mint is uncertain.
                    self.assertEqual([s[0] for s in child.ran], ["mint", "mint", "revoke", "revoke"])
                    self.assertEqual(left, ["mint.pending"])
                else:
                    # The revokes could not run in this batch: the marker stays for the retry.
                    self.assertFalse(any(s[0] == "revoke" for s in child.ran))
                    self.assertEqual(left, ["bootstrap.pending"])
                    self.assertFalse(any(len(c) > 3 and c[3] == "apply" for c in self.calls))

    def test_a_stopped_batch_names_mint_token_s_last_line_and_never_a_value(self):
        say = b"mint-token: batch step 2 of 2: mint x\nmint-token: zone lookup did not return exactly the named account zone synthetic0123456789abcdefghij\n"
        stderr = io.StringIO()
        with patch.object(w.subprocess, "Popen", self.batch_child(True, 2, say)), redirect_stderr(stderr):
            batch = w.Batch([["revoke", "a"], ["revoke", "b"]])
            batch.step(["revoke", "a"])
            with self.assertRaises(w.Refused):
                batch.step(["revoke", "b"])
        self.assertIn("platform-gateway-widgets: the approved batch stopped at step 2 of 2 (revoke) "
                      "(exit 1: mint-token: zone lookup did not return exactly the named account zone (removed))",
                      stderr.getvalue())
        self.assertNotIn("synthetic", stderr.getvalue())

    def test_finish_mint_keeps_each_made_key_and_mints_only_the_missing_ones(self):
        # Run 2: the bucket key of plan was made, then the zone mint stopped.
        w.exclusive(w.JOB / "mint.pending", b"Deploy #1184\n")
        w.exclusive(w.JOB / "plan-state.env", b"AWS_ACCESS_KEY_ID=kept-id\nAWS_SECRET_ACCESS_KEY=kept-s3\n")
        out = io.StringIO()
        with patch.object(w.subprocess, "Popen", self.batch_child()), redirect_stderr(io.StringIO()), \
             self.owned_job(), patch.object(w.subprocess, "run") as tofu, patch("sys.stdout", out):
            self.assertEqual(w.run("finish-mint", self.root), 0)
        tofu.assert_not_called()
        self.assertEqual(len(self.children), 1)
        steps = self.children[0].steps
        self.assertEqual(self.children[0].ran, steps)
        self.assertEqual([s[:2] for s in steps], [
            ["revoke", "platform-gateway-widgets-plan"], ["mint", "platform-gateway-widgets-plan"],
            ["revoke", "platform-gateway-widgets-apply-state"], ["mint", "platform-gateway-widgets-apply-state"],
            ["revoke", "platform-gateway-widgets-apply"], ["mint", "platform-gateway-widgets-apply"]])
        for step in steps[0::2]:
            self.assertEqual(step[2:], ["--only-ip", w.IP, "--missing-ok"])
        self.assertEqual(steps[1::2], w.stack_mints()[1:])
        plan_env = (self.root / "plan/gateway-widgets.env").read_text()
        self.assertIn("AWS_SECRET_ACCESS_KEY=kept-s3", plan_env)  # the made key is kept, not minted again
        for kind in ("plan", "apply"):
            names = {l.split("=")[0] for l in (self.root / kind / "gateway-widgets.env").read_text().splitlines()}
            self.assertEqual(names, {"CLOUDFLARE_API_TOKEN", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"})
        self.assertEqual(os.listdir(w.JOB), [])
        report = json.loads(out.getvalue())
        self.assertEqual(report["kept"], ["plan-state.env"])
        self.assertEqual(report["written"], ["plan", "apply"])
        self.assertNotIn("kept-s3", out.getvalue())

    def test_finish_mint_with_plan_installed_mints_only_apply_and_a_stop_keeps_the_marker(self):
        w.exclusive(w.JOB / "mint.pending", b"Deploy #1184\n")
        w.exclusive(self.root / "plan/gateway-widgets.env", b"KEEP=1\n")
        w.exclusive(w.JOB / "apply-state.env", b"AWS_ACCESS_KEY_ID=a\nAWS_SECRET_ACCESS_KEY=b\n")
        with patch.object(w.subprocess, "Popen", self.batch_child(True, 2)), redirect_stderr(io.StringIO()), \
             self.owned_job(), self.assertRaises(w.Refused):
            w.run("finish-mint", self.root)
        self.assertEqual([s[:2] for s in self.children[0].steps],
                         [["revoke", "platform-gateway-widgets-apply"], ["mint", "platform-gateway-widgets-apply"]])
        self.assertEqual(sorted(os.listdir(w.JOB)), ["apply-state.env", "mint.pending"])
        self.assertFalse((self.root / "apply/gateway-widgets.env").exists())
        self.assertEqual((self.root / "plan/gateway-widgets.env").read_bytes(), b"KEEP=1\n")

    def test_remint_gives_both_cloudflare_keys_the_tunnel_right_and_keeps_the_state_keys(self):
        for kind in ("plan", "apply"):
            w.exclusive(self.root / kind / "gateway-widgets.env",
                        f"CLOUDFLARE_API_TOKEN=old-{kind}\nAWS_ACCESS_KEY_ID=kept-id\nAWS_SECRET_ACCESS_KEY=kept-{kind}\n".encode())
        out = io.StringIO()
        with patch.object(w.subprocess, "Popen", self.batch_child()), redirect_stderr(io.StringIO()), \
             self.owned_job(), patch.object(w.subprocess, "run") as tofu, patch("sys.stdout", out):
            self.assertEqual(w.run("remint", self.root), 0)
        tofu.assert_not_called()
        steps = self.children[0].steps
        self.assertEqual(self.children[0].ran, steps)
        self.assertEqual([s[:2] for s in steps], [
            ["revoke", "platform-gateway-widgets-plan"], ["mint", "platform-gateway-widgets-plan"],
            ["revoke", "platform-gateway-widgets-apply"], ["mint", "platform-gateway-widgets-apply"]])
        self.assertEqual(steps[1::2], [w.stack_mints()[1], w.stack_mints()[3]])
        for kind, step in zip(("plan", "apply"), steps[1::2]):
            right = "Read" if kind == "plan" else "Write"
            self.assertEqual(step[step.index("--account-perm") + 1], f"Cloudflare Tunnel {right}|Argo Tunnel {right}")
            self.assertIn(f"DNS {right}", step)
            env = (self.root / kind / "gateway-widgets.env").read_text()
            self.assertIn(f"AWS_SECRET_ACCESS_KEY=kept-{kind}", env)
            self.assertIn("CLOUDFLARE_API_TOKEN=synthetic-admin", env)
            self.assertNotIn("old-", env)
        self.assertEqual(os.listdir(w.JOB), [])
        self.assertNotIn("kept-", out.getvalue())
        self.assertNotIn("synthetic", out.getvalue())

    def test_remint_stops_with_its_marker_and_never_without_both_env_files(self):
        w.exclusive(self.root / "plan/gateway-widgets.env", b"CLOUDFLARE_API_TOKEN=old\n")
        with patch.object(w.subprocess, "Popen", self.batch_child()), self.owned_job(), self.assertRaises(Exception):
            w.run("remint", self.root)
        self.assertEqual(self.children, [])
        self.assertEqual(os.listdir(w.JOB), [])
        w.exclusive(self.root / "apply/gateway-widgets.env", b"CLOUDFLARE_API_TOKEN=old\n")
        with patch.object(w.subprocess, "Popen", self.batch_child(True, 2)), redirect_stderr(io.StringIO()), \
             self.owned_job(), self.assertRaises(w.Refused):
            w.run("remint", self.root)
        self.assertIn("remint.pending", os.listdir(w.JOB))
        self.assertEqual((self.root / "apply/gateway-widgets.env").read_bytes(), b"CLOUDFLARE_API_TOKEN=old\n")
        self.children = []
        with patch.object(w.subprocess, "Popen", self.batch_child()), self.owned_job(), self.assertRaises(w.Refused):
            w.run("remint", self.root)  # the marker blocks a retry before any approval
        self.assertEqual(self.children, [])

    def test_finish_mint_refuses_any_other_state_before_an_approval(self):
        cases = ([], ["bootstrap.pending", "mint.pending"], ["apply.pending", "mint.pending"],
                 ["mint.pending", "bootstrap.env"], ["mint.pending", "other.env"])
        for files in cases:
            with self.subTest(files=files):
                for name in os.listdir(w.JOB):
                    (w.JOB / name).unlink()
                for name in files:
                    w.exclusive(w.JOB / name, b"x\n")
                with patch.object(w.subprocess, "Popen", self.batch_child()), self.owned_job(), self.assertRaises(w.Refused):
                    w.run("finish-mint", self.root)
                self.assertEqual(self.children, [])
                self.assertEqual(sorted(os.listdir(w.JOB)), sorted(files))

    def test_setup_ends_the_tokens_of_an_earlier_run_and_runs_nothing_else(self):
        name = "platform-1184-bootstrap-" + "c" * 32
        w.exclusive(w.JOB / "bootstrap.pending", json.dumps({"tokens": [name, name + "-state"], "ttl": "1h"}).encode())
        out = io.StringIO()
        with patch.object(w.subprocess, "Popen", self.batch_child()), redirect_stderr(io.StringIO()), \
             self.owned_job(), patch.object(w.subprocess, "run") as tofu, patch("sys.stdout", out), self.assertRaises(w.Refused):
            w.run("setup", self.root)
        tofu.assert_not_called()
        self.assertEqual(self.children[0].ran, [["revoke", name, "--only-ip", w.IP, "--missing-ok"],
                                                ["revoke", name + "-state", "--only-ip", w.IP, "--missing-ok"]])
        self.assertEqual(os.listdir(w.JOB), [])
        self.assertEqual(json.loads(out.getvalue())["ended"], [name, name + "-state"])
        # A revoke that stops keeps the marker. Any other pending file, a key file or another shape: no approval at all.
        w.exclusive(w.JOB / "bootstrap.pending", json.dumps({"tokens": [name, name + "-state"], "ttl": "1h"}).encode())
        with patch.object(w.subprocess, "Popen", self.batch_child(True, 2)), redirect_stderr(io.StringIO()), \
             self.owned_job(), self.assertRaises(w.Refused):
            w.run("setup", self.root)
        self.assertEqual(os.listdir(w.JOB), ["bootstrap.pending"])
        for extra in ("mint.pending", "bootstrap.env"):
            w.exclusive(w.JOB / extra, b"x\n")
            with patch.object(w.subprocess, "Popen", self.batch_child()), self.owned_job(), self.assertRaises(w.Refused):
                w.run("setup", self.root)
            self.assertEqual(self.children, [])
            (w.JOB / extra).unlink()
        (w.JOB / "bootstrap.pending").write_bytes(json.dumps({"tokens": ["other-token", name], "ttl": "1h"}).encode())
        with patch.object(w.subprocess, "Popen", self.batch_child()), self.owned_job(), self.assertRaises(w.Refused):
            w.run("setup", self.root)
        self.assertEqual(self.children, [])


class IndependentGates(unittest.TestCase):
    def test_export_sources_must_be_private_and_allow_provider_execution(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(w, "EXPORT_SOURCE_DIR", Path(directory) / "source"):
            w.EXPORT_SOURCE_DIR.mkdir(mode=0o700)
            st = list(w.EXPORT_SOURCE_DIR.stat()); st[4] = 0
            with patch.object(Path, "lstat", return_value=os.stat_result(st)), \
                 patch.object(w.os, "statvfs", return_value=types.SimpleNamespace(f_flag=os.ST_NOEXEC)), \
                 self.assertRaisesRegex(w.Refused, "noexec mount"):
                w.export_source_dir()
            w.EXPORT_SOURCE_DIR.chmod(0o755)
            with self.assertRaisesRegex(w.Refused, "not root-only"):
                w.export_source_dir()

    def test_tofu_gate_admits_only_fixed_saved_plan_calls_and_no_workspace(self):
        source = (FILES / "platform-tofu").read_text()
        fn = source.split("# >>> widgets-args\n")[1].split("# <<< widgets-args")[0]
        read_args = ["plan", "-input=false", "-no-color", "-lock=false", "-out=widgets.tfplan"]
        for stack, read, allowed in (("tofu/gateway-widgets", "1", True), ("tofu/gateway-widgets", "", False),
                                     ("tofu/bootstrap", "1", False)):
            result = subprocess.run(["bash", "-c", fn + 'PLATFORM_WIDGETS_PLAN="$1"; shift; widgets_args "$@"', "x", read, stack, *read_args])
            self.assertEqual(result.returncode == 0, allowed)
        for stack in ("tofu/bootstrap", "tofu/gateway-widgets", "tofu/other", "tofu/../bootstrap"):
            for args in (("init", "-input=false", "-lockfile=readonly", "-no-color"),
                         ("plan", "-input=false", "-no-color", "-out=widgets.tfplan"),
                         ("show", "-json", "widgets.tfplan"), ("apply", "-input=false", "-no-color", "widgets.tfplan"),
                         ("apply", "-input=false", "-no-color", "/tmp/widgets.tfplan"),
                         ("plan", "-input=false", "-no-color", "-out=widgets.tfplan", "-target=x")):
                for workspace in ("", "box-x"):
                    result = subprocess.run(["bash", "-c", fn + 'workspace="$1"; shift; widgets_args "$@"', "x", workspace, stack, *args])
                    self.assertEqual(result.returncode == 0, stack in ("tofu/bootstrap", "tofu/gateway-widgets") and len(args) <= 4
                                     and "/tmp/widgets.tfplan" not in args and not workspace)

    def test_sudo_grants_no_aegis_or_direct_tofu_or_extra_arguments(self):
        template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
        for account in ("arc-operator", "aegis-operator"):
            text = template.render(ansible_managed="fixture", platform_cert_operator={"account": account})
            rules = [line.split("platform-gateway-widgets ", 1)[1] for line in text.splitlines() if "NOPASSWD: /usr/local/sbin/platform-gateway-widgets " in line]
            for args, exact in (("export-storage-plan " + SHA, True), ("export-storage-apply " + SHA, True),
                                ("export-storage-plan main", False), ("export-storage-apply " + SHA + " 2 0", False)):
                self.assertEqual(any(re.fullmatch(rule.strip("^$"), args) for rule in rules),
                                 exact and account == "arc-operator")
            for args in ("plan " + SHA, "apply " + SHA, "reconcile " + SHA, "clear-bootstrap-marker " + SHA, "setup " + SHA, "setup main", "setup " + SHA + " --retry",
                         "finish-mint " + SHA, "finish-mint main", "finish-mint " + SHA + " --force",
                         "plan main", "reconcile main", "reconcile " + SHA + " clear",
                         "clear-bootstrap-marker " + SHA + " --force", "clear-apply-marker " + SHA,
                         "mint " + SHA + " /tmp/key", "apply " + SHA + " 1 0",
                         "box-check " + SHA, "tunnel-cut " + SHA, "openclaw-cut " + SHA, "remint " + SHA, "remint main", "remint " + SHA + " --force"):
                got = any(re.fullmatch(rule.strip("^$"), args) for rule in rules)
                self.assertEqual(bool(got), account == "arc-operator" and args in ("plan " + SHA, "apply " + SHA, "reconcile " + SHA, "clear-bootstrap-marker " + SHA, "setup " + SHA, "finish-mint " + SHA,
                                                                                 "remint " + SHA))


if __name__ == "__main__":
    unittest.main()
