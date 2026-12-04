#!/usr/bin/python3
"""Offline synthetic package tests. No helper, compiler, provider or network."""
import copy
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("package_verify", HERE / "verify.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class PackageBytes(unittest.TestCase):
    def setUp(self):
        self.files = {"platform-c0test-inspect": b"\x7fELF\x00\xff\xfe\x80",
                      "c0test-host-native.json": b"{}", "modules.txt": b"synthetic\n"}
        self.pins = {"schema_version": 1, "component": "platform-c0test-inspect",
                     "source_commit": "a" * 40, "source_closure_sha256": "b" * 64,
                     "release_url": None}
        self.manifest = {"schema_version": 1, "api_version": 1,
                         "component": "platform-c0test-inspect", "scope": "EFFECTIVE_PATHS_ONLY",
                         "platform": "linux/amd64", "source_closure_sha256": "b" * 64,
                         "files": self.file_specs(self.files)}
        self.refresh()

    def file_specs(self, files):
        return {name: {"sha256": v.digest(data), "size": len(data),
                       "mode": "0755" if name == "platform-c0test-inspect" else "0644"}
                for name, data in files.items()}

    def refresh(self):
        self.files["manifest.json"] = json.dumps(self.manifest).encode()
        self.files["SHA256SUMS"] = "".join(v.digest(self.files[name]) + "  " + name + "\n"
                                           for name in sorted(self.files) if name != "SHA256SUMS").encode()
        self.pins["files"] = self.file_specs(self.files)
        self.pack()

    def pack(self, change=None, extra=None, omit=None):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz", format=tarfile.USTAR_FORMAT) as archive:
            for name, data in sorted(self.files.items()):
                if name == omit:
                    continue
                member = tarfile.TarInfo(name)
                member.size = len(data)
                member.mode = int(self.pins["files"][name]["mode"], 8)
                member.uname = member.gname = "root"
                if change:
                    change(member)
                archive.addfile(member, io.BytesIO(data))
            if extra:
                member = tarfile.TarInfo(extra)
                archive.addfile(member)
        self.data = buffer.getvalue()
        # Synthetic archive pins let each test reach the owning inner check.
        self.pins.update(archive_sha256=v.digest(self.data), archive_size=len(self.data))

    def refused(self):
        with self.assertRaises(v.Refused):
            v.verify(self.data, self.pins)

    def test_non_utf8_binary_passes_without_decoding(self):
        self.assertEqual(v.verify(self.data, self.pins)["members_verified"], 5)
        self.assertEqual(v.verify(self.data, self.pins)["status"], "VERIFIED_PACKAGE_ONLY")

    def test_package_checksum_before_decompression(self):
        self.data = b"invalid gzip"
        self.pins["archive_size"] = len(self.data)
        with patch.object(v.tarfile, "open", side_effect=AssertionError("must not parse")):
            self.refused()

    def test_binary_corruption_refuses_with_archive_repin(self):
        self.files["platform-c0test-inspect"] += b"corrupt"
        self.pack()
        self.refused()

    def test_entry_type_and_modes_refuse(self):
        for field, value in [("type", tarfile.SYMTYPE), ("type", tarfile.LNKTYPE),
                             ("mode", 0o777), ("uid", 1), ("mtime", 1)]:
            with self.subTest(field=field, value=value):
                self.pack(change=lambda member: setattr(member, field, value))
                self.refused()

    def test_unknown_duplicate_and_traversal_refuse(self):
        for name in ["extra", "manifest.json", "../escape", "/absolute"]:
            with self.subTest(name=name):
                self.pack(extra=name)
                self.refused()

    def test_missing_entry_refuses(self):
        self.pack(omit="modules.txt")
        self.refused()

    def test_manifest_binding_refuses(self):
        for key, value in [("source_closure_sha256", "c" * 64), ("platform", "linux/arm64"),
                           ("scope", "ADMITTED"), ("api_version", 2), ("files", {})]:
            with self.subTest(key=key):
                old = copy.deepcopy(self.manifest)
                self.manifest[key] = value
                self.refresh()
                self.refused()
                self.manifest = old

    def test_checksum_file_is_exact(self):
        self.files["SHA256SUMS"] = b"missing entries"
        self.pins["files"] = self.file_specs(self.files)
        self.pack()
        self.refused()

    def test_pin_inventory_and_bounds(self):
        for change in [{"archive_size": v.MAX_ARCHIVE + 1}, {"archive_size": True},
                       {"files": {}}, {"source_commit": "main"}]:
            with self.subTest(change=change):
                pins = self.pins | change
                with self.assertRaises(v.Refused):
                    v.verify(self.data, pins)

    def test_duplicate_json_keys_refuse(self):
        with self.assertRaises(v.Refused):
            v.strict_json(b'{"archive_size": 1, "archive_size": 2}')

    def test_read_refuses_symlink_directory_and_fifo(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "package"
            target.write_bytes(self.data)
            link = root / "link"
            link.symlink_to(target)
            fifo = root / "fifo"
            os.mkfifo(fifo)
            for path in [link, root, fifo]:
                with self.subTest(path=path), self.assertRaises((OSError, v.Refused)):
                    v.read_package(path)

    def test_read_then_path_swap_keeps_verified_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "package"
            target.write_bytes(self.data)
            data = v.read_package(target)
            target.write_bytes(b"replaced")
            self.assertEqual(v.verify(data, self.pins)["members_verified"], 5)

    def test_no_extract_execute_or_network_boundary(self):
        with patch.object(tarfile.TarFile, "extractall", side_effect=AssertionError("no extraction")), \
                patch.object(tarfile.TarFile, "extract", side_effect=AssertionError("no extraction")):
            self.assertEqual(v.verify(self.data, self.pins)["status"], "VERIFIED_PACKAGE_ONLY")


if __name__ == "__main__":
    unittest.main()
