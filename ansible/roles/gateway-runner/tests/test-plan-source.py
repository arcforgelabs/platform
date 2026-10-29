#!/usr/bin/env python3
"""Offline archive tests for platform-plan-source. All input is synthetic."""
import importlib.machinery
import importlib.util
import io
from pathlib import Path
import tarfile
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
Loader = importlib.machinery.SourceFileLoader
loader = Loader("plan_source", str(FILES / "platform-plan-source"))
source = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
with mock.patch.object(importlib.machinery, "SourceFileLoader",
                       side_effect=lambda name, path: Loader(name, str(FILES / Path(path).name))):
    loader.exec_module(source)

TOP = "example-platform-aaaaaaa"


def archive(members):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        for info, body in members:
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    stream.seek(0)
    return stream


class ArchiveTests(unittest.TestCase):
    def test_compose_clears_special_mode_bits_and_keeps_owner_execute(self):
        members = []
        for name, kind, mode, body in (
            ("bin", tarfile.DIRTYPE, 0o4777, b""),
            ("bin/run", tarfile.REGTYPE, 0o6755, b"run\n"),
            ("config", tarfile.REGTYPE, 0o6675, b"key: value\n"),
        ):
            info = tarfile.TarInfo(f"{TOP}/{name}")
            info.type, info.mode = kind, mode
            members.append((info, body))
        out = io.BytesIO()
        source.compose(archive(members), out, {}, {}, TOP)
        out.seek(0)
        with tarfile.open(fileobj=out) as tar:
            self.assertEqual({m.name: m.mode for m in tar},
                             {"./bin": 0o755, "./bin/run": 0o755, "./config": 0o644})
            self.assertEqual(tar.extractfile("./bin/run").read(), b"run\n")
            self.assertEqual(tar.extractfile("./config").read(), b"key: value\n")

    def test_compose_refuses_special_members(self):
        for kind in (tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.CHRTYPE, tarfile.BLKTYPE):
            with self.subTest(kind=kind):
                info = tarfile.TarInfo(f"{TOP}/special")
                info.type, info.linkname = kind, f"{TOP}/target"
                with self.assertRaisesRegex(source.Refused, "not a file, a directory or a symlink"):
                    source.compose(archive([(info, b"")]), io.BytesIO(), {}, {}, TOP)

    def test_compose_refuses_empty_or_wrong_commit_archive(self):
        for members, reason in (
            ([], "tarball is empty"),
            ([(tarfile.TarInfo("example-platform-bbbbbbb/main.tf"), b"code")], "top directory"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(source.Refused, reason):
                source.compose(archive(members), io.BytesIO(), {}, {}, TOP)

    def test_compose_limits_total_regular_file_bytes(self):
        first = (tarfile.TarInfo(f"{TOP}/first"), b"123")
        with mock.patch.object(source, "MAX_TAR", 5):
            out = io.BytesIO()
            source.compose(archive([first, (tarfile.TarInfo(f"{TOP}/second"), b"45")]), out, {}, {}, TOP)
            out.seek(0)
            with tarfile.open(fileobj=out) as tar:
                self.assertEqual(tar.extractfile("./first").read(), b"123")
                self.assertEqual(tar.extractfile("./second").read(), b"45")
            with self.assertRaisesRegex(source.Refused, "tree is larger than 5 bytes"):
                source.compose(archive([first, (tarfile.TarInfo(f"{TOP}/second"), b"456")]),
                               io.BytesIO(), {}, {}, TOP)


if __name__ == "__main__":
    unittest.main()
