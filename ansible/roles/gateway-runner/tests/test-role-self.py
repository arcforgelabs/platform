#!/usr/bin/env python3
"""Offline tests for platform-role-self: python3 ansible/roles/gateway-runner/tests/test-role-self.py"""
import importlib.machinery
import importlib.util
import io
import os
import tarfile
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("role_self", os.path.join(HERE, "..", "files", "platform-role-self"))
rs = importlib.util.module_from_spec(importlib.util.spec_from_loader("role_self", loader))
loader.exec_module(rs)

SHA = "a" * 40
TOP = "arcforgelabs-platform-aaaaaaa"


def tarball(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, kind, data in members:
            info = tarfile.TarInfo(name)
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                info.mode = 0o755
                tar.addfile(info)
            elif kind == "sym":
                info.type = tarfile.SYMTYPE
                info.linkname = data
                tar.addfile(info)
            else:
                info.size = len(data)
                info.mode = 0o4755 if kind == "suid" else 0o644
                tar.addfile(info, io.BytesIO(data))
    buf.seek(0)
    return buf


class RoleSelfTests(unittest.TestCase):
    def setUp(self):
        self.dest = tempfile.mkdtemp()

    def test_a_role_run_and_another_gateway_job_never_overlap(self):
        locks = os.path.join(self.dest, "locks")
        held = rs.host_lock(rs.ROLE_LOCK, shared=True, lock_dir=locks)
        rs.host_lock(rs.ROLE_LOCK, shared=True, lock_dir=locks)  # jobs share it
        with self.assertRaisesRegex(rs.Refused, "another job still holds"):
            rs.host_lock(rs.ROLE_LOCK, lock_dir=locks, wait=0)
        os.close(held)

    def test_a_job_is_refused_while_a_role_run_holds_the_lock(self):
        locks = os.path.join(self.dest, "locks")
        held = rs.host_lock(rs.ROLE_LOCK, lock_dir=locks)
        with self.assertRaisesRegex(rs.Refused, "a gateway role run still holds.*nothing ran"):
            rs.host_lock(rs.ROLE_LOCK, shared=True, lock_dir=locks, wait=0)
        os.close(held)
        os.close(rs.host_lock(rs.ROLE_LOCK, shared=True, lock_dir=locks))

    def test_a_job_waits_in_line_and_starts_when_the_lock_frees(self):
        locks = os.path.join(self.dest, "locks")
        held = rs.host_lock("c0test", lock_dir=locks)
        threading.Timer(0.3, os.close, (held,)).start()
        with mock.patch.object(rs, "LOCK_POLL", 0.05), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            start = time.monotonic()
            os.close(rs.host_lock("c0test", lock_dir=locks, wait=10))
        self.assertGreaterEqual(time.monotonic() - start, 0.25)
        self.assertIn("waiting: another job holds", err.getvalue())
        self.assertIn("starting", err.getvalue())

    def test_a_waiting_job_stops_with_nothing_done_after_the_limit(self):
        locks = os.path.join(self.dest, "locks")
        held = rs.host_lock(rs.ROLE_LOCK, lock_dir=locks)
        with mock.patch.object(rs, "LOCK_POLL", 0.05), mock.patch("sys.stderr", new_callable=io.StringIO):
            start = time.monotonic()
            with self.assertRaisesRegex(rs.Refused, r"still holds .* after \d+ s; nothing ran"):
                rs.host_lock(rs.ROLE_LOCK, shared=True, lock_dir=locks, wait=0.2)
        self.assertLess(time.monotonic() - start, 2)
        os.close(held)

    def test_a_job_waiting_for_its_target_does_not_hold_the_role_lock(self):
        locks = os.path.join(self.dest, "locks")
        def job():  # the owners' order: target, then the role lock shared
            return [rs.host_lock("customer-c0test", lock_dir=locks), rs.host_lock(rs.ROLE_LOCK, shared=True, lock_dir=locks)]
        if True:
            running = job()
            waiter = threading.Thread(target=lambda: [os.close(fd) for fd in job()])
            with mock.patch.object(rs, "LOCK_POLL", 0.05), mock.patch("sys.stderr", new_callable=io.StringIO):
                waiter.start()
                time.sleep(0.2)
                for fd in running:  # the running job ends
                    os.close(fd)
                role = rs.host_lock(rs.ROLE_LOCK, lock_dir=locks, wait=0)  # only the waiter is left
                os.close(role)
                waiter.join(5)
        self.assertFalse(waiter.is_alive())

    def test_jobs_on_other_targets_never_wait(self):
        locks = os.path.join(self.dest, "locks")
        role = rs.host_lock(rs.ROLE_LOCK, shared=True, lock_dir=locks)
        one = rs.host_lock("customer-c0test", lock_dir=locks, wait=0)
        two = rs.host_lock("keycloak", lock_dir=locks, wait=0)
        for fd in (role, one, two):
            os.close(fd)

    def test_a_lock_folder_others_can_open_is_refused(self):
        locks = os.path.join(self.dest, "open")
        os.mkdir(locks, 0o755)
        os.chmod(locks, 0o755)
        with self.assertRaisesRegex(rs.Refused, "not a folder only this user"):
            rs.host_lock("openbao", lock_dir=locks)

    def test_on_main_accepts_identical_and_ahead_only(self):
        for status in ("identical", "ahead"):
            rs.on_main(lambda *a: {"status": status}, "o/r", "t", SHA)
        for status in ("behind", "diverged", None):
            with self.assertRaises(rs.Refused):
                rs.on_main(lambda *a: {"status": status}, "o/r", "t", SHA)

    def test_unpack_strips_the_top_directory(self):
        rs.unpack(tarball([(TOP, "dir", None), (f"{TOP}/ansible", "dir", None),
                           (f"{TOP}/ansible/x.yml", "file", b"a: 1\n")]), self.dest, TOP)
        with open(os.path.join(self.dest, "ansible", "x.yml")) as f:
            self.assertEqual(f.read(), "a: 1\n")

    def test_unpack_takes_the_full_commit_top_that_github_writes(self):
        full = "arcforgelabs-platform-" + SHA
        rs.unpack(tarball([(full, "dir", None), (f"{full}/ansible", "dir", None),
                           (f"{full}/ansible/y.yml", "file", b"b: 2\n")]), self.dest, (full, TOP))
        self.assertTrue(os.path.exists(os.path.join(self.dest, "ansible", "y.yml")))

    def test_unpack_refuses_an_unexpected_top(self):
        with self.assertRaises(rs.Refused):
            rs.unpack(tarball([("arcforgelabs-platform-" + "b" * 40, "dir", None)]), self.dest, ("arcforgelabs-platform-" + SHA, TOP))

    def test_unpack_refuses_a_member_outside_the_top(self):
        with self.assertRaises(rs.Refused):
            rs.unpack(tarball([(TOP, "dir", None), (f"{TOP}/a", "file", b"x"), ("other/b", "file", b"y")]), self.dest, TOP)

    def test_unpack_refuses_links_out_of_the_tree(self):
        with self.assertRaises(tarfile.TarError):
            rs.unpack(tarball([(TOP, "dir", None), (f"{TOP}/evil", "sym", "/etc/shadow")]), self.dest, TOP)

    def test_unpack_drops_setuid(self):
        rs.unpack(tarball([(TOP, "dir", None), (f"{TOP}/bin", "suid", b"#!/bin/sh\n")]), self.dest, TOP)
        self.assertFalse(os.stat(os.path.join(self.dest, "bin")).st_mode & 0o6000)

    def test_command_is_fixed(self):
        self.assertEqual(rs.command("prod-forge-gateway"),
                         ["ansible-playbook", "playbooks/gateway-runner.yml", "-e",
                          "target=prod-forge-gateway", "-c", "local"])

    def test_argv_takes_one_commit_only(self):
        with mock.patch.object(rs.os, "geteuid", return_value=0):
            for argv in ([], ["Main"], [SHA[:39]], [SHA, "-e"], [SHA + "0"], ["--check"]):
                with self.assertRaises(SystemExit):
                    rs.main(argv)

    def test_resolve_reads_main_once_and_checks_a_commit(self):
        calls = []
        def github(method, path, token):
            calls.append(path)
            return {"sha": SHA} if path.endswith("/commits/main") else {"status": "behind"}
        self.assertEqual(rs.resolve(github, "o/r", "t", "main"), SHA)
        self.assertEqual(calls, ["/repos/o/r/commits/main"])
        with self.assertRaises(rs.Refused):
            rs.resolve(github, "o/r", "t", "b" * 40)
        with self.assertRaises(rs.Refused):
            rs.resolve(lambda *a: {"sha": "main"}, "o/r", "t", "main")

    def test_root_only(self):
        with mock.patch.object(rs.os, "geteuid", return_value=1000):
            with self.assertRaises(SystemExit):
                rs.main([SHA])


if __name__ == "__main__":
    unittest.main()
