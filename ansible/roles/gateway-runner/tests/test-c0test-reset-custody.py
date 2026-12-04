#!/usr/bin/env python3
"""Unused reset custody primitive: real openat/fsync/rename/flock, no providers.

Like the leak-guard harness, root uid/gid are substituted for unprivileged
fixtures. Only that metadata and fixed installation paths change; actual modes,
file descriptors, links, bounded JSON, bytes and persistence run unchanged.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[4]
SOURCE = (ROOT / "ansible/roles/gateway-runner/files/platform-tofu").read_text()
CODE = SOURCE.split("<<'C0TEST_RESET_RECORD'", 1)[1].split("\nC0TEST_RESET_RECORD", 1)[0]
SHA = "a" * 40
SHELF_ID = "b" * 40
CANARY = "never-export-reset-secret-14f910"


class Custody(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="reset-custody-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.source = self.base / "job/tree"
        self.slots = self.source / ".c0test-reset-custody"
        self.store = self.base / "private/plans"
        self.shelf = self.base / "releases" / SHELF_ID
        self.evaluator = self.base / "bin/tofu"
        for p in (self.slots, self.store, self.shelf, self.evaluator.parent):
            p.mkdir(parents=True, mode=0o700)
        for p in self.base.rglob("*"):
            if p.is_dir():
                p.chmod(0o700)
        self.put(self.evaluator, b"evaluator-bytes")
        self.owners = ("sbin/platform-tofu", "sbin/platform-reviewed-apply",
                       "sbin/platform-customer-gateway", "sbin/platform-role-self",
                       "sbin/mint-token", "libexec/platform-runner/platform-c0test-check-proof",
                       "libexec/platform-runner/c0test-check-projection.json")
        for name in self.owners:
            self.put(self.shelf / name, name.encode())
            selected = ("scripts/cloudflare/mint-token" if name == "sbin/mint-token" else
                        "ansible/roles/gateway-runner/files/" + Path(name).name)
            self.put(self.source / selected, name.encode())
        for name in ("customers/c0test.yaml", "tofu/customers/main.tf",
                     "tofu/customers/.terraform.lock.hcl", "tofu/modules/gateway-host/cloud-init.yaml.tftpl",
                     "tofu/customers/.terraform/providers/fixture-provider"):
            self.put(self.source / name, name.encode())
        self.put(self.slots / "host.tfplan", b"host-binary-" + CANARY.encode())
        self.put(self.slots / "module.tfplan", b"module-binary-" + CANARY.encode())
        self.put(self.slots / "host.json", json.dumps({"metadata": CANARY, "host": True}).encode())
        self.put(self.slots / "module.json", json.dumps({"metadata": CANARY, "module": True}).encode())
        self.put(self.slots / "state.json", json.dumps(dict(lineage="lineage", serial=4,
                    outputs={"root": {"value": CANARY, "type": "string", "sensitive": False}})).encode())
        self.context = dict(schema=1, target="c0test", scope="reset+purge", stack="tofu/customers",
                    workspace="default", old_id="110786270", old_ips=["192.0.2.1"], old_pin=["pin"],
                    proof_schema=1, capabilities=["host-binary", "module-proof-binary", "private-json", "full-state"])
        self.put(self.slots / "context.json", json.dumps(self.context).encode())
        self.lock_path = self.base / "customers.lock"
        self.put(self.lock_path, b"lock")
        self.lock = os.open(self.lock_path, os.O_RDWR)
        self.addCleanup(os.close, self.lock)
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.code = CODE.replace('ROOT = "/var/lib/platform-tofu-c0test-reset/plans"', 'ROOT = ' + repr(str(self.store)))
        self.code = self.code.replace('EVALUATOR = "/opt/platform-tools/bin/tofu"', 'EVALUATOR = ' + repr(str(self.evaluator)))
        self.code = self.code.replace('r"/opt/platform-tools/releases/[0-9a-f]{40}"',
                                     repr(re.escape(str(self.base / "releases")) + "/[0-9a-f]{40}"))
        # Scope-only metadata seam, not a production environment/config bypass.
        self.code = self.code.replace('require(s.st_uid == 0 and s.st_gid == 0)',
            'require((s.st_uid, s.st_gid) in ((0, 0), (os.getuid(), os.getgid())))')
        self.code = self.code.replace('if private else not s.st_mode & 0o022)',
            'if private else (not s.st_mode & 0o022 or (directory and s.st_uid == 0 and stat.S_IMODE(s.st_mode) == 0o1777)))')

    def put(self, path, raw):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        for parent in (path.parent, *path.parent.parents):
            if parent == self.base or self.base in parent.parents:
                parent.chmod(0o700)
        path.write_bytes(raw)
        path.chmod(0o600)

    def argv(self, op, ident="", **kwargs):
        return ["python3", "-I", "-", op, kwargs.get("sha", SHA),
                kwargs.get("shelf", str(self.shelf)), kwargs.get("floor", ""), ident,
                str(self.source), kwargs.get("tool", str(self.shelf / "sbin/platform-tofu")),
                kwargs.get("fd", str(self.lock)), str(self.base)]

    def run_op(self, op, ident="", code=None, ok=True, **kwargs):
        result = subprocess.run(self.argv(op, ident, **kwargs), input=code or self.code,
                    text=True, capture_output=True, pass_fds=(self.lock,), timeout=15,
                    env={"PATH": "/usr/bin:/bin"})
        output = result.stdout + result.stderr
        self.assertNotIn(CANARY, output)
        self.assertNotIn(hashlib.sha256(CANARY.encode()).hexdigest(), output)
        for folder in (self.slots, self.store / ident):
            if folder.is_dir():
                for p in folder.iterdir():
                    if p.is_file():
                        self.assertNotIn(hashlib.sha256(p.read_bytes()).hexdigest(), output)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertEqual(result.stderr, "platform-tofu: reset custody refused; no approval or retry granted\n")
        return result

    def create(self, code=None):
        ident = self.run_op("create", code=code).stdout.strip()
        self.assertRegex(ident, r"^[0-9a-f]{64}$")
        return ident

    def manifest(self, ident, mutate):
        p = self.store / ident / "manifest.json"
        value = json.loads(p.read_bytes())
        mutate(value)
        self.put(p, json.dumps(value).encode())

    def test_private_shell_variant_forwards_fixed_context(self):
        start = SOURCE.index("c0test_reset_saved_record() {")
        end = SOURCE.index("# Reuse the actual main resolver", start)
        functions = SOURCE[start:end].replace(CODE, self.code)
        script = self.base / "functions"
        script.write_text(functions)
        command = ('set -eu; umask 077; source "$1"; src="$2"; SELF="$3"; '
                   'PLATFORM_TOFU_STATE_LOCK="$4"; LOCK_DIR="$5"; '
                   'leak_guard_saved_record c0test-reset create "$6" "$7" "" ""')
        result = subprocess.run(["bash", "-c", command, "fixture", str(script),
                   str(self.source.parent), str(self.shelf / "sbin/platform-tofu"),
                   str(self.lock), str(self.base), SHA, str(self.shelf)],
                   text=True, capture_output=True, pass_fds=(self.lock,), timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"^[0-9a-f]{64}\n$")
        self.assertNotIn(CANARY, result.stdout + result.stderr)
        self.run_op("verify", result.stdout.strip())

    def test_lifecycle_fixed_exports_and_never_approval(self):
        ident = self.create()
        self.assertEqual(self.run_op("verify", ident).stdout, "")
        self.run_op("read-consumed", ident, ok=False)
        self.run_op("claim", ident)
        self.assertEqual((self.store / ident / "status").read_bytes(), b"applying\n")
        self.run_op("claim", ident, ok=False)
        self.run_op("verify", ident, ok=False)
        self.run_op("done", ident)
        result = json.loads(self.run_op("read-consumed", ident).stdout)
        self.assertEqual(result, dict(id=ident, status="applied", custody="consumed", approved=False))
        self.run_op("done", ident, ok=False)
        for p in (self.store / ident).iterdir():
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            self.assertEqual(p.stat().st_nlink, 1)

    def test_id_is_direct_random_not_digest_and_collision_is_exclusive(self):
        known = "37" * 32
        deterministic = self.code.replace('os.urandom(32).hex()', 'bytes.fromhex("' + known + '").hex()')
        self.assertEqual(self.create(deterministic), known)
        self.run_op("create", code=deterministic, ok=False)
        other = self.create()
        self.assertNotEqual(other, known)
        self.assertNotEqual(self.create(), other)
        self.assertIn('ident = os.urandom(32).hex()', CODE)

    def test_each_retained_slot_and_caller_context_swap_refuses(self):
        ident = self.create()
        for directory in (self.slots, self.store / ident):
            for name in ("host.tfplan", "module.tfplan", "host.json", "module.json", "state.json", "context.json"):
                with self.subTest(directory=directory.name, name=name):
                    p = directory / name
                    old = p.read_bytes()
                    self.put(p, old + b" ")
                    self.run_op("verify", ident, ok=False)
                    self.put(p, old)
        for first, second in (("host.tfplan", "module.tfplan"), ("host.json", "module.json")):
            p, q = self.store / ident / first, self.store / ident / second
            a, b = p.read_bytes(), q.read_bytes()
            self.put(p, b)
            self.put(q, a)
            self.run_op("claim", ident, ok=False)
            self.put(p, a)
            self.put(q, b)
        for kw in (dict(sha="c" * 40), dict(floor="c" * 40), dict(tool="/wrong/tool"),
                   dict(shelf=str(self.base / "releases" / ("c" * 40))), dict(fd="99999")):
            self.run_op("claim", ident, ok=False, **kw)
        self.run_op("verify", "../" + ident, ok=False)

    def test_source_provider_template_owner_evaluator_swaps_refuse(self):
        ident = self.create()
        paths = [p for p in self.source.rglob("*") if p.is_file() and self.slots not in p.parents]
        paths += [self.shelf / name for name in self.owners] + [self.evaluator]
        for p in paths:
            with self.subTest(path=str(p.relative_to(self.base))):
                raw = p.read_bytes()
                self.put(p, raw + b"changed")
                self.run_op("claim", ident, ok=False)
                self.put(p, raw)
        self.put(self.source / "tofu/customers/extra.tf", b"extra")
        self.run_op("claim", ident, ok=False)

    def test_mode_link_owner_parent_and_oversize_refusals(self):
        ident = self.create()
        for p in (self.store, self.store.parent, self.store / ident, self.slots,
                  self.store / ident / "host.tfplan", self.store / ident / "status"):
            old = p.stat().st_mode & 0o777
            p.chmod(0o755 if p.is_dir() else 0o644)
            self.run_op("verify", ident, ok=False)
            p.chmod(old)
        p = self.store / ident / "host.tfplan"
        raw = p.read_bytes()
        link = self.base / "link"
        os.link(p, link)
        self.run_op("verify", ident, ok=False)
        link.unlink()
        p.unlink()
        p.symlink_to(self.slots / "host.tfplan")
        self.run_op("verify", ident, ok=False)
        p.unlink()
        self.put(p, raw)
        # Actual fstat is used; simulate a wrong numeric owner without chown.
        bad = self.code.replace('s = os.fstat(fd)', 's = os.fstat(fd)\n    require(s.st_uid == 424242)')
        self.run_op("verify", ident, code=bad, ok=False)
        with p.open("wb") as stream:
            stream.truncate((32 << 20) + 1)
        self.run_op("verify", ident, ok=False)

    def test_strict_json_duplicates_nonfinite_types_and_bounds(self):
        for name in ("host.json", "module.json", "state.json", "context.json"):
            p = self.slots / name
            raw = p.read_bytes()
            for bad in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}',
                        b'[]', b'{', b'\xff', b'[' * 1500 + b'0' + b']' * 1500):
                with self.subTest(name=name, bad=bad[:30]):
                    self.put(p, bad)
                    self.run_op("create", ok=False)
            self.put(p, raw)
        for key, value in (("schema", True), ("proof_schema", True), ("scope", "reset"),
                           ("workspace", "box-c0test"), ("capabilities", []), ("approved", True)):
            context = dict(self.context, **{key: value})
            self.put(self.slots / "context.json", json.dumps(context).encode())
            self.run_op("create", ok=False)
        self.put(self.slots / "context.json", json.dumps(self.context).encode())
        for serial in (True, 1.0, -1, "1"):
            self.put(self.slots / "state.json", json.dumps(dict(lineage="x", serial=serial)).encode())
            self.run_op("create", ok=False)

    def test_expiry_consumed_old_custody_and_manifest_strictness(self):
        ident = self.create()
        self.run_op("claim", ident)
        self.manifest(ident, lambda b: b.update(created=b["created"] - 7200, expires=b["expires"] - 7200))
        self.run_op("done", ident, ok=False)
        self.evaluator.unlink()
        self.run_op("read-consumed", ident)
        self.run_op("claim", ident, ok=False)
        self.manifest(ident, lambda b: b.update(created=True))
        self.run_op("read-consumed", ident, ok=False)
        self.put(self.store / ident / "manifest.json", b'{"schema":1,"schema":1}')
        self.run_op("read-consumed", ident, ok=False)

    def test_partial_write_and_crash_never_publish_or_replay(self):
        failing = self.code.replace('stream.flush()', 'stream.flush()\n            raise OSError("fixture write failure")')
        self.run_op("create", code=failing, ok=False)
        self.assertTrue(all(p.name.startswith(".pending-") for p in self.store.iterdir()))
        self.assertTrue(list(self.store.iterdir()))
        ident = self.create()
        self.run_op("claim", ident, code=failing, ok=False)
        self.assertEqual((self.store / ident / "status").read_bytes(), b"ready\n")
        self.assertTrue((self.store / ident / "status.new").exists())
        self.run_op("claim", ident, ok=False)
        self.run_op("verify", ident, ok=False)

    def test_parallel_claim_has_only_one_winner(self):
        ident = self.create()
        children = [subprocess.Popen(self.argv("claim", ident), stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, pass_fds=(self.lock,),
                    env={"PATH": "/usr/bin:/bin"}) for _ in range(2)]
        for child in children:
            child.stdin.write(self.code)
            child.stdin.close()
            child.stdin = None
        results = [child.communicate(timeout=15) + (child.returncode,) for child in children]
        self.assertEqual(sorted(row[2] for row in results), [0, 1])
        self.assertEqual((self.store / ident / "status").read_bytes(), b"applying\n")
        self.run_op("claim", ident, ok=False)

    def test_expired_ready_future_creation_status_and_unheld_lock_refuse(self):
        ident = self.create()
        raw = (self.store / ident / "manifest.json").read_bytes()
        self.manifest(ident, lambda b: b.update(created=b["created"] - 7200, expires=b["expires"] - 7200))
        self.run_op("verify", ident, ok=False)
        self.run_op("claim", ident, ok=False)
        self.run_op("read-consumed", ident, ok=False)
        self.put(self.store / ident / "manifest.json", raw)
        self.manifest(ident, lambda b: b.update(created=b["created"] + 7200, expires=b["expires"] + 7200))
        self.run_op("claim", ident, ok=False)
        self.put(self.store / ident / "manifest.json", raw)
        self.put(self.store / ident / "status", b"approved\n")
        self.run_op("claim", ident, ok=False)
        self.put(self.store / ident / "status", b"ready\n")
        fcntl.flock(self.lock, fcntl.LOCK_UN)
        self.run_op("claim", ident, ok=False)
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.run_op("verify", ident)

    def test_fsync_rename_order_and_post_rename_crash_stays_consumed(self):
        trace = self.base / "io-trace"
        instrumentation = '''
_real_sync, _real_rename, _real_replace = os.fsync, os.rename, os.replace
def event(text):
    with open(TRACE, "a") as stream:
        stream.write(text + "\\n")
def sync(fd):
    event("sync:" + os.readlink("/proc/self/fd/" + str(fd)))
    return _real_sync(fd)
def rename(src, dst, **kw):
    event("rename:" + src + ":" + dst)
    return _real_rename(src, dst, **kw)
def replace(src, dst, **kw):
    event("replace:" + src + ":" + dst)
    result = _real_replace(src, dst, **kw)
    if CRASH:
        raise OSError("fixture crash after durable-intent rename")
    return result
os.fsync, os.rename, os.replace = sync, rename, replace
'''
        code = self.code.replace('try:\n    op, sha, shelf',
                    'TRACE = ' + repr(str(trace)) + '\nCRASH = False\n' + instrumentation + '\ntry:\n    op, sha, shelf')
        ident = self.create(code)
        events = trace.read_text().splitlines()
        rename_index = next(i for i, e in enumerate(events) if e.startswith("rename:"))
        self.assertTrue(events[rename_index - 1].startswith("sync:"))
        self.assertTrue(events[-1] == "sync:" + str(self.store))
        self.assertTrue(any(e.endswith("/manifest.json") for e in events[:rename_index]))
        trace.write_text("")
        self.run_op("claim", ident, code=code)
        events = trace.read_text().splitlines()
        self.assertEqual([e.split(":")[0] for e in events], ["sync", "sync", "replace", "sync"])
        self.assertTrue(events[0].endswith("/status.new"))
        self.assertTrue(events[-1].endswith("/" + ident))
        # A done failure after replace cannot turn applying back into ready.
        self.run_op("done", ident, code=code.replace('CRASH = False', 'CRASH = True'), ok=False)
        self.assertEqual((self.store / ident / "status").read_bytes(), b"applied\n")
        self.run_op("claim", ident, ok=False)
        self.run_op("read-consumed", ident)

    def test_capacity_never_evicts_and_no_public_dispatch_added(self):
        for n in range(32):
            (self.store / (".pending-" + str(n))).mkdir(mode=0o700)
        self.run_op("create", ok=False)
        self.assertEqual(len(list(self.store.iterdir())), 32)
        self.assertEqual(SOURCE.count('c0test_reset_saved_record "$@"'), 1)
        self.assertNotIn("reviewed=True", CODE)
        self.assertNotIn("approved=True", CODE)


if __name__ == "__main__":
    unittest.main()
