#!/usr/bin/env python3
"""Local worker contract, not VM/AppArmor acceptance.

Real temporary files exercise preservation, symlinks, modes and kernel metadata
reads. Root ownership, provider/sudo I/O and kernel loading are fixture boundaries.
The executable fake parser only reads stdin and returns fixed binary/name data;
it cannot parse real AppArmor rules or write/load host policy. No live commands,
packages, service action, secrets or network are used. No pre-fix worker existed.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

WORKER = Path(__file__).resolve().parent.parent / "files/c235hc-bwrap-profile-worker.py"
SERVER = "00000000-0000-0000-0000-000000000001"
BINARIES = {"bwrap": b"fixture bwrap policy\x00v1",
            "unpriv_bwrap": b"fixture unpriv_bwrap policy\x00v1"}
STOCK_DIGEST = "11d39094f044f0cda0febb3ad517b830301da6b2ce929664af09ee9e4dd264f9"


def structure_cases():
    # Expected maps/stages are independent fixtures, including known false refusals.
    good = b'profile unrelated /opt/example {\n}\nprofile helper {\n}\n'
    inventory = {"unrelated": "/opt/example", "helper": None}
    def body(rule):
        return b'profile unrelated /opt/example {\n' + rule + b'\n}\nprofile helper {\n}\n'
    def header(line):
        return line + b'\n}\nprofile helper {\n}\n'
    cases = [
        ("simple", good, inventory),
        ("preamble_abi", b'abi <abi/4.0>,\n' + good, inventory),
        ("assignments", b'@{ROOT}=/opt\n@{ROOT}+=/usr\n@{CHOICE}={bin,lib}\n' + good, inventory),
        ("quoted_header", header(b'profile "unrelated" "/opt/example" {'), inventory),
        ("flags", header(b'profile unrelated /opt/example flags=(attach_disconnected) {'), inventory),
        ("path_named", header(b'/opt/example {'), {"/opt/example": "/opt/example", "helper": None}),
        ("explicit_path", header(b'profile /opt/example flags=(attach_disconnected) {'),
         {"/opt/example": "/opt/example", "helper": None}),
        ("unattached_flags", header(b'profile unrelated flags=(attach_disconnected) {'),
         {"unrelated": None, "helper": None}),
        ("path_flags", header(b'/opt/example flags=(attach_disconnected) {'),
         {"/opt/example": "/opt/example", "helper": None}),
        ("body_braces_quotes_comments", body(b' # } profile evil /usr/bin/bwrap {\n'
             b' /{usr,etc}/** r, # {\n "@{ROOT}/{bin,lib}/**" r,\n "/opt/a#b" r,'), inventory),
        ("comment_escape_quote", body(b' /opt/file r, # \\ "'), inventory),
        ("tabs", body(b'\t/opt/file\tr,'), inventory),
        ("decode", good + b'\xff', "decode"),
        ("leftover_include", b'include <local/PRIVATE>\n' + good, "directive"),
        ("spaced_include_comment", b'# include PRIVATE comment\n' + good, "directive"),
        ("spaced_include", b' #  include <local/PRIVATE>\n' + good, "directive"),
        ("unicode_comment", b'# PRIVATE ' + chr(0x2603).encode() + b'\n' + good, "charset"),
        ("unicode_body_comment", body(b'/opt/file r, # PRIVATE ' + chr(0x2603).encode()), "charset"),
        ("unicode_quoted", body(('"/opt/PRIVATE' + chr(0x2603) + '" r,').encode()), "charset"),
        ("control", body(b'/opt/PRIVATE\x01 r,'), "charset"),
        ("escape", body(b'/opt/PRIVATE\\b r,'), "escape"),
        ("unclosed_quote", body(b'"/opt/PRIVATE r,'), "quote"),
        ("quoted_spaces_body", body(b'"/opt/PRIVATE space" r,'), "tokens"),
        ("quoted_spaces_assignment", b'@{ROOT}="/opt/PRIVATE space"\n' + good, "tokens"),
        ("quoted_spaces_attachment", header(b'profile unrelated "/opt/PRIVATE space" {'), "attachment"),
        ("assignment_pattern", b'@{ROOT}=/opt/PRIVATE$\n' + good, "pattern"),
        ("assignment_variable", b'@{ROOT}=@{1PRIVATE}\n' + good, "pattern"),
        ("assignment_missing_variable_end", b'@{ROOT}=@{PRIVATE\n' + good, "pattern"),
        ("assignment_negative_brace", b'@{ROOT}=/opt/PRIVATE}\n' + good, "pattern"),
        ("assignment_depth", b'@{ROOT}=/opt/' + b'{' * 33 + b'PRIVATE' + b'}' * 33 + b'\n' + good, "pattern"),
        ("unbalanced_pattern", body(b'/opt/{PRIVATE,x r,'), "pattern"),
        ("unsupported_flags", header(b'profile unrelated /opt/example flags=(complain) {'), "header_flags"),
        ("late_assignment", good + b'@{LATE}=/opt/PRIVATE\n', "header_assignment"),
        ("bare_flags", header("profile unrelated /opt/example (attach_disconnected) {".encode()), "header_flags"),
        ("spaced_flags", header("profile unrelated /opt/example flags = ( attach_disconnected ) {".encode()), "header_flags"),
        ("flag_list", header("profile unrelated /opt/example flags=(enforce,mediate_deleted) {".encode()), "header_flags"),
        ("invalid_flags", header("profile unrelated /opt/example flags=(PRIVATE) {".encode()), "header_flags"),
        ("empty_flags", header("profile unrelated /opt/example flags=() {".encode()), "header_flags"),
        ("conflicting_flags", header("profile unrelated /opt/example flags=(enforce,complain) {".encode()), "header_flags"),
        ("continued_header", header("profile unrelated\n /opt/example\n {".encode()), "header_continuation"),
        ("continued_flags", header("profile unrelated /opt/example flags=(".encode()), "header_continuation"),
        ("continued_path", header("/opt/PRIVATE".encode()), "header_continuation"),
        ("compact_empty", header("profile unrelated /opt/example {}".encode()), "header_compact"),
        ("compact_body", header("profile unrelated /opt/example { /opt/file r, }".encode()), "header_compact"),
        ("compact_multiple", header("profile unrelated {} profile helper {}".encode()), "header_compact"),
        ("compact_flags_precedence", header("profile unrelated /opt/example flags=(PRIVATE) {}".encode()), "header_compact"),
        ("condition", header("profile unrelated /opt/example xattrs=(user.PRIVATE=secret) {".encode()), "header_condition"),
        ("condition_flags_precedence", header("profile unrelated /opt/example xattrs=(user.PRIVATE=secret) flags=(complain) {".encode()), "header_condition"),
        ("unknown_header", header("PRIVATE unexpected tokens ??? {".encode()), "header"),
        ("quoted_flag_text", header("profile \"PRIVATE flags=(complain)\" extra tokens {".encode()), "header"),
        ("quoted_condition_text", header("profile \"PRIVATE xattrs=(user.secret=x)\" extra tokens {".encode()), "header"),
        ("quoted_brace_text", header("profile \"PRIVATE {}\" extra tokens {".encode()), "header"),
        ("malformed_flags", header("profile unrelated /opt/example flags=PRIVATE {".encode()), "header"),
        ("oversized_header", header(b"profile " + b"PRIVATE" * 1000), "header"),
        ("exotic_header", header("profile unrelated /opt/PRIVATE\u0000 flags=(complain) {".encode()), "charset"),
        ("unicode_header", header("profile PRIVATE /opt/☃ flags=(complain) {".encode()), "charset"),
        ("unclosed_header_quote", header("profile \"PRIVATE flags=(complain) {".encode()), "quote"),
        ("escaped_header", header("profile PRIVATE /opt/escape\\ flags=(complain) {".encode()), "escape"),
        ("protected_explicit_attachment", header("profile /opt/PRIVATE /usr/bin/bwrap {".encode()), "attachment"),
        ("namespace_name", header(b'profile :ns:PRIVATE /opt/example {'), "name"),
        ("qualified_name", header(b'profile extra//PRIVATE /opt/example {'), "name"),
        ("attachment_pattern", header(b'profile unrelated /opt/* {'), "attachment"),
        ("attachment_variable", header(b'profile unrelated @{PRIVATE} {'), "header"),
        ("attachment_parent", header(b'profile unrelated /opt/../usr/bin/bwrap {'), "attachment"),
        ("attachment_double_slash", header(b'profile unrelated /opt//example {'), "attachment"),
        ("attachment_trailing_slash", header(b'profile unrelated /opt/example/ {'), "attachment"),
        ("implicit_named", header(b'unrelated {'), "attachment"),
        ("path_and_attachment", header(b'profile /opt/example /opt/PRIVATE {'), "attachment"),
        ("body_abi", body(b'abi <abi/4.0>,'), "body_abi"),
        ("body_abi_invalid", body(b'abi PRIVATE'), "body_abi"),
        ("nested", body(b'profile PRIVATE /opt/private {\n}'), "body_construct"),
        ("hat", body(b'^PRIVATE {\n}'), "body_construct"),
        ("hat_keyword", body(b'hat PRIVATE {\n}'), "body_construct"),
        ("namespace", body(b'namespace PRIVATE {\n}'), "body_construct"),
        ("condition", body(b'if defined @{PRIVATE} {\n}'), "body_construct"),
        ("else", body(b'else {\n}'), "body_construct"),
        ("body_alias", body(b'alias /opt/PRIVATE -> /opt/other,'), "body_construct"),
        ("body_assignment", body(b'@{PRIVATE}=/opt/private'), "body_construct"),
        ("qualifier", body(b'audit {\n}'), "body_terminator"),
        ("terminator", body(b'/opt/PRIVATE r'), "body_terminator"),
        ("closing_brace_not_alone", body(b'} /opt/PRIVATE r,'), "body_brace"),
        ("qualifier_brace", body(b'audit {,'), "body_brace"),
        ("duplicate", good + b'profile unrelated /opt/PRIVATE {\n}\n', "duplicate"),
        ("empty", b'# PRIVATE empty\n', "end"),
        ("unclosed", b'profile PRIVATE /opt/private {\n', "end"),
    ]
    for count, expected in ((256, {"n" + str(i): None for i in range(256)}), (257, "limit")):
        cases.append(("profile_limit_" + str(count),
                      b''.join(('profile n%d {\n}\n' % i).encode() for i in range(count)), expected))
    return cases


class ProfileRepair(unittest.TestCase):
    def setUp(self):
        previous_umask = os.umask(0o022)
        self.addCleanup(os.umask, previous_umask)
        spec = importlib.util.spec_from_file_location("profile_worker", WORKER)
        self.worker = w = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(w)
        temp = tempfile.TemporaryDirectory(prefix="profile-contract-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.policy = self.root / "apparmor.d"
        for name in ("abi", "tunables", "local", "disable", "force-complain"):
            (self.policy / name).mkdir(parents=True, exist_ok=True)
        (self.policy / "abi/4.0").write_text("fixture abi\n")
        (self.policy / "tunables/global").write_text("fixture tunables\n")
        self.security = self.root / "security"
        (self.security / "policy/profiles").mkdir(parents=True)
        (self.security / "profiles").write_text("")
        self.global_paths = tuple(self.root / name for name in ("restrict", "clone"))
        for path in self.global_paths:
            path.write_text("1\n")
        self.binary_file = self.root / "bwrap"
        self.binary_file.write_text("fixture package-owned bwrap\n")
        self.binary_file.chmod(0o755)
        self.parser = self.root / "apparmor_parser"
        self.parser.write_text("#!" + sys.executable + "\n" + r'''import re, sys
binaries = {"bwrap": b"fixture bwrap policy\x00v1",
            "unpriv_bwrap": b"fixture unpriv_bwrap policy\x00v1",
            "unrelated": b"unrelated"}
source = sys.stdin.buffer.read()
if "--binary" in sys.argv:
    assert "--add" in sys.argv and source in binaries.values()
else:
    names = re.findall(rb"^profile (\w+) ", source, re.M)
    names = [name.decode() for name in names]
    assert names and all(name in binaries for name in names)
    if "--names" in sys.argv:
        print("\n".join(names))
    else:
        assert "--stdout" in sys.argv
        sys.stdout.buffer.write(b"".join(binaries[name] for name in names))
''')
        self.parser.chmod(0o755)
        w.POLICY, w.DEST = self.policy, self.policy / "bwrap-userns-restrict"
        w.SECURITY, w.PARSER, w.GLOBALS = self.security, str(self.parser), self.global_paths
        self.provider_id = SERVER
        self.hostname = "prod-gw-c235hc-01"
        self.ordinary = b"/usr/bin/bwrap\n1002\nunconfined\n"
        self.package_owner = b"bubblewrap: /usr/bin/bwrap\n"
        self.package_verify = b""
        self.capabilities = b""
        self.release = b'ID=ubuntu\nVERSION_ID="24.04"\n'
        self.enabled = b"Y\n"
        self.hash_policy = b"Y\n"
        self.export_binary = b"Y\n"
        self.parse_failure = False
        self.load_failure = False
        self.after_load = None
        self.pre_probe = (1, "loopback_setup_denied")
        self.post_probe = (0, "ok")
        self.loads = 0
        self.probes = 0
        self.load_order = []
        self.journal_reads = 0
        self.journal_message = ('apparmor="DENIED" operation="capable" '
                                'profile="unprivileged_userns" comm="bwrap" '
                                'capability=12 capname="net_admin"')
        self.journal_kind = "fresh"
        self.real_command = w.command
        self.real_read = w.read_bounded
        self.real_trusted = w.trusted
        real_lstat = Path.lstat
        ancestors = set(self.root.parents)

        def lstat(path, *args, **kwargs):
            result = list(real_lstat(path, *args, **kwargs))
            result[4:6] = [0, 0]  # ownership boundary, never chown a real file
            if path in ancestors:
                result[0] &= ~0o022  # fixture is not a production trust root
            return os.stat_result(result)

        def trust(path, directory=False):
            if str(path) == "/usr/bin/bwrap":
                path = self.binary_file
            return self.real_trusted(path, directory)

        def read(path, limit=1048576):
            if str(path) == "/etc/os-release":
                return self.release
            if path.parent == Path("/sys/module/apparmor/parameters"):
                return getattr(self, path.name)
            return self.real_read(path, limit)

        patches = [patch.object(Path, "lstat", lstat),
                   patch.object(w, "trusted", trust), patch.object(w, "read_bounded", read),
                   patch.object(w.os, "geteuid", return_value=0),
                   patch.object(w.os, "getegid", return_value=0),
                   patch.object(w.socket, "gethostname", side_effect=lambda: self.hostname),
                   patch.object(w.pwd, "getpwnam", return_value=types.SimpleNamespace(
                       pw_uid=1002, pw_dir="/home/openclaw")),
                   patch.object(w, "command", side_effect=self.dispatch),
                   patch.object(w, "probe", side_effect=self.probe, create=True)]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def dispatch(self, args, data=None, **kwargs):
        if args[0] == "/usr/bin/journalctl":
            self.journal_reads += 1
            self.assertEqual(kwargs, {"output_limit": 131072, "timeout": 5})
            start = next(arg.split("=@", 1)[1] for arg in args if arg.startswith("--since="))
            timestamp = int(start.replace(".", ""))
            if self.journal_kind == "timeout":
                raise subprocess.TimeoutExpired(args, 5)
            if self.journal_kind == "error":
                raise OSError("PRIVATE JOURNAL FAILURE")
            if self.journal_kind == "overflow":
                raise ValueError("precondition")
            if self.journal_kind == "empty":
                return b""
            if self.journal_kind == "malformed":
                return b"PRIVATE MALFORMED RECORD"
            if self.journal_kind == "stale":
                timestamp -= 1
            record = json.dumps({"__REALTIME_TIMESTAMP": str(timestamp),
                                 "MESSAGE": self.journal_message}).encode() + b"\n"
            return record * (129 if self.journal_kind == "too_many" else 1)
        if args[0] == str(self.parser):
            if self.parse_failure and "--binary" not in args:
                raise subprocess.CalledProcessError(1, args)
            result = self.real_command(args, data)
            if "--binary" in args:
                self.loads += 1
                name = next(name for name, binary in BINARIES.items() if binary == data)
                self.load_order.append(name)
                if self.load_failure == self.loads:
                    raise subprocess.TimeoutExpired(args, 15)
                self.add_profile(name, "<unknown>" if name == "bwrap" else "unpriv_bwrap")
                if self.loads == 2 and self.after_load:
                    self.after_load()
            return result
        if args[0] == "/usr/bin/cloud-init":
            return (self.provider_id + "\n").encode()
        if args[0] == "/usr/bin/dpkg-query":
            return self.package_owner
        if args[0] == "/usr/bin/dpkg":
            return self.package_verify
        if args[0] == "/usr/sbin/getcap":
            return self.capabilities
        if args[0] == "/usr/bin/sudo":
            return self.ordinary
        raise AssertionError("unexpected external command")

    def probe(self):
        self.probes += 1
        return self.post_probe if self.loads >= 2 else self.pre_probe

    def add_profile(self, name, attachment, mode="enforce", digest=None):
        path = self.security / "policy/profiles" / name.replace("/", "_")
        path.mkdir(exist_ok=True)
        for key, value in {"name": name, "mode": mode, "attach": attachment,
                           "raw_sha256": digest or hashlib.sha256(BINARIES.get(name, b"unrelated")).hexdigest()}.items():
            (path / key).write_text(value + "\n")
        rows = [(p.read_text().strip(), (p.parent / "mode").read_text().strip())
                for p in (self.security / "policy/profiles").rglob("name")]
        (self.security / "profiles").write_text("".join(n + " (" + m + ")\n" for n, m in rows))

    def run_worker(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = self.worker.main(SERVER)
        receipt = json.loads(output.getvalue())
        self.assertEqual(set(receipt), {"status", "profile_sha256", "prestate", "created", "probe_status", "stage"})
        self.assertEqual(receipt["profile_sha256"], STOCK_DIGEST)
        self.assertEqual(code, 0 if receipt["status"] == "ok" else 1)
        return receipt

    def assert_refused(self):
        receipt = self.run_worker()
        self.assertEqual(receipt["status"], "refused")
        self.assertFalse(receipt["created"])
        self.assertEqual(self.loads, 0)
        return receipt

    def test_apply_and_repeat_preserve_globals_source_and_loaded_profiles(self):
        self.assertEqual(hashlib.sha256(self.worker.PROFILE).hexdigest(), STOCK_DIGEST)
        globals_before = [p.read_bytes() for p in self.global_paths]
        self.add_profile("unrelated", "/usr/bin/example")
        receipt = self.run_worker()
        self.assertEqual(receipt, {"status": "ok", "profile_sha256": STOCK_DIGEST,
                                  "prestate": "absent/unprofiled", "created": True, "probe_status": "ok", "stage": "complete"})
        self.assertEqual(self.worker.DEST.read_bytes(), self.worker.PROFILE)
        self.assertEqual(stat.S_IMODE(self.worker.DEST.stat().st_mode), 0o644)
        inode = self.worker.DEST.stat().st_ino
        self.assertEqual(self.loads, 2)
        self.assertEqual(self.load_order, ["unpriv_bwrap", "bwrap"])
        self.pre_probe = (0, "ok")
        probes_before = self.probes
        repeat = self.run_worker()
        self.assertEqual(self.probes, probes_before + 1)
        self.assertEqual(repeat["status"], "ok")
        self.assertEqual(repeat["prestate"], "stock/stock_loaded")
        self.assertFalse(repeat["created"])
        self.assertEqual(self.loads, 2)
        self.assertEqual(self.worker.DEST.stat().st_ino, inode)
        self.assertEqual([p.read_bytes() for p in self.global_paths], globals_before)
        self.assertTrue((self.security / "policy/profiles/unrelated/name").exists())

    def test_exact_existing_source_can_load_without_replacement(self):
        self.worker.DEST.write_bytes(self.worker.PROFILE)
        inode = self.worker.DEST.stat().st_ino
        receipt = self.run_worker()
        self.assertEqual(receipt["status"], "ok")
        self.assertFalse(receipt["created"])
        self.assertEqual(self.worker.DEST.stat().st_ino, inode)

    def test_identity_package_path_context_and_os_refuse_before_write(self):
        cases = {"provider_id": "wrong-instance", "hostname": "wrong-host",
                 "ordinary": b"/home/openclaw/bin/bwrap\n1002\nunconfined\n",
                 "package_owner": b"other: /usr/bin/bwrap\n",
                 "package_verify": b"checksum mismatch\n", "capabilities": b"cap_net_admin=ep\n",
                 "release": b'ID=ubuntu\nVERSION_ID="22.04"\n', "enabled": b"N\n",
                 "hash_policy": b"N\n", "export_binary": b"N\n"}
        for key, value in cases.items():
            with self.subTest(key=key):
                previous = getattr(self, key)
                setattr(self, key, value)
                self.assert_refused()
                self.assertFalse(self.worker.DEST.exists())
                setattr(self, key, previous)

    def test_custom_source_and_symlink_are_preserved(self):
        self.worker.DEST.write_bytes(b"custom policy\n")
        self.assert_refused()
        self.assertEqual(self.worker.DEST.read_bytes(), b"custom policy\n")
        self.worker.DEST.unlink()
        target = self.root / "retained"
        target.write_bytes(b"retained\n")
        self.worker.DEST.symlink_to(target)
        self.assert_refused()
        self.assertTrue(self.worker.DEST.is_symlink())
        self.assertEqual(target.read_bytes(), b"retained\n")

    def test_local_custom_symlink_disabled_and_complain_refuse(self):
        for relative, kind in (("local/bwrap-userns-restrict", "custom"),
                               ("local/unpriv_bwrap", "symlink"),
                               ("disable/bwrap-userns-restrict", "symlink"),
                               ("force-complain/arbitrary", "symlink")):
            with self.subTest(relative=relative):
                path = self.policy / relative
                if kind == "symlink":
                    path.symlink_to(self.worker.DEST)
                else:
                    path.write_bytes(b"custom\n")
                self.assert_refused()
                self.assertFalse(self.worker.DEST.exists())
                path.unlink()

    def test_empty_local_includes_are_accepted_and_preserved(self):
        for name in ("bwrap-userns-restrict", "unpriv_bwrap"):
            (self.policy / "local" / name).touch()
        self.assertEqual(self.run_worker()["status"], "ok")
        self.assertEqual((self.policy / "local/unpriv_bwrap").read_bytes(), b"")

    def test_untrusted_include_and_package_binary_modes_refuse(self):
        for path in (self.policy / "tunables/global", self.binary_file):
            with self.subTest(path=path.name):
                mode = path.stat().st_mode
                path.chmod(0o777)
                self.assert_refused()
                path.chmod(stat.S_IMODE(mode))
        self.assertFalse(self.worker.DEST.exists())

    def test_loaded_partial_conflicting_and_alternative_attachment_refuse(self):
        cases = [("bwrap", "/usr/bin/bwrap", "enforce", "0" * 64),
                 ("bwrap", "/usr/bin/bwrap", "complain", None),
                 ("unpriv_bwrap", "unpriv_bwrap", "enforce", None),
                 ("alternate", "/usr/**", "enforce", None),
                 ("alternate", "/{usr/,}bin/bwrap", "enforce", None),
                 ("alternate", "<unknown>", "enforce", None)]
        for name, attach, mode, digest in cases:
            with self.subTest(name=name, attachment=attach, mode=mode):
                self.add_profile(name, attach, mode, digest)
                self.assert_refused()
                for path in (self.security / "policy/profiles").rglob("*"):
                    if path.is_file():
                        path.unlink()
                for path in (self.security / "policy/profiles").iterdir():
                    path.rmdir()
                (self.security / "profiles").write_text("")
        self.assertFalse(self.worker.DEST.exists())

    def test_captured_kernel_per_profile_hashes_and_unknown_bwrap_attachment(self):
        # Read-only Haven capture, 2026-12-07: stock parser outputs 7833 and
        # 6426 bytes. Each raw_sha256 equals its own compiled profile; the
        # 14259-byte concatenation has a DIFFERENT hash. No kernel is loaded.
        captured = {
            "bwrap": "fd49483251093b4721c3cc3b6d2e4f9d69542d4afeeec9fb0637aa1e0caf5a89",
            "unpriv_bwrap": "1123790bc7f84ab28eb8008d7c93a8bb6765f9b5b8f8f8858d51bca087ae463a",
        }
        self.add_profile("bwrap", "<unknown>", digest=captured["bwrap"])
        self.add_profile("unpriv_bwrap", "unpriv_bwrap", digest=captured["unpriv_bwrap"])
        self.assertEqual(self.worker.loaded_state(captured), "stock_loaded")
        wrong = dict.fromkeys(captured,
                              "f17402b41efccfec8324b8b9a55a5a30e0f09165a69807b4d5dbee3418344277")
        with self.assertRaises(ValueError):
            self.worker.loaded_state(wrong)
        # Correct names/modes and an opaque attachment do not substitute for
        # provenance. Normal compilation here returns different fixture bytes.
        self.worker.DEST.write_bytes(self.worker.PROFILE)
        self.pre_probe = (0, "ok")
        self.assert_refused()

    def test_names_without_proven_loaded_hash_or_matching_listing_refuse(self):
        self.worker.DEST.write_bytes(self.worker.PROFILE)
        self.add_profile("bwrap", "/usr/bin/bwrap")
        self.add_profile("unpriv_bwrap", "unpriv_bwrap")
        (self.security / "policy/profiles/bwrap/raw_sha256").unlink()
        self.assert_refused()
        (self.security / "policy/profiles/bwrap/raw_sha256").write_text(hashlib.sha256(BINARIES["bwrap"]).hexdigest())
        (self.security / "profiles").write_text("unknown (enforce)\n")
        self.assert_refused()

    def test_parser_failure_and_unobserved_failure_never_create_source(self):
        self.parse_failure = True
        self.assert_refused()
        self.parse_failure = False
        for result in ((0, "ok"), (1, "namespace_setup_denied"), ("timeout", "timeout")):
            with self.subTest(result=result):
                self.pre_probe = result
                self.assert_refused()
                self.assertFalse(self.worker.DEST.exists())

    def test_post_probe_failure_retains_created_source_as_uncertain(self):
        self.post_probe = (1, "loopback_setup_denied")
        receipt = self.run_worker()
        self.assertEqual(receipt["status"], "uncertain")
        self.assertTrue(receipt["created"])
        self.assertEqual(receipt["probe_status"], "failed")
        self.assertEqual(self.worker.DEST.read_bytes(), self.worker.PROFILE)
        self.assertEqual(self.loads, 2)

    def test_load_timeout_never_retries_or_unloads(self):
        self.load_failure = True
        receipt = self.run_worker()
        self.assertEqual(receipt["status"], "uncertain")
        self.assertTrue(receipt["created"])
        self.assertEqual(self.loads, 1)
        self.assertTrue(self.worker.DEST.exists())

    def test_second_add_failure_preserves_first_profile_without_retry_or_unload(self):
        self.load_failure = 2
        receipt = self.run_worker()
        self.assertEqual(receipt["status"], "uncertain")
        self.assertTrue(receipt["created"])
        self.assertEqual(self.loads, 2)
        self.assertFalse((self.security / "policy/profiles/bwrap/name").exists())
        self.assertTrue((self.security / "policy/profiles/unpriv_bwrap/name").exists())
        self.assertEqual(self.load_order, ["unpriv_bwrap", "bwrap"])
        attachments = [p.read_text().strip() for p in
                       (self.security / "policy/profiles").rglob("attach")]
        self.assertNotIn("/usr/bin/bwrap", attachments)
        self.assertEqual(self.worker.DEST.read_bytes(), self.worker.PROFILE)

    def test_global_change_after_load_is_uncertain_and_never_restored(self):
        self.after_load = lambda: self.global_paths[0].write_text("0\n")
        receipt = self.run_worker()
        self.assertEqual(receipt["status"], "uncertain")
        self.assertEqual(self.global_paths[0].read_text(), "0\n")
        self.assertTrue(self.worker.DEST.exists())

    def test_parser_cannot_add_an_unexpected_profile(self):
        self.parser.write_text("#!" + sys.executable + "\nprint(\"bwrap\\nunpriv_bwrap\\nunexpected\")\n")
        self.assert_refused()
        self.assertFalse(self.worker.DEST.exists())

    def test_unexpected_post_write_error_still_returns_uncertain_json(self):
        def fail():
            raise RuntimeError("private fixture path/output must not escape")
        self.after_load = fail
        receipt = self.run_worker()
        self.assertEqual(receipt["status"], "uncertain")
        self.assertTrue(receipt["created"])
        self.assertEqual(self.loads, 2)

    def test_only_supported_global_tuple_can_activate(self):
        for values in (("0", "0"), ("0", "1"), ("1", "0"), ("2", "1")):
            with self.subTest(values=values):
                for path, value in zip(self.global_paths, values):
                    path.write_text(value + "\n")
                self.assert_refused()
                self.assertEqual(self.probes, 0)
                self.assertFalse(self.worker.DEST.exists())

    def test_preflight_requires_one_fresh_relevant_denial_without_export(self):
        for kind in ("empty", "stale", "malformed", "timeout", "error", "overflow", "too_many"):
            with self.subTest(kind=kind):
                self.journal_kind = kind
                probes, reads = self.probes, self.journal_reads
                receipt = self.assert_refused()
                self.assertEqual(receipt["probe_status"], "loopback_setup_denied")
                self.assertEqual(self.probes, probes + 1)
                self.assertEqual(self.journal_reads, reads + 1)
                self.assertFalse(self.worker.DEST.exists())

    def test_wrong_audit_subject_profile_operation_and_capability_refuse(self):
        original = self.journal_message
        for old, new in (('comm="bwrap"', 'comm="codex"'),
                         ('profile="unprivileged_userns"', 'profile="unrelated"'),
                         ('apparmor="DENIED"', 'apparmor="ALLOWED"'),
                         ('operation="capable"', 'operation="file_open"'),
                         ('capname="net_admin"', 'capname="sys_admin"'),
                         ('capability=12', 'capability=21')):
            with self.subTest(field=old):
                self.journal_message = original.replace(old, new)
                self.assert_refused()
                self.assertFalse(self.worker.DEST.exists())

    def test_fresh_userns_rejection_also_supports_preflight(self):
        self.journal_message = ('apparmor="DENIED" operation="userns_create" '
                                'profile="unconfined" comm="bwrap"')
        self.assertEqual(self.run_worker()["status"], "ok")
        self.assertEqual(self.probes, 2)
        self.assertEqual(self.journal_reads, 1)

    def test_disjoint_glob_and_brace_prefixes_preserve_unrelated_profiles(self):
        for attachment in ("/opt/example/{bin,lib}/**", "/usr/lib/example/**",
                           "/usr/sbin/example[0-9]"):
            with self.subTest(attachment=attachment):
                self.assertTrue(self.worker.disjoint_attachment(attachment))
        for attachment in ("/{usr/,}bin/bwrap", "/usr/bin/*", "/usr/{bin,sbin}/bwrap",
                           "@{EXE}", "<unknown>"):
            self.assertFalse(self.worker.disjoint_attachment(attachment))
        self.add_profile("unrelated", "/opt/example/{bin,lib}/**")
        self.assertEqual(self.run_worker()["status"], "ok")

    def stock_man_fixture(self):
        source = self.policy / "usr.bin.man"
        data = (WORKER.parent.parent / "tests/fixtures/man-db-usr.bin.man").read_bytes()
        source.write_bytes(data)
        for include in ("abstractions/base", "abstractions/consoles", "local/usr.bin.man"):
            path = self.policy / include
            path.parent.mkdir(exist_ok=True)
            path.write_text("# fixture include" + chr(10))
        self.assertEqual(hashlib.sha256(data).hexdigest(), self.worker.MAN_SOURCE_SHA256)
        names = list(self.worker.MAN_NAMES)
        binaries = {name: ("fixture stock man " + name).encode() for name in names}
        for name in names:
            self.add_profile(name, "<unknown>", digest=hashlib.sha256(binaries[name]).hexdigest())
        # Model only the parser boundary; this cannot parse or load policy.
        lines = data.splitlines(keepends=True)
        preamble = b"".join(lines[:4])
        sections = {preamble + b"".join(lines[4:55]): names[0],
                    preamble + b"".join(lines[55:85]): names[2],
                    preamble + b"".join(lines[85:]): names[1]}
        original = self.worker.command
        def command(args, input_data=None, **kwargs):
            if input_data == data or input_data in sections:
                emitted = names if input_data == data else [sections[input_data]]
                if "--names" in args:
                    return ("\n".join(emitted) + "\n").encode()
                self.assertIn("--stdout", args)
                return b"".join(binaries[name] for name in emitted)
            return original(args, input_data, **kwargs)
        return source, data, names, binaries, command

    def test_pinned_stock_man_proves_all_three_profiles_and_preserves_load_order(self):
        source, data, names, binaries, command = self.stock_man_fixture()
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.worker.loaded_state({}), "unprofiled")
            self.assertEqual(self.probes, 0)
            self.assertEqual(self.loads, 0)
            self.assertEqual(self.run_worker()["status"], "ok")
        self.assertEqual(source.read_bytes(), data)
        self.assertEqual(self.load_order, ["unpriv_bwrap", "bwrap"])

    def test_pinned_stock_man_complete_load_hash_is_exact(self):
        source, data, names, binaries, command = self.stock_man_fixture()
        complete_digest = hashlib.sha256(b"".join(binaries[n] for n in names)).hexdigest()
        for name in names:
            path = self.security / "policy/profiles" / name.replace("/", "_") / "raw_sha256"
            path.write_text(complete_digest)
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.worker.loaded_state({}), "unprofiled")
        self.assertEqual(self.loads, 0)
        self.assertEqual(self.probes, 0)
        # Another section's hash never proves the requested profile.
        path = self.security / "policy/profiles" / names[0].replace("/", "_") / "raw_sha256"
        path.write_text(hashlib.sha256(binaries[names[1]]).hexdigest())
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_source_hash")

    def test_pinned_stock_man_rejects_inventory_binary_and_loaded_hash_mismatch(self):
        source, data, names, binaries, original = self.stock_man_fixture()
        cases = ("extra", "missing", "duplicate", "section", "recombine", "empty")
        for case in cases:
            def command(args, input_data=None, **kwargs):
                if input_data == data and "--names" in args:
                    changed = {"extra": names + ["PRIVATE"], "missing": names[:-1],
                               "duplicate": [names[0], names[0], names[2]]}
                    if case in changed:
                        return ("\n".join(changed[case]) + "\n").encode()
                if input_data != data and input_data and b"/usr/bin/man {" in input_data:
                    if case == "section" and "--names" in args:
                        return b"PRIVATE\n"
                    if case == "empty" and "--stdout" in args:
                        return b""
                if case == "recombine" and input_data == data and "--stdout" in args:
                    return b"PRIVATE EXTRA BINARY"
                return original(args, input_data, **kwargs)
            with self.subTest(case=case), patch.object(self.worker, "command", side_effect=command):
                receipt = self.assert_refused()
                if case in ("extra", "missing", "duplicate"):
                    self.assertEqual(receipt["stage"],
                                     "loaded_policy_source_names_stock_inventory")
                self.assertNotIn("PRIVATE", json.dumps(receipt))
                self.assertEqual(self.probes, 0)
        for name in names:
            path = self.security / "policy/profiles" / name.replace("/", "_") / "raw_sha256"
            old = path.read_bytes()
            path.write_text("0" * 64)
            with self.subTest(name=name), patch.object(self.worker, "command", side_effect=original):
                self.assertEqual(self.assert_refused()["stage"], "loaded_policy_source_hash")
            path.write_bytes(old)
        self.assertFalse(self.worker.DEST.exists())

    def test_pinned_stock_man_preserves_source_custody_and_alias_guards(self):
        source, data, names, binaries, command = self.stock_man_fixture()
        with self.assertRaises(ValueError):
            self.worker.compile_stock_man(data + b"# changed\n", [], names)
        source.chmod(0o666)
        with patch.object(self.worker, "command", side_effect=command):
            self.assert_refused()
        source.chmod(0o644)
        (self.policy / "tunables/global").write_text("alias /usr/bin/man -> /usr/bin/bwrap,\n")
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_closure_alias")
        self.assertEqual(self.probes, 0)
        self.assertFalse(self.worker.DEST.exists())

    def complete_fixture(self, source=None, expanded=None, names=None, target="unrelated"):
        source = source or (b'profile unrelated /opt/example {\n}\n'
                            b'profile helper {\n}\n')
        expanded = expanded or source
        names = names or ["unrelated", "helper"]
        path = self.policy / "example"
        path.write_bytes(source)
        binary = b"fixture complete original load buffer\x00"
        self.add_profile(target, "<unknown>", digest=hashlib.sha256(binary).hexdigest())
        original = self.worker.command
        def command(args, data=None, **kwargs):
            if data in (source, expanded) and "--binary" not in args:
                if "--preprocess" in args:
                    return expanded
                if "--names" in args:
                    return ("\n".join(names) + "\n").encode()
                if "--stdout" in args:
                    return binary
            return original(args, data, **kwargs)
        return source, expanded, binary, command

    def test_complete_top_level_disjoint_accept(self):
        source, expanded, binary, command = self.complete_fixture()
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.run_worker()["status"], "ok")
        self.assertEqual(self.load_order, ["unpriv_bwrap", "bwrap"])

    def test_complete_unattached_helper_accept(self):
        source, expanded, binary, command = self.complete_fixture(target="helper")
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.run_worker()["status"], "ok")
        self.assertEqual(self.load_order, ["unpriv_bwrap", "bwrap"])

    def test_complete_full_buffer_not_member_hash(self):
        source, expanded, binary, command = self.complete_fixture()
        hash_path = self.security / "policy/profiles/unrelated/raw_sha256"
        hash_path.write_text(hashlib.sha256(b"fixture member bytes only").hexdigest())
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_complete_hash")

    def test_complete_path_named_profile_accept(self):
        source = b'/opt/example {\n}\nprofile helper {\n}\n'
        source, expanded, binary, command = self.complete_fixture(
            source, names=["/opt/example", "helper"], target="/opt/example")
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.run_worker()["status"], "ok")

    def test_complete_flags_without_explicit_attachment_accept(self):
        cases = ((b"profile helper", "helper"),
                 (b"/opt/example", "/opt/example"),
                 (b"profile /opt/example", "/opt/example"))
        for header, target in cases:
            with self.subTest(header=header):
                source = bytes([10]).join((header + b" flags=(attach_disconnected) {",
                                          b"}", b"profile other {", b"}", b""))
                source, expanded, binary, command = self.complete_fixture(
                    source, names=[target, "other"], target=target)
                with patch.object(self.worker, "command", side_effect=command):
                    self.worker.prove_unknown_attachment(target, hashlib.sha256(binary).hexdigest())

    def test_complete_unrelated_include_inventory_does_not_shadow_target(self):
        source, expanded, binary, original = self.complete_fixture()
        unrelated = bytes([10]).join((b"include <local/unused>",
                    b"profile first /opt/first {", b"}",
                    b"profile second /opt/second {", b"}", b""))
        (self.policy / "00-unrelated").write_bytes(unrelated)
        (self.policy / "local/unused").write_text("# fixture include" + chr(10))
        def command(args, data=None, **kwargs):
            if data == unrelated and "--names" in args:
                return bytes([10]).join((b"first", b"second", b""))
            return original(args, data, **kwargs)
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.run_worker()["status"], "ok")
        self.assertEqual(self.load_order, ["unpriv_bwrap", "bwrap"])

    def test_complete_duplicate_structural_header_refuse(self):
        source = b'profile unrelated /opt/example {\n}\nprofile unrelated /opt/other {\n}\n'
        source, expanded, binary, command = self.complete_fixture(source)
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_complete_structure_duplicate")

    def test_complete_include_introduced_header_accept(self):
        source = b'include <local/group>\n'
        expanded = b'profile unrelated /opt/example {\n}\nprofile helper {\n}\n'
        (self.policy / "local/group").write_bytes(expanded)
        source, expanded, binary, command = self.complete_fixture(source, expanded)
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.run_worker()["status"], "ok")

    def test_complete_body_braces_quotes_comments_and_preamble_accept(self):
        source = (b'@{ROOT}=/opt\n@{CHOICE}={bin,lib}\n'
                  b'profile unrelated /opt/example flags=(attach_disconnected) {\n'
                  b' # } profile evil /usr/bin/bwrap {\n'
                  b' /{usr,etc}/** r, # {\n'
                  b' "@{ROOT}/{bin,lib}/**" r,\n'
                  b' "/opt/a#b" r,\n}\nprofile helper {\n}\n')
        source, expanded, binary, command = self.complete_fixture(source)
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.run_worker()["status"], "ok")

    def test_complete_rejects_nested_header_then_top_level_bwrap_target(self):
        source = (b'profile outer /opt/outer {\n'
                  b' profile unrelated /opt/safe {\n }\n}\n'
                  b'profile unrelated /usr/bin/bwrap {\n}\n')
        source, expanded, binary, command = self.complete_fixture(source, names=["outer", "unrelated"])
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_complete_structure_body_construct")

    def test_complete_structure_stages_privacy_and_no_effects(self):
        for label, expanded, expected in structure_cases():
            with self.subTest(case=label):
                if isinstance(expected, dict):
                    self.assertEqual(self.worker.complete_source_map(expanded), expected)
                    continue
                source, expanded, binary, command = self.complete_fixture(expanded=expanded)
                before = {p.relative_to(self.root): p.read_bytes()
                          for p in self.root.rglob("*") if p.is_file()}
                with patch.object(self.worker, "command", side_effect=command):
                    receipt = self.assert_refused()
                self.assertEqual(receipt, {
                    "status": "refused", "profile_sha256": STOCK_DIGEST,
                    "prestate": "unknown", "created": False, "probe_status": "not_run",
                    "stage": "loaded_policy_complete_structure_" + expected})
                self.assertEqual(self.probes, 0)
                self.assertEqual(self.journal_reads, 0)
                self.assertFalse(self.worker.DEST.exists())
                self.assertEqual(before, {p.relative_to(self.root): p.read_bytes()
                                         for p in self.root.rglob("*") if p.is_file()})

    def test_complete_structure_acceptance_invariant_against_82f0a530(self):
        revision = "82f0a5304eee93bd0378188caccbd3dda460afac"
        relative = "ansible/roles/gateway-runner/files/c235hc-bwrap-profile-worker.py"
        result = subprocess.run(["git", "show", revision + ":" + relative],
                                cwd=WORKER.parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            self.skipTest("Pinned git baseline unavailable in this checkout")
        self.assertEqual(hashlib.sha256(result.stdout).hexdigest(),
                         "f03c7ad418bc2a6e37aeeceb9866cfcb8d5b3ae9f276d30749f83c41db4a48bd")
        baseline = types.ModuleType("baseline_worker")
        exec(compile(result.stdout, "git:82f0a530", "exec"), baseline.__dict__)
        binary = b"fixture complete original load buffer\x00"
        for label, expanded, expected in structure_cases():
            traces = []
            for worker in (baseline, self.worker):
                with self.subTest(case=label, worker=worker.__name__):
                    if isinstance(expected, dict):
                        self.assertEqual(worker.complete_source_map(expanded), expected)
                    else:
                        with self.assertRaises(ValueError):
                            worker.complete_source_map(expanded)
                    trace = []
                    def command(args, data=None, **kwargs):
                        trace.append((args, data, kwargs))
                        if "--preprocess" in args:
                            return expanded
                        if "--names" in args:
                            return ("\n".join(expected) + "\n").encode()
                        if "--stdout" in args:
                            return binary
                        self.fail("Unexpected command")
                    with patch.object(worker, "command", side_effect=command):
                        args = (b"original source", ["fixture-parser", "--skip-kernel-load"],
                                list(expected) if isinstance(expected, dict) else ["unrelated", "helper"],
                                next(iter(expected)) if isinstance(expected, dict) else "unrelated",
                                hashlib.sha256(binary).hexdigest())
                        if isinstance(expected, dict):
                            worker.prove_complete_source(*args)
                        else:
                            with self.assertRaises(worker.PolicyInspectionFailure):
                                worker.prove_complete_source(*args)
                    traces.append(trace)
            self.assertEqual(traces[0], traces[1], label)
        self.assertEqual(self.probes, 0)
        self.assertEqual(self.loads, 0)
        self.assertFalse(self.worker.DEST.exists())

    def test_complete_structure_nested_failures_are_fixed_or_generic(self):
        source, expanded, binary, command = self.complete_fixture()
        for stage in ("loaded_policy_complete_structure_header",
                      "loaded_policy_complete_structure_/PRIVATE/name:7",
                      "loaded_policy_complete_structure_header_PRIVATE",
                      "loaded_policy_complete_hash", ["PRIVATE"], None):
            expected = (stage if stage == "loaded_policy_complete_structure_header"
                        else "loaded_policy_complete_structure")
            error = self.worker.PolicyInspectionFailure(stage)
            with self.subTest(stage=stage), patch.object(self.worker, "command", side_effect=command), \
                    patch.object(self.worker, "complete_source_map", side_effect=error):
                receipt = self.assert_refused()
                self.assertEqual(receipt["stage"], expected)
                self.assertNotIn("PRIVATE", json.dumps(receipt))
                self.assertEqual(self.probes, 0)
                self.assertFalse(self.worker.DEST.exists())
        with patch.object(self.worker, "command", side_effect=command), \
                patch.object(self.worker, "complete_source_map", side_effect=OSError("PRIVATE")):
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_complete_structure")

    def test_complete_binding_rejects_any_bwrap_attachment(self):
        source = b'profile unrelated /opt/example {\n}\nprofile helper /usr/bin/bwrap {\n}\n'
        source, expanded, binary, command = self.complete_fixture(source)
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_complete_binding")

    def test_complete_inventory_member_hash_preprocess_and_equivalence_refuse(self):
        source, expanded, binary, original = self.complete_fixture(
            expanded=b'# expanded\nprofile unrelated /opt/example {\n}\nprofile helper {\n}\n')
        for case, stage in (("duplicate", "inventory"), ("missing", "inventory"),
                            ("member", "member"), ("expanded_duplicate", "inventory"),
                            ("expanded_mismatch", "inventory"), ("preprocess", "preprocess"),
                            ("leftover_include", "structure_directive"), ("different", "equivalence"),
                            ("empty", "equivalence"), ("compile", "equivalence"),
                            ("hash", "hash")):
            def command(args, data=None, **kwargs):
                if data == source and "--names" in args:
                    if case == "duplicate": return b'unrelated\nunrelated\n'
                    if case == "missing": return b'unrelated\nextra\n'
                    if case == "member": return b'helper\nextra\n'
                if data == expanded and "--names" in args:
                    if case == "expanded_duplicate": return b'unrelated\nunrelated\n'
                    if case == "expanded_mismatch": return b'unrelated\nextra\n'
                if data == source and "--preprocess" in args:
                    if case == "preprocess": raise ValueError("PRIVATE PREPROCESS OUTPUT")
                    if case == "leftover_include": return b'include <local/group>\n' + expanded
                if data == expanded and "--stdout" in args and case == "different":
                    return b"different expanded bytes"
                if data == source and "--stdout" in args:
                    if case == "empty": return b""
                    if case == "compile": raise ValueError("undefined variable PRIVATE")
                return original(args, data, **kwargs)
            hash_path = self.security / "policy/profiles/unrelated/raw_sha256"
            hash_path.write_text(("0" * 64 if case == "hash" else hashlib.sha256(binary).hexdigest()) + "\n")
            with self.subTest(case=case), patch.object(self.worker, "command", side_effect=command):
                receipt = self.assert_refused()
                self.assertEqual(receipt["stage"], "loaded_policy_complete_" + stage)
                self.assertNotIn("PRIVATE", json.dumps(receipt))
                self.assertEqual(self.probes, 0)

    def test_complete_closure_alias_and_custody_still_refuse(self):
        source, expanded, binary, command = self.complete_fixture(
            b'include <local/group>\nprofile unrelated /opt/example {\n}\nprofile helper {\n}\n')
        included = self.policy / "local/group"
        included.write_text('alias /opt/example -> /usr/bin/bwrap,\n')
        with patch.object(self.worker, "command", side_effect=command):
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_closure_alias")
            included.write_text('# no aliases\n')
            included.chmod(0o666)
            self.assertEqual(self.assert_refused()["stage"], "loaded_policy_closure_custody")

    def unknown_source(self, attachment="/opt/example/{bin,lib}/**"):
        source = self.policy / "example"
        source.write_text('include <tunables/global>\nprofile unrelated "' + attachment +
                          '" flags=(attach_disconnected) {\n}\n')
        self.add_profile("unrelated", "<unknown>")
        return source

    def test_opaque_unrelated_attachment_needs_trusted_matching_compiled_source(self):
        source = self.unknown_source()
        self.assertEqual(self.run_worker()["status"], "ok")
        self.assertTrue(source.exists())
        self.assertEqual(self.load_order, ["unpriv_bwrap", "bwrap"])

    def test_opaque_source_name_refusals_are_fixed_and_effect_free(self):
        source_data = self.unknown_source().read_bytes()
        original = self.worker.command
        cases = (("command", None), ("decode", b"\xff"),
                 ("empty", b""),
                 ("mismatch", b"PRIVATE-PROFILE\n"))
        for suffix, output in cases:
            def command(args, data=None, **kwargs):
                if "--names" in args and data == source_data:
                    if output is None:
                        raise ValueError("PRIVATE PARSER ERROR")
                    return output
                return original(args, data, **kwargs)
            with self.subTest(suffix=suffix, output=output), patch.object(
                    self.worker, "command", side_effect=command):
                receipt = self.assert_refused()
            self.assertEqual(receipt["stage"], "loaded_policy_source_names_" + suffix)
            self.assertNotIn("PRIVATE", json.dumps(receipt))
            self.assertEqual(self.loads, 0)
            self.assertEqual(self.probes, 0)
            self.assertFalse(self.worker.DEST.exists())

    def test_opaque_source_wrong_hash_overlap_and_untrusted_include_refuse(self):
        source = self.unknown_source()
        hash_path = self.security / "policy/profiles/unrelated/raw_sha256"
        original_hash = hash_path.read_bytes()
        hash_path.write_text("0" * 64)
        self.assert_refused()
        hash_path.write_bytes(original_hash)
        source.write_text('profile unrelated "/usr/bin/*" {\n}\n')
        self.assert_refused()
        self.unknown_source()
        (self.policy / "tunables/global").chmod(0o666)
        self.assert_refused()
        self.assertFalse(self.worker.DEST.exists())

    def test_opaque_source_unsupported_include_and_multiple_profiles_refuse(self):
        source = self.unknown_source()
        original = source.read_text()
        for include in ('include </tmp/not-trusted>\n', 'include <../outside>\n',
                        'include <@{variable}>\n', 'abi </tmp/not-trusted>,\n',
                        '# include </tmp/not-trusted>\n',
                        'alias /opt/example/ -> /usr/bin/,\n',
                        'profile hidden { include </tmp/not-trusted> }\n'):
            source.write_text(include + original)
            self.assert_refused()
        source.write_text(original + 'profile bwrap /opt/other {\n}\n')
        self.assert_refused()

    def test_opaque_source_nested_include_provenance_and_bounds(self):
        source = self.unknown_source()
        (self.policy / "tunables/global").write_text('include <local/nested>\n')
        nested = self.policy / "local/nested"
        nested.write_text("# trusted include\n")
        self.assertEqual(self.worker.loaded_state({}), "unprofiled")
        nested.chmod(0o666)
        self.assert_refused()
        nested.chmod(0o644)
        nested.write_bytes(b"x" * 262145)
        self.assert_refused()
        nested.write_text('include if exists <local/writable/missing>\n')
        writable = self.policy / "local/writable"
        writable.mkdir()
        writable.chmod(0o777)
        self.assert_refused()
        self.assertTrue(source.exists())

    def test_opaque_unquoted_brace_attachment_and_unrelated_symlink(self):
        source = self.unknown_source()
        source.write_text('profile unrelated /opt/example/{bin,lib}/** {\n}\n')
        (self.policy / "unrelated-link").symlink_to("/tmp/never-read")
        self.assertEqual(self.run_worker()["status"], "ok")

    def test_loaded_policy_metadata_failure_has_fixed_stage_without_private_text(self):
        original = self.worker.read_bounded
        def read(path, limit=1048576):
            if path == self.security / "profiles":
                raise PermissionError("PRIVATE PROFILE PATH AND OUTPUT")
            return original(path, limit)
        with patch.object(self.worker, "read_bounded", side_effect=read):
            receipt = self.assert_refused()
        self.assertEqual(receipt["stage"], "loaded_policy_metadata")
        self.assertNotIn("PRIVATE", json.dumps(receipt))
        self.assertEqual(self.probes, 0)

    def test_opaque_source_refusal_substages_preserve_existing_gates(self):
        source = self.unknown_source()
        hash_path = self.security / "policy/profiles/unrelated/raw_sha256"
        original_hash = hash_path.read_bytes()
        hash_path.write_text("0" * 64)
        self.assertEqual(self.assert_refused()["stage"], "loaded_policy_source_hash")
        hash_path.write_bytes(original_hash)
        source.write_text('profile unrelated "/usr/bin/*" {\n}\n')
        self.assertEqual(self.assert_refused()["stage"], "loaded_policy_attachment")
        self.unknown_source()
        # Active alias rules still invalidate the trusted attachment proof.
        (self.policy / "tunables/global").write_text('include <tunables/alias>\n')
        (self.policy / "tunables/alias").write_text('alias /opt/example/ -> /usr/bin/,\n')
        self.assertEqual(self.assert_refused()["stage"], "loaded_policy_closure_alias")
        self.assertEqual(self.probes, 0)
        self.assertFalse(self.worker.DEST.exists())

    def test_opaque_source_stock_alias_include_is_not_an_active_rule(self):
        self.unknown_source()
        alias = self.policy / "tunables/alias"
        alias.write_text('# No active aliases.\n')
        for directive in ('include <tunables/alias>\n',
                          '#include <tunables/alias>\n',
                          '  # include <tunables/alias> # alias comment\n',
                          'include "tunables/alias"\n',
                          'include if exists <tunables/alias>\n'):
            with self.subTest(directive=directive):
                (self.policy / "tunables/global").write_text(directive)
                self.assertEqual(self.worker.loaded_state({}), "unprofiled")
        self.assertEqual(self.loads, 0)
        self.assertEqual(self.probes, 0)
        self.assertEqual(self.run_worker()["status"], "ok")
        self.assertEqual(self.load_order, ["unpriv_bwrap", "bwrap"])

    def test_path_components_are_not_directive_or_alias_tokens(self):
        source = self.unknown_source()
        with source.open("a") as stream:
            stream.write("/usr/include/python*/pyconfig.h r,\n"
                         "@{etc_ro}/locale.alias r,\n"
                         "/usr/share/abi/data r,\n")
        self.assertEqual(self.worker.loaded_state({}), "unprofiled")
        self.assertEqual(self.loads, 0)
        self.assertEqual(self.probes, 0)

    def test_alias_include_retains_custody_bounds_and_active_rule_checks(self):
        self.unknown_source()
        (self.policy / "tunables/global").write_text('include <tunables/alias>\n')
        alias = self.policy / "tunables/alias"
        for content in ('alias /opt/example/ -> /usr/bin/,\n',
                        'alias /opt/include/ -> /usr/bin/,\n',
                        'include <../outside-alias>\n'):
            alias.write_text(content)
            expected = ("loaded_policy_closure_path" if content.startswith("include")
                        else "loaded_policy_closure_alias")
            self.assertEqual(self.assert_refused()["stage"], expected)
        alias.write_text('# safe\n')
        alias.chmod(0o666)
        self.assertEqual(self.assert_refused()["stage"], "include_custody")
        alias.chmod(0o644)
        alias.write_bytes(b"x" * 262145)
        self.assertEqual(self.assert_refused()["stage"], "loaded_policy_closure_read")
        alias.unlink()
        self.assertEqual(self.assert_refused()["stage"], "loaded_policy_closure_custody")
        alias.symlink_to(self.policy / "abi/4.0")
        self.assertEqual(self.assert_refused()["stage"], "include_custody")
        self.assertEqual(self.loads, 0)
        self.assertEqual(self.probes, 0)
        self.assertFalse(self.worker.DEST.exists())

    def test_nested_kernel_local_name_listing_refuses_with_fixed_stage(self):
        self.add_profile("parent", "/opt/parent")
        self.add_profile("child", "/opt/child")
        child = self.security / "policy/profiles/child"
        nested = self.security / "policy/profiles/parent/profiles"
        nested.mkdir()
        child.rename(nested / "child")
        (self.security / "profiles").write_text(
            "parent (enforce)\nparent//child (enforce)\n")
        self.assertEqual(self.assert_refused()["stage"], "loaded_policy_listing")
        self.assertEqual(self.probes, 0)

    def test_partial_stock_profile_retains_fixed_refusal(self):
        self.add_profile("unpriv_bwrap", "unpriv_bwrap")
        self.assertEqual(self.assert_refused()["stage"], "loaded_policy_partial_stock")
        self.assertEqual(self.probes, 0)

    def test_command_drains_stdout_while_feeding_large_stdin(self):
        data = b"I" * 1048576
        script = ('import sys; sys.stdout.buffer.write(b"O" * 1048576); '
                  'sys.stdout.flush(); data=sys.stdin.buffer.read(); '
                  'assert data == b"I" * 1048576; sys.stdout.buffer.write(b"done")')
        result = self.real_command([sys.executable, "-c", script], data)
        self.assertEqual(result, b"O" * 1048576 + b"done")

    def test_command_overflow_timeout_and_error_kill_and_reap(self):
        real_popen = subprocess.Popen
        processes = []

        def popen(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            processes.append(process)
            return process

        cases = [("import os; os.write(1, b'x' * 5000000)", ValueError, {}),
                 ("import time; time.sleep(60)", subprocess.TimeoutExpired, {"timeout": 0.15}),
                 ("import sys; sys.exit(3)", subprocess.CalledProcessError, {}),
                 ("import os,time; os.fork(); time.sleep(60)",
                  subprocess.TimeoutExpired, {"timeout": 0.15})]
        with patch.object(self.worker.subprocess, "Popen", side_effect=popen):
            for script, error, kwargs in cases:
                with self.subTest(error=error, script=script):
                    start = time.monotonic()
                    with self.assertRaises(error):
                        self.real_command([sys.executable, "-c", script], **kwargs)
                    self.assertIsNotNone(processes[-1].poll())
                    self.assertLess(time.monotonic() - start, 5)

    def test_timeout_kills_child_that_holds_stdout_after_parent_exit(self):
        pid_file = self.root / "child-pid"
        script = ('import os,time; pid=os.fork(); '
                  'open(' + repr(str(pid_file)) + ', "w").write(str(pid)) if pid else None; '
                  'time.sleep(60) if not pid else None')
        with self.assertRaises(subprocess.TimeoutExpired):
            self.real_command([sys.executable, "-c", script], timeout=0.3)
        child = int(pid_file.read_text())
        status_path = Path("/proc") / str(child) / "status"
        # killpg queues SIGKILL; a parent already reaped before the timeout does
        # not wait for its child to receive that signal. Allow scheduler delay.
        deadline = time.monotonic() + 1
        while True:
            try:
                state = status_path.read_text()
            except FileNotFoundError:
                break
            if "State:\tZ" in state:
                break
            self.assertLess(time.monotonic(), deadline, state)
            time.sleep(0.01)

    def test_command_io_error_also_kills_and_reaps(self):
        real_popen = subprocess.Popen
        processes = []

        def popen(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            processes.append(process)
            return process

        with patch.object(self.worker.subprocess, "Popen", side_effect=popen), \
                patch.object(self.worker.os, "set_blocking", side_effect=OSError("fixture I/O")):
            with self.assertRaises(OSError):
                self.real_command([sys.executable, "-c", "import time; time.sleep(60)"])
        self.assertIsNotNone(processes[0].poll())

    def test_missing_bounded_probe_refuses_without_effects(self):
        self.worker.probe = None
        self.assert_refused()
        self.assertFalse(self.worker.DEST.exists())


if __name__ == "__main__":
    unittest.main()
