#!/usr/bin/env python3
"""Offline tests for platform-role-self: python3 ansible/roles/gateway-runner/tests/test-role-self.py"""
import runpy
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()
REEF_BOX = operator_hosts["reef_box"]()
REHEARSAL_BOX = operator_hosts["rehearsal_box"]()

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("role_self", os.path.join(HERE, "..", "files", "platform-role-self"))
rs = importlib.util.module_from_spec(importlib.util.spec_from_loader("role_self", loader))
loader.exec_module(rs)

disk_spec = importlib.util.spec_from_file_location(
    "role_disk_inventory", Path(HERE).parent / "files" / "platform-role-disk-inventory.py"
)
disk_inventory = importlib.util.module_from_spec(disk_spec)
disk_spec.loader.exec_module(disk_inventory)

cleanup_spec = importlib.util.spec_from_file_location(
    "role_check_cleanup", Path(HERE).parent / "files" / "platform-role-check-copy-cleanup.py"
)
role_cleanup = importlib.util.module_from_spec(cleanup_spec)
cleanup_spec.loader.exec_module(role_cleanup)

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


class RoleDiskInventoryTests(unittest.TestCase):
    def test_low_disk_reports_allocated_space_and_protected_sources(self):
        role_copy = "a" * 40
        running_check = "check-" + "b" * 40
        unreferenced_check = "check-" + "c" * 40
        hidden_name = "unexpected\tname\n"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (role_copy, running_check, unreferenced_check, hidden_name):
                (root / name).mkdir()
                (root / name / "payload").write_bytes(b"data" * 1024)
            filesystem = SimpleNamespace(f_bavail=5, f_blocks=100, f_frsize=4096)
            root_stat = SimpleNamespace(st_mode=stat.S_IFDIR | 0o700, st_uid=0)
            with mock.patch.object(disk_inventory, "ROLE_ROOT", root), \
                 mock.patch.object(disk_inventory.os, "statvfs", return_value=filesystem), \
                 mock.patch.object(Path, "lstat", return_value=root_stat), \
                 mock.patch.object(disk_inventory, "read_pin", side_effect=[role_copy, OSError, role_copy]), \
                 mock.patch.object(disk_inventory, "root_usage", return_value={"status": "partial"}), \
                 mock.patch.object(disk_inventory, "process_references", return_value={running_check}):
                report = disk_inventory.inventory(running_check)
            self.assertEqual(report["status"], "complete")
            self.assertEqual(report["root_available_bytes"], 20480)
            self.assertEqual(report["root_filesystem"], {"status": "partial"})
            self.assertEqual(report["unreadable_pins"], ["last-successful-full-role"])
            self.assertGreater(report["unclassified_allocated_bytes"], 0)
            self.assertEqual(report["source_copies"]["check"]["count"], 2)
            role = report["source_copies"]["role"]["largest"][0]
            self.assertEqual(role["protected_by"], ["installed-floor", "box-user-sync"])
            checks = {row["name"]: row for row in report["source_copies"]["check"]["largest"]}
            self.assertEqual(checks[running_check]["protected_by"], ["current-role-check", "process-reference"])
            self.assertEqual(checks[unreferenced_check]["protected_by"], [])
            self.assertNotIn(hidden_name, json.dumps(report))
            self.assertTrue(all((root / name / "payload").is_file()
                                for name in (role_copy, running_check, unreferenced_check, hidden_name)))

    def test_healthy_root_skips_the_inventory(self):
        filesystem = SimpleNamespace(f_bavail=10, f_blocks=100, f_frsize=4096)
        with mock.patch.object(disk_inventory.os, "statvfs", return_value=filesystem), \
             mock.patch.object(disk_inventory, "sizes") as sizes:
            self.assertEqual(disk_inventory.inventory(""), {
                "status": "skipped", "root_available_bytes": 40960,
            })
        sizes.assert_not_called()

    def test_root_scan_stays_on_device_and_reports_only_fixed_paths(self):
        filesystem = SimpleNamespace(f_blocks=100000, f_bfree=10000, f_frsize=4096)
        output = SimpleNamespace(
            returncode=0,
            stdout=(b"20000000\t/home/customer\tdata\n\0"
                    b"25000000\t/home\0"
                    b"190000000\t/var/lib\0"
                    b"90000000\t/var/lib/platform-role\0"
                    b"70000000\t/var/lib/platform-tofu-source\0"
                    b"30000000\t/var/lib/private\tdata\n\0"
                    b"300000000\t/\0"),
        )
        with mock.patch.object(disk_inventory.subprocess, "run", return_value=output) as run:
            report = disk_inventory.root_usage(filesystem)
        self.assertIn("-x", run.call_args.args[0])
        self.assertEqual(report, {
            "status": "complete",
            "root_used_bytes": 368640000,
            "allocated_bytes_by_path": {
                "/": 300000000,
                "/home": 25000000,
                "/var/lib": 190000000,
                "/var/lib/platform-role": 90000000,
                "/var/lib/platform-tofu-source": 70000000,
            },
            "var_lib_unlisted_allocated_bytes": 30000000,
            "used_minus_scanned_bytes": 68640000,
        })

    def test_root_scan_timeout_is_reported_without_failing_the_role_check(self):
        filesystem = SimpleNamespace(f_blocks=100, f_bfree=5, f_frsize=4096)
        with mock.patch.object(disk_inventory.subprocess, "run", side_effect=subprocess.TimeoutExpired("du", 180)):
            self.assertEqual(disk_inventory.root_usage(filesystem),
                             {"status": "unavailable", "reason": "TimeoutExpired"})

    def test_customer_gateway_inventory_rolls_up_private_names(self):
        source = "a" * 40
        work = disk_inventory.CUSTOMER_WORK
        rows = [
            (work + "/backups/c00001", 20_000_000),
            (work + "/backups", 30_000_000),
            (work + "/imports", 20_000_000),
            (f"{work}/c00001/{source}", 25_000_000),
            (f"{work}/c00001/{source}.read-ab12", 20_000_000),
            (f"{work}/c00001/{source}.data-yz99", 20_000_000),
            (work + "/c00001", 70_000_000),
            (work + "/private-directory", 16_800_000),
            (work, 150_000_000),
            ("/", 200_000_000),
        ]
        filesystem = SimpleNamespace(f_blocks=100000, f_bfree=10000, f_frsize=4096)
        output = SimpleNamespace(returncode=0, stdout=b"".join(
            f"{allocated}\t{path}\0".encode() for path, allocated in rows
        ))
        with mock.patch.object(disk_inventory.subprocess, "run", return_value=output) as run:
            report = disk_inventory.root_usage(filesystem)
        self.assertIn("-d5", run.call_args.args[0])
        self.assertEqual(report["customer_gateway_workspace"], {
            "allocated_bytes": 150_000_000,
            "service_data_allocated_bytes": {"backups": 30_000_000, "imports": 20_000_000,
                                             "devices": 0, "device-refused": 0},
            "job_directories_allocated_bytes": 70_000_000,
            "checkout_allocated_bytes_by_kind": {"source": 25_000_000, "read": 20_000_000, "data": 20_000_000},
            "other_customer_work_allocated_bytes": 30_000_000,
            "other_job_allocated_bytes": 5_000_000,
        })
        for name in ("c00001", "private-directory", source):
            self.assertNotIn(name, json.dumps(report))

    def test_root_scan_preserves_complete_rows_when_output_ends_mid_record(self):
        filesystem = SimpleNamespace(f_blocks=100000, f_bfree=10000, f_frsize=4096)
        output = SimpleNamespace(returncode=-15, stdout=b"25000000\t/home\0" b"300000000\t/")
        with mock.patch.object(disk_inventory.subprocess, "run", return_value=output):
            report = disk_inventory.root_usage(filesystem)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["allocated_bytes_by_path"], {"/home": 25000000})
        self.assertIsNone(report["var_lib_unlisted_allocated_bytes"])
        self.assertIsNone(report["used_minus_scanned_bytes"])


class RoleCheckCleanupTests(unittest.TestCase):
    def test_only_old_unreferenced_check_copies_are_removed_once(self):
        old = "check-" + "a" * 40
        live = "check-" + "b" * 40
        pinned = "check-" + "c" * 40
        mounted = "check-" + "d" * 40
        newer = "check-" + "e" * 40
        symlink = "check-" + "f" * 40
        outside_batch = "check-" + "1" * 40
        missing = "check-" + "2" * 40
        bare_role = "a" * 40
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in (old, live, pinned, mounted, newer, outside_batch, bare_role, *role_cleanup.PRESERVE):
                (root / name).mkdir()
                (root / name / "payload").write_bytes(b"fixture")
            (root / symlink).symlink_to(root / bare_role)
            real_stat = os.stat
            cutoff = (root / newer).stat().st_ctime_ns + 1

            def staged_stat(path, *args, **kwargs):
                result = real_stat(root if path == "/" else path, *args, **kwargs)
                if path == newer:
                    return SimpleNamespace(st_mode=result.st_mode, st_uid=result.st_uid,
                                           st_dev=result.st_dev, st_ctime_ns=cutoff)
                return result

            root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with mock.patch.object(role_cleanup, "ROLE_ROOT", root), \
                     mock.patch.object(role_cleanup, "INVENTORY_STARTED_NS", cutoff), \
                     mock.patch.object(role_cleanup, "CHECK_COPIES",
                                       {old, live, pinned, mounted, newer, symlink, missing, *role_cleanup.PRESERVE}), \
                     mock.patch.object(role_cleanup, "mount_points", return_value=[str(root / mounted / "nested")]), \
                     mock.patch.object(role_cleanup, "live_references", return_value=({live}, {})), \
                     mock.patch.object(role_cleanup, "available", side_effect=[10, 20, 15]), \
                     mock.patch.dict(role_cleanup.inventory, read_pin=lambda _: "c" * 40), \
                     mock.patch.object(role_cleanup.os, "stat", side_effect=staged_stat):
                    result = role_cleanup.clean(root_fd)
                    self.assertEqual(result["removed"], [old])
                    self.assertEqual(result["root_available_after"], 20)
                    repeated = role_cleanup.clean(root_fd)
                    self.assertEqual(repeated["status"], "previous-complete")
                    self.assertEqual(repeated["root_available_after"], 15)
            finally:
                os.close(root_fd)
            self.assertFalse((root / old).exists())
            for name in (live, pinned, mounted, newer, outside_batch, bare_role, *role_cleanup.PRESERVE):
                self.assertTrue((root / name / "payload").is_file(), name)
            self.assertTrue((root / symlink).is_symlink())
            ledger = [json.loads(line) for line in (root / role_cleanup.RECEIPT).read_text().splitlines()]
            self.assertEqual(ledger[0]["planned"], [old])
            self.assertEqual(ledger[-1]["status"], "complete")

    def test_full_role_protects_measured_pins_when_launcher_clears_success(self):
        pins = role_cleanup.inventory["PINS"]

        def read_pin(path):
            if path == pins["last-successful-full-role"]:
                raise FileNotFoundError()
            return "e" * 40

        with mock.patch.dict(role_cleanup.inventory, read_pin=read_pin), \
             mock.patch.object(role_cleanup, "live_references", return_value=(set(), {})), \
             mock.patch.object(role_cleanup, "eligible", return_value=[]) as eligible:
            with self.assertRaisesRegex(role_cleanup.CleanupRefused, "last-successful-full-role"):
                role_cleanup.cleanup_candidates(3, 1)
            self.assertEqual(role_cleanup.cleanup_candidates(3, 1, full_role=True), [])
            self.assertTrue(role_cleanup.PRESERVE.issubset(eligible.call_args.args[2]))
            self.assertIn("check-" + "e" * 40, eligible.call_args.args[2])

        with mock.patch.dict(role_cleanup.inventory, read_pin=mock.Mock(side_effect=FileNotFoundError)):
            with self.assertRaisesRegex(role_cleanup.CleanupRefused, "installed-floor"):
                role_cleanup.cleanup_candidates(3, 1, full_role=True)

    def test_staging_restores_every_copy_if_process_visibility_is_incomplete(self):
        name = "check-" + "a" * 40
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = root / name
            candidate.mkdir()
            (candidate / "payload").write_bytes(b"fixture")
            root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            receipt = root / "fixture-receipt"
            try:
                with receipt.open("w") as journal, \
                     mock.patch.object(role_cleanup, "live_references",
                                       side_effect=ValueError("incomplete process references")):
                    with self.assertRaisesRegex(ValueError, "incomplete process references"):
                        role_cleanup.remove_staged(root_fd, [name], root.stat().st_dev, journal)
            finally:
                os.close(root_fd)
            self.assertTrue((candidate / "payload").is_file())
            self.assertFalse((root / role_cleanup.QUARANTINE).exists())
            self.assertEqual(json.loads(receipt.read_text()), {"status": "refused"})

    def test_incomplete_receipt_never_restarts_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / role_cleanup.RECEIPT).write_text('{"status":"started"}\n')
            root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                self.assertEqual(role_cleanup.previous_attempt(root_fd),
                                 {"status": "previous-interrupted", "removed": []})
            finally:
                os.close(root_fd)

    def test_individual_thread_descriptors_and_mappings_are_protected(self):
        name = "check-" + "a" * 40
        mapped = "check-" + "b" * 40
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory)
            root = fixture / "role"
            payload = root / name / "payload"
            payload.parent.mkdir(parents=True)
            payload.touch()
            processes = fixture / "proc"
            process = processes / "101"
            (process / "task" / "101" / "fd").mkdir(parents=True)
            thread_fds = process / "task" / "102" / "fd"
            thread_fds.mkdir(parents=True)
            (thread_fds / "5").symlink_to(payload)
            for thread in (process / "task").iterdir():
                (thread / "maps").touch()
            (thread_fds.parent / "maps").write_text(
                f"1234-5678 r--p 00000000 00:00 1234 {root / mapped / 'payload'}\n"
            )
            with mock.patch.object(role_cleanup, "ROLE_ROOT", root), \
                 mock.patch.object(role_cleanup, "PROC_ROOT", processes):
                protected, sizes = role_cleanup.live_references(root.stat().st_dev)
            self.assertEqual(protected, {name, mapped})
            self.assertEqual(sizes["allocated_bytes"], 0)

    def test_visible_process_without_a_task_directory_refuses_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            processes = Path(directory)
            (processes / "101").mkdir()
            with mock.patch.object(role_cleanup, "PROC_ROOT", processes):
                with self.assertRaisesRegex(ValueError, "incomplete process references"):
                    role_cleanup.live_references(processes.stat().st_dev)

    def test_failure_to_read_a_pin_leaves_every_copy_and_no_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = root / ("check-" + "a" * 40)
            candidate.mkdir()
            real_stat = os.stat
            pin = mock.Mock(side_effect=ValueError("missing pin"))
            root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with mock.patch.dict(role_cleanup.inventory, read_pin=pin), \
                     mock.patch.object(role_cleanup.os, "stat", side_effect=lambda path, *args, **kwargs:
                                       real_stat(root if path == "/" else path, *args, **kwargs)):
                    with self.assertRaisesRegex(ValueError, "unreadable source pin: installed-floor"):
                        role_cleanup.clean(root_fd)
            finally:
                os.close(root_fd)
            self.assertTrue(candidate.is_dir())
            pin.assert_called_once()
            self.assertFalse((root / role_cleanup.RECEIPT).exists())

    def test_inspection_does_not_retry_or_write_cleanup_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = root / role_cleanup.RECEIPT
            quarantine = root / role_cleanup.QUARANTINE
            root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with mock.patch.object(role_cleanup, "check_custody", return_value=root.stat().st_dev), \
                     mock.patch.object(role_cleanup, "cleanup_candidates", return_value=["check-" + "a" * 40]) as plan:
                    self.assertEqual(role_cleanup.inspect_cleanup(root_fd)["eligible_count"], 1)
                    self.assertFalse(receipt.exists())
                    self.assertFalse(quarantine.exists())
                    plan.reset_mock()

                    quarantine.mkdir()
                    receipt.write_text('{"status":"started"}\n')
                    result = role_cleanup.inspect_cleanup(root_fd)
                    self.assertEqual(result["status"], "previous-interrupted")
                    self.assertTrue(result["quarantine_present"])
                    self.assertEqual(receipt.read_text(), '{"status":"started"}\n')
                    plan.assert_not_called()
            finally:
                os.close(root_fd)


class ReefRetirement(unittest.TestCase):
    def setUp(self):
        self.owner = rs.load("retire_direct", os.path.join(HERE, "..", "files", "platform-role-direct"))
        self.rows = []
        self.journal = mock.Mock()
        self.journal.journal_entries.side_effect = lambda *a, **kw: self.rows.copy()
        self.journal.journal_append.side_effect = lambda account, row, **kw: self.rows.append(row)

    def test_order_status_is_limited_to_verified_active_installation(self):
        role = mock.Mock()
        journal = "gateway-1306-orders"
        approval = self.owner.Approval(role, self.owner.trusted_file, Path("/shelf"), ["status", journal])
        self.rows.append(dict(event="start", source=SHA, journal=journal))
        for active in (False, True):
            role.installed_status.return_value = dict(activation="verified", installed_floor=SHA,
                                                      full_role_success=SHA if active else "missing")
            role.order_readiness.side_effect = ValueError("hidden")
            with (mock.patch.object(approval, "load"), mock.patch.object(self.owner, "require_tailnet"),
                  mock.patch.object(approval, "journal_owner", return_value=self.journal),
                  mock.patch("sys.stdout", io.StringIO()) as out):
                self.assertEqual(approval.status(), 0)
            self.assertEqual(role.order_readiness.call_count, int(active))
            self.assertEqual(json.loads(out.getvalue())["order_readiness"], "unverified")
            self.assertNotIn("hidden", out.getvalue())

    def test_missing_order_installation_never_reports_full_handoff(self):
        role = mock.Mock()
        role.installed_status.return_value = dict(activation="verified", installed_floor=SHA, full_role_success=SHA)
        journal = "gateway-1306-readers"
        approval = self.owner.Approval(role, self.owner.trusted_file, Path("/shelf"), ["status", journal])
        self.rows.append(dict(event="start", source=SHA, journal=journal))
        for state in ("blocked-missing-installation", "verified"):
            role.customer_handoff.return_value = dict(active_readers="verified", writer_scope="verified",
                                                      data="c" * 40, order_cut="b" * 40, order_reader=state)
            with (mock.patch.object(approval, "load"), mock.patch.object(self.owner, "require_tailnet"),
                  mock.patch.object(approval, "journal_owner", return_value=self.journal),
                  mock.patch("sys.stdout", io.StringIO()) as out):
                self.assertEqual(approval.status(), 0)
            status = json.loads(out.getvalue())
            self.assertEqual(status["private_inventory"]["order_reader"], state)
            self.assertEqual(status["customer_handoff"] == "unverified", state != "verified")

    def test_reef_retire_status_reads_its_own_private_receipts(self):
        owner = self.owner
        approval = owner.Approval(rs, owner.trusted_file, Path("/shelf"), ["status", owner.REEF_RETIRE_ORDER])
        self.assertEqual(approval.account, owner.REEF_RETIRE_ACCOUNT)
        owner.reef_retire_receipt(self.journal, "review", "detach", SHA, "1" * 64, "2" * 64)
        self.rows[0]["private"] = "must not leave"
        with mock.patch.object(approval, "load"), mock.patch.object(owner, "require_tailnet"), \
                mock.patch.object(approval, "journal_owner", return_value=self.journal), mock.patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(approval.status(), 0)
        result, = json.loads(out.getvalue())["entries"]
        self.assertEqual((result["job"], result["plan_sha256"]), ("reef-2779-detach", "1" * 64))
        self.assertNotIn("private", result)

    def test_reef_retire_one_way_receipts(self):
        phase = self.owner.reef_retire_phase
        def record(op, name, status=0, sha=SHA, binding="2" * 64):
            self.owner.reef_retire_receipt(self.journal, op, name, sha, "1" * 64, binding, status)
        self.assertEqual(phase([], SHA), "detach")
        with self.assertRaises(ValueError):
            record("review", "retire")
        record("review", "detach")
        with self.assertRaises(ValueError):
            record("start", "detach", sha="b" * 40)
        record("start", "detach")
        with self.assertRaises(ValueError):
            phase(self.rows, SHA)
        record("end", "detach", status=1)
        with self.assertRaises(ValueError):
            phase(self.rows, SHA)
        self.rows.pop()
        record("end", "detach")
        self.assertEqual(phase(self.rows, SHA), "retire")
        with self.assertRaises(ValueError):
            record("review", "retire", binding="4" * 64)
        for action in ("review", "start", "end"):
            record(action, "retire")
        with self.assertRaises(ValueError):
            phase(self.rows, SHA)

    def fixture(self, phase, after):
        import base64
        def uid(n):
            return f"00000000-0000-4000-8000-{n:012d}"
        owner = self.owner
        old = owner.REEF_OLD
        edge = old + "module.edge."
        move = f'.reef_move["{REEF_BOX}"]'
        tunnel = "cloudflare_zero_trust_tunnel_cloudflared"
        ssh, build = f"{REEF_BOX}-ssh.arcforge.space", owner.REEF_SSH
        names = [REEF_BOX + suffix + ".arcforge.space" for suffix in ("-widgets", "-hooks", "")]
        detaching = phase == "detach" and not after
        retired = phase == "retire" and after
        old_host, old_disk = old + "vultr_instance.gateway", old + "vultr_block_storage.worktrees"
        old_group = old + "vultr_firewall_group.gateway"
        pair, obj, live = {}, {}, {}
        for i, slot, machine, disk, plan, ip in (
                (1, "old", old_host, old_disk, "vx1-m-2c-16g-120s", "8.8.4.4"),
                (2, "new", "vultr_instance" + move, "vultr_block_storage" + move, "vx1-g-2c-8g-120s", "8.8.8.8")):
            name = f"prod-gw-{REEF_BOX}-0{i}"
            pair[slot] = dict(server_id=uid(i), disk_id=uid(10+i), public_ips=[ip])
            obj[disk] = dict(id=uid(10+i), label=name+"-worktrees", live=True, region="syd", size_gb=40,
                             block_type="high_perf", attached_to_instance=uid(i) if i == 2 or detaching else "")
            live["block", uid(10+i)] = obj[disk].copy()
            if i == 1 and retired:
                continue
            obj[machine] = dict(id=uid(i), label=name, hostname=name, main_ip=ip, region="syd",
                                firewall_group_id=uid(20+i), plan=plan)
            live["instance", uid(i)] = dict(obj[machine], power_status="running", status="active")
            group = old_group if i == 1 else "vultr_firewall_group.reef_move[0]"
            obj[group] = dict(id=uid(20+i),
                              description=name+": no inbound rule (tofu/customers)")
            live["firewall_group", uid(20+i)] = dict(obj[group], instance_count=1, rule_count=0)
        obj["vultr_firewall_rule.reef_move[0]"] = dict(firewall_group_id=uid(22))
        obj[edge+tunnel+".gateway"] = dict(id="old", name=f"{REEF_BOX}-gw")
        obj[tunnel+move] = dict(id="new", name=f"{REEF_BOX}-02-build", account_id="account",
                                connections=[dict(id="one", origin_ip="8.8.8.8")])
        obj["random_bytes"+move] = dict(base64="secret")
        obj[edge+"cloudflare_r2_bucket.backups"] = dict(name=f"{REEF_BOX}-gw-backups")
        obj[edge+"cloudflare_zero_trust_access_application.gateway"] = dict(id="app", aud="aud", domain=names[2])
        for name in [*names, ssh, build]:
            addr = "cloudflare_dns_record"+move if name == build else edge+f'cloudflare_dns_record.gateway["{name}"]'
            obj[addr] = dict(name=name, proxied=True, ttl=1, type="CNAME",
                             content=("old" if name == ssh else "new")+".cfargotunnel.com")
        catch = dict(service="http_status:404")
        obj[edge+tunnel+"_config.gateway"] = dict(tunnel_id="old", config=dict(ingress=[
            dict(hostname=ssh, service="ssh://localhost:2222"), catch]))
        obj[tunnel+"_config"+move] = dict(tunnel_id="new", config=dict(ingress=[
            dict(hostname=build, service="ssh://localhost:2222"),
            dict(hostname=names[0], service="http://localhost:18790"),
            dict(hostname=names[1], service="http://localhost:18789", path="^/hubspot/webhook$"),
            dict(hostname=names[2], service="http://localhost:18789", origin_request=dict(
                access=dict(required=True, team_name="arcforgelabs", aud_tag=["aud"]))), catch]))
        rows = {}
        for addr, value in obj.items():
            change = dict(before=value, after=value.copy(), actions=["no-op"])
            if addr == old_disk and detaching:
                change.update(actions=["update"], after=dict(value, attached_to_instance=""))
            if addr in (old_host, old_group) and phase == "retire":
                change.update(actions=["delete"], after=None)
            rows[addr] = dict(address=addr, mode="managed", change=change)
        def gateway(i):
            return {REEF_BOX: dict(host=f"prod-gw-{REEF_BOX}-0{i}", account=REEF_BOX, server_id=uid(i),
                                    public_ips=["8.8.4.4" if i == 1 else "8.8.8.8"], ssh_hostname=ssh if i == 1 else build,
                                    tunnel_id="old" if i == 1 else "new", access_app_id="app", access_aud="aud",
                                    backup_bucket=f"{REEF_BOX}-gw-backups")}
        token = base64.b64encode(json.dumps(dict(a="account", t="new", s="secret")).encode()).decode()
        output = ["update" if detaching else "no-op"]
        outputs = dict(gateways=dict(actions=output, before=gateway(1 if detaching else 2), after=gateway(2)),
                       host_secrets=dict(actions=output, after_sensitive=True, after={REEF_BOX: dict(tunnel_token=token)}))
        plan = dict(format_version="1.2", resource_changes=list(rows.values()), output_changes=outputs)
        def read(kind, identity, absent=False):
            if identity is None:
                return [value for (name, _), value in live.items() if name == kind]
            if absent:
                self.assertNotIn((kind, identity), live)
                return None
            return live[kind, identity]
        return plan, pair, read, rows, live

    def test_reef_retire_two_plans_and_full_readback(self):
        bound = None
        for phase in ("detach", "retire"):
            for after in (False, True):
                plan, pair, read, _, _ = self.fixture(phase, after)
                proof = self.owner.reef_retire_plan(plan, phase, pair, read=read, after=after, previous=bound)
                if bound:
                    self.assertEqual(proof, bound)
                bound = proof

    def test_reef_retire_never_deletes_work_or_changes_routes(self):
        old = self.owner.REEF_OLD
        for change in (
                lambda r: r[old+"vultr_block_storage.worktrees"]["change"].update(actions=["delete"]),
                lambda r: r[f'vultr_instance.reef_move["{REEF_BOX}"]']["change"].update(actions=["update"]),
                lambda r: r[old+"vultr_instance.gateway"]["change"].update(actions=["delete", "create"]),
                lambda r: r[old+"vultr_firewall_group.gateway"].update(previous_address="foreign"),
                lambda r: r[old+"module.edge.cloudflare_r2_bucket.backups"]["change"].update(actions=["delete"]),
                lambda r: r[f'cloudflare_zero_trust_tunnel_cloudflared_config.reef_move["{REEF_BOX}"]'][
                    "change"]["before"]["config"]["ingress"][3]["origin_request"]["access"].update(required=False)):
            plan, pair, read, rows, _ = self.fixture("retire", False)
            change(rows)
            with self.assertRaises(ValueError):
                self.owner.reef_retire_plan(plan, "retire", pair, read=read)
        for key in ("extra", "firewall", "volume", "host", "output", "secret", "live", "unknown", "second", "offline"):
            plan, pair, read, rows, live = self.fixture("detach", False)
            if key == "extra":
                plan["resource_changes"].append(plan["resource_changes"][0])
            elif key == "second":
                live["block", "extra"] = dict(id="extra", attached_to_instance=pair["old"]["server_id"])
            elif key == "offline":
                live["instance", pair["new"]["server_id"]]["power_status"] = "stopped"
            elif key == "firewall":
                live["firewall_group", rows[old+"vultr_firewall_group.gateway"]["change"]["before"]["id"]]["instance_count"] = 2
            elif key == "volume":
                live["block", pair["old"]["disk_id"]]["attached_to_instance"] = pair["new"]["server_id"]
            elif key == "host":
                pair["old"]["server_id"] = pair["new"]["server_id"]
            elif key == "output":
                plan["output_changes"]["gateways"]["after"][REEF_BOX]["server_id"] = pair["old"]["server_id"]
            elif key == "secret":
                plan["output_changes"]["host_secrets"]["after_sensitive"] = False
            elif key == "live":
                rows[old+"vultr_block_storage.worktrees"]["change"]["after"]["live"] = False
            else:
                rows[old+"vultr_block_storage.worktrees"]["change"]["after_unknown"] = {"attached_to_instance": True}
            with self.assertRaises(ValueError):
                self.owner.reef_retire_plan(plan, "detach", pair, read=read)


class CustomerSnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.code = Path(tmp.name) / "code"
        self.old = self.code / "customers" / "prior"
        self.old.parent.mkdir(parents=True)
        self.old.write_text("keep")
        self.data = Path(tmp.name) / "data"
        self.src = self.data / "customers"
        self.src.mkdir(parents=True)
        for name in ("README.md", "support-ssh.json", "deny-terms.txt", "c00001.yaml", "c00002.yaml"):
            (self.src / name).write_text(Path(name).stem if name.endswith(".yaml") else "synthetic")
        self.forms = Path(tmp.name) / "forms.py"
        self.forms.write_text("def check(text): pass\ndef parse(text): return {'id': text}\n")
        reader = mock.patch.object(rs, "installed_source")
        reader.start().return_value.reader.return_value = str(self.forms)
        self.addCleanup(reader.stop)
        def git(*args):
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            return subprocess.check_output(["git", *args], cwd=self.data, env=env, text=True).strip()
        git("init", "-q")
        git("add", "-f", "customers")
        self.tree = git("rev-parse", git("write-tree") + ":customers")

    def test_plan_pins_distinguish_profile_workspace_and_new_data(self):
        config = self.code / "runner.json"
        config.write_text(json.dumps(dict(repo="o/code", data_repo="o/private")))
        rs.installed_source().source_identity.return_value = "a" * 40
        stack = "tofu/customers"
        with (mock.patch.object(rs, "CONFIG", str(config)), mock.patch.object(rs, "LOCK_DIR", str(self.code)),
              mock.patch.object(rs, "private_customers", return_value="b" * 40) as fetch):
            self.assertIsNone(rs.provider_customers("tofu/github", self.code))
            fetch.assert_not_called()
            for shared in ("tofu/console", "tofu/grafana", "tofu/estate"):
                self.assertRaises(rs.Refused, rs.provider_customers, shared, self.code)
                shared_path, pin = rs.provider_customers(shared, self.code, planning=True)
                Path(shared_path).write_text(pin)
                self.assertEqual(rs.provider_customers(shared, self.code), pin)
            path, data = rs.provider_customers(stack, self.code, planning=True)
            Path(path).write_text(data)
            self.assertEqual(rs.provider_customers(stack, self.code), data)
            self.assertRaises(rs.Refused, rs.provider_customers, stack, self.code, profile=True)
            self.assertRaises(rs.Refused, rs.provider_customers, stack + "@box-c00001", self.code)
            fetch.return_value = "c" * 40
            self.assertRaises(rs.Refused, rs.provider_customers, stack, self.code)

    def test_form_number_only_order_cut_also_checks_current_schema(self):
        legacy = self.code / "legacy.py"
        legacy.write_text("def check(text): return 1")
        rs.installed_source().reader.return_value = str(legacy)
        rs.installed_source().approved_file.return_value = str(self.forms)
        self.forms.write_text("def parse(text): return {}\ndef check(text): raise ValueError('private')")
        with self.assertRaisesRegex(rs.Refused, "^invalid customer record or filename$"):
            self.overlay()
        self.assertTrue(self.old.exists())

    def test_order_readiness_reads_only_public_commit_pins_and_slot_metadata(self):
        approved = rs.installed_source()
        approved.selected.return_value = SHA
        approved.snapshot.side_effect = [None, FileNotFoundError]
        with (mock.patch.object(rs, "host_lock", return_value=os.open(os.devnull, os.O_RDONLY)),
              mock.patch.object(rs, "diagnostic_file", side_effect=[SHA.encode(), b"hidden", b"b" * 40]) as read,
              mock.patch.object(rs.os, "lstat", side_effect=[FileNotFoundError,
                  mock.Mock(st_mode=0o100600, st_uid=0), mock.Mock(st_mode=0o120600, st_uid=0)])):
            result = rs.order_readiness(SHA)
        self.assertEqual(result, dict(console=dict(source=SHA, status="installed"), grafana=dict(status="invalid"),
                                      promoted=dict(source="b" * 40, status="unverified"), binding="absent",
                                      sandbox_read="present", sandbox_cancel="invalid"))
        self.assertEqual(read.call_count, 3)
        self.assertFalse(any("secrets" in call.args[0] for call in read.call_args_list))

    def test_handoff_only_reads_private_destination_and_revokes_writer_grant(self):
        tool, runner, sync, billing = (mock.Mock() for _ in range(4))
        repo = "o/private"
        tool.repos.return_value = dict(code="o/code", tracker=repo, data=repo)
        tool.installation_token.return_value = "fixture"
        runner.read_commit.return_value = "b" * 40
        runner.MARKER = "# runner"
        runner.LABELS = ["deploy", "order-runner"]
        runner.private_inventory.return_value = (dict.fromkeys(range(4)), [])
        sync.role_commit.return_value = SHA
        rs.installed_source().selected.return_value = SHA
        data = "c" * 40
        records = (data, [("c00001", "# runner synthetic")])
        def github(method, path, token):
            if method == "DELETE":
                self.assertEqual(path, "/installation/token")
                return {}
            self.assertEqual(method, "GET")
            self.assertTrue(path.startswith("/repos/o/private/"))
            return [] if "/pulls?" in path else {"name": path.split("/")[-1]}
        tool.github.side_effect = github
        with (mock.patch.object(rs, "host_lock", side_effect=lambda *a, **k: os.open(os.devnull, os.O_RDONLY)),
              mock.patch.object(rs, "load", side_effect=[tool, runner, sync, billing] * 5),
              mock.patch.object(rs, "private_records", return_value=records) as read):
            result = rs.customer_handoff(SHA)
            self.assertEqual(result, dict(active_readers="verified", writer_scope="verified", data=data,
                                          order_cut="b" * 40, order_reader="verified"))
            self.assertNotIn("synthetic", str(result))
            runner.private_write_target.assert_called_once()
            billing.private_boxes.assert_called_once_with(records[1], runner)
            sync.arcforge_boxes.assert_called_once()
            tool.github.assert_called_with("DELETE", "/installation/token", "fixture")
            runner.private_inventory.side_effect = ValueError("private")
            self.assertRaises(ValueError, rs.customer_handoff, SHA)
            tool.github.assert_called_with("DELETE", "/installation/token", "fixture")
            read.side_effect = [records, ("d" * 40, [])]
            self.assertRaises(rs.Refused, rs.customer_handoff, SHA)
            self.assertEqual(tool.installation_token.call_count, 2)
            read.side_effect = None
            read.reset_mock()
            runner.private_inventory.side_effect = None
            rs.installed_source().snapshot.side_effect = FileNotFoundError
            partial = rs.customer_handoff(SHA)
            self.assertEqual(partial, dict(result, order_reader="blocked-missing-installation"))
            self.assertEqual(read.call_args_list, [mock.call(SHA, repo)] * 2)
            rs.installed_source().snapshot.side_effect = ValueError("invalid receipt")
            self.assertRaises(ValueError, rs.customer_handoff, SHA)
            self.assertEqual(tool.installation_token.call_count, 3)

    def overlay(self):
        rs.overlay_customers(self.code, self.data, expected_tree=self.tree)

    def test_complete_replaces_prior_or_missing_copy(self):
        for prior in (True, False):
            if not prior:
                shutil.rmtree(self.old.parent)
            self.overlay()
            self.assertFalse(self.old.exists())
            self.assertEqual(sorted(p.name for p in self.src.iterdir()),
                             sorted(p.name for p in self.old.parent.iterdir()))

    def test_missing_changed_or_linked_preserves_prior(self):
        for path in list(self.src.iterdir()):
            path.unlink()
            with self.subTest(path=path.name), self.assertRaises(rs.Refused):
                self.overlay()
            path.write_text(path.stem if path.suffix == ".yaml" else "synthetic")
        row = self.src / "c00001.yaml"
        row.write_text("changed")
        with self.assertRaises(rs.Refused):
            self.overlay()
        row.unlink()
        row.symlink_to(self.src / "c00002.yaml")
        with self.assertRaises(rs.Refused):
            self.overlay()
        shutil.rmtree(self.src)
        self.src.mkdir()
        with self.assertRaises(rs.Refused):
            self.overlay()
        self.assertEqual(self.old.read_text(), "keep")

    def test_even_matching_tree_requires_approved_forms_and_matching_ids(self):
        for body in ("raise ValueError('sensitive')", "pass"):
            self.forms.write_text(f"def check(text): {body}\ndef parse(text): return {{'id': 'other'}}\n")
            with self.assertRaisesRegex(rs.Refused, "^invalid customer record or filename$"):
                self.overlay()
            self.assertEqual(self.old.read_text(), "keep")

    def test_failed_install_restores_prior(self):
        replace = os.replace
        def install(source, target):
            if Path(source).name == "checked":
                raise OSError("test install failure")
            replace(source, target)
        with mock.patch.object(os, "replace", side_effect=install), self.assertRaises(OSError):
            self.overlay()
        self.assertEqual(self.old.read_text(), "keep")

    def test_only_exact_complete_tree_from_private_main(self):
        repo = "example/data"
        info = dict(full_name=repo, private=True, default_branch="main", fork=False)
        commit = dict(sha="a"*40, tree=dict(sha="b"*40))
        entry = dict(path="customers", type="tree", mode="040000", sha=self.tree)
        tree = dict(sha="b"*40, truncated=False, tree=[entry])
        def read(*answers):
            return rs.customer_tree(mock.Mock(side_effect=answers), repo, commit["sha"])
        self.assertEqual(read(info, commit, tree), self.tree)
        for answers in ([dict(info, private=False)], [info, dict(commit, sha="d"*40)],
                        [info, commit, dict(tree, truncated=True)], [info, commit, dict(tree, tree=[])],
                        [info, commit, dict(tree, tree=[entry, entry])]):
            with self.assertRaises(rs.Refused):
                read(*answers)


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
        os.close(rs.host_lock(rs.ROLE_LOCK, shared=True, lock_dir=locks, wait=0))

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

    # One job in its own process: take <name> (default the role lock shared), as a gateway job does.
    JOB = ("import importlib.machinery, importlib.util, subprocess, sys\n"
           "loader = importlib.machinery.SourceFileLoader('rs', {path!r})\n"
           "rs = importlib.util.module_from_spec(importlib.util.spec_from_loader('rs', loader))\n"
           "loader.exec_module(rs)\n"
           "rs.LOCK_POLL = 0.05\n"
           "name = sys.argv[1] if len(sys.argv) > 1 else rs.ROLE_LOCK\n"
           "wait = float(sys.argv[2]) if len(sys.argv) > 2 else 0\n"
           "try:\n"
           "    fd = rs.host_lock(name, shared=name == rs.ROLE_LOCK, lock_dir={locks!r}, wait=wait)\n"
           "except rs.Refused as e:\n"
           "    sys.exit(str(e))\n")
    # ...then hold it; on "child" start one more job (role lock shared) as its child; on "end" stop.
    HOLD = ("print('held', flush=True)\n"
            "for line in sys.stdin:\n"
            "    if line.strip() == 'end':\n"
            "        break\n"
            "    child = subprocess.run([sys.executable, '-I', '-c', JOB])\n"
            "    print('child', child.returncode, flush=True)\n")

    def job(self, locks, *args):
        code = self.JOB.format(path=loader.path, locks=locks)
        return subprocess.run([sys.executable, "-I", "-c", code, *args], capture_output=True, text=True)

    def holder(self, locks):
        code = self.JOB.format(path=loader.path, locks=locks)
        running = subprocess.Popen([sys.executable, "-I", "-c", code + f"JOB = {code!r}\n" + self.HOLD],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.assertEqual(running.stdout.readline().strip(), "held")
        return running

    def say_to(self, running, line):
        running.stdin.write(line + "\n")
        running.stdin.flush()

    def role_run_waiting(self, locks, wait, err):
        """A role run in a thread; returns once it waits (it holds the marker)."""
        got = []
        role = threading.Thread(target=lambda: got.append(rs.host_lock(rs.ROLE_LOCK, lock_dir=locks, wait=wait)),
                                daemon=True)
        role.start()
        for _ in range(200):
            if "waiting: another job holds" in err.getvalue():
                break
            time.sleep(0.02)
        self.assertIn("waiting: another job holds", err.getvalue())  # the role run waits for the running job
        return role, got

    def test_a_waiting_role_run_goes_before_new_jobs(self):
        # Jobs that keep starting must not keep a waiting role run out (order runner workers).
        locks = os.path.join(self.dest, "locks")
        running = self.holder(locks)
        with mock.patch.object(rs, "LOCK_POLL", 0.05), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            role, got = self.role_run_waiting(locks, 10, err)
            # A new job queues behind the waiting role run.
            new = self.job(locks)
            self.assertNotEqual(new.returncode, 0)
            self.assertIn("a waiting gateway role run still holds", new.stderr)
            self.assertIn("gateway-role.intent", new.stderr)
            # A child of the running job (a box job's platform-tofu) does not: the role run waits for its parent.
            self.say_to(running, "child")
            self.assertEqual(running.stdout.readline().strip(), "child 0")
            self.say_to(running, "end")  # the running job ends; the role run is next
            running.wait(5)
            running.stdout.close()
            role.join(5)
        self.assertFalse(role.is_alive())
        self.assertEqual(len(got), 1)
        # The role run has the lock, so it frees the marker: new jobs queue on the lock itself.
        new = self.job(locks)
        self.assertIn("a gateway role run still holds", new.stderr)
        self.assertIn("gateway-role.lock", new.stderr)
        os.close(got[0])
        self.assertEqual(self.job(locks).returncode, 0)

    def test_a_new_job_waits_on_the_marker_holding_no_target_lock(self):
        # A job takes its target lock first. If it held it while it waited on the marker, a child of
        # the running job that needs that target would wait for it: a cycle until LOCK_WAIT.
        locks = os.path.join(self.dest, "locks")
        running = self.holder(locks)
        with mock.patch.object(rs, "LOCK_POLL", 0.05), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            role, got = self.role_run_waiting(locks, 10, err)
            code = self.JOB.format(path=loader.path, locks=locks)
            waiter = subprocess.Popen([sys.executable, "-I", "-c", code, "console", "3"],
                                      stderr=subprocess.PIPE, text=True)
            time.sleep(0.3)
            # While the new job waits, its target is free: the running job's child can take it.
            target = os.open(os.path.join(locks, "console.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
            fcntl.flock(target, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.close(target)
            self.say_to(running, "end")
            running.wait(5)
            running.stdout.close()
            role.join(5)
            os.close(got[0])  # the role run ends
            out = waiter.communicate(timeout=10)[1]
            waiter.stderr.close()
        self.assertEqual(waiter.returncode, 0, out)
        self.assertIn("waiting: a waiting gateway role run holds", out)  # it waited on the marker, then ran

    def test_a_role_run_that_stops_at_its_limit_frees_the_marker(self):
        locks = os.path.join(self.dest, "locks")
        running = self.holder(locks)
        with mock.patch.object(rs, "LOCK_POLL", 0.05), mock.patch("sys.stderr", new_callable=io.StringIO):
            with self.assertRaises(rs.Refused):
                rs.host_lock(rs.ROLE_LOCK, lock_dir=locks, wait=0.2)  # gives up at its limit
        new = self.job(locks)  # another process, holding nothing: it checks the marker
        self.assertEqual(new.returncode, 0, new.stderr)
        self.say_to(running, "end")
        running.wait(5)
        running.stdout.close()

    def test_platform_tofu_honours_the_marker(self):
        with open(os.path.join(HERE, "..", "files", "platform-tofu")) as f:
            tofu = f.read()
        funcs = tofu[tofu.index("wait_lock() {"):tofu.index("lock() { # one OpenTofu run")]
        locks = os.path.join(self.dest, "locks")
        os.makedirs(locks, 0o700)
        script = ("set -e; die() { echo \"$*\" >&2; exit 1; }; root_dir() { :; }; "
                  f"LOCK_DIR={locks}; LOCK_WAIT=0; {funcs}\nrole_shared; echo ran")
        mark = os.open(os.path.join(locks, "gateway-role.intent"), os.O_WRONLY | os.O_CREAT, 0o600)
        fcntl.flock(mark, fcntl.LOCK_EX)  # a role run waits for the lock
        # A new run (not started by a job that holds the role lock) waits behind the role run.
        out = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("waiting: a waiting gateway role run holds", out.stderr)
        self.assertNotIn("ran", out.stdout)
        # A run started by a job that holds the role lock skips the marker (this test becomes that job).
        role = os.open(os.path.join(locks, "gateway-role.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
        fcntl.flock(role, fcntl.LOCK_SH)
        out = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ran"), out.stderr)
        os.close(role)
        os.close(mark)
        out = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "ran"), out.stderr)

    def test_platform_tofu_waits_on_the_marker_before_its_stack_lock(self):
        # lock(): the marker before fd 9, so a waiting run never holds a stack that a running job's child needs.
        with open(os.path.join(HERE, "..", "files", "platform-tofu")) as f:
            tofu = f.read()
        start = tofu.index("wait_lock() {")
        funcs = tofu[start:tofu.index("\n}\n", tofu.index("lock() { # one OpenTofu run")) + 3]
        locks = os.path.join(self.dest, "locks")
        os.makedirs(locks, 0o700)
        script = ("set -e; die() { echo \"$*\" >&2; exit 1; }; root_dir() { :; }; no_apply_running() { :; }; "
                  f"workspace=; LOCK_DIR={locks}; LOCK_WAIT=5; {funcs}\nlock console; echo ran")
        mark = os.open(os.path.join(locks, "gateway-role.intent"), os.O_WRONLY | os.O_CREAT, 0o600)
        fcntl.flock(mark, fcntl.LOCK_EX)  # a role run waits for the lock
        run = subprocess.Popen(["bash", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for _ in range(200):
            if os.path.exists(os.path.join(locks, "console.lock")) or run.poll() is not None:
                break
            time.sleep(0.02)
        time.sleep(0.3)
        # While it waits on the marker, the stack is free.
        stack = os.open(os.path.join(locks, "console.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
        fcntl.flock(stack, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.close(stack)
        os.close(mark)  # the role run has the lock and ends
        out, err = run.communicate(timeout=10)
        self.assertEqual((run.returncode, out.strip()), (0, "ran"), err)
        self.assertIn("waiting: a waiting gateway role run holds", err)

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

    def test_console_hold_survives_unlock_and_allows_reports(self):
        locks = os.path.join(self.dest, "locks")
        hold = Path(self.dest, "console-2059.hold")
        with mock.patch.object(rs, "CONSOLE_HOLD", str(hold)):
            for name in ("console", "order-runner-console"):
                with mock.patch.object(rs, "wait_flock", wraps=rs.wait_flock) as wait:
                    hold.touch()
                    with self.assertRaisesRegex(rs.Refused, "pending verification"):
                        rs.host_lock(name, lock_dir=locks, wait=0)
                    self.assertEqual(wait.call_args.args[2], os.path.join(locks, name + ".lock"))
                hold.unlink()
                os.close(rs.host_lock(name, lock_dir=locks, wait=0))
            hold.symlink_to("missing")
            with self.assertRaisesRegex(rs.Refused, "pending verification"):
                rs.host_lock("order-runner-console", lock_dir=locks, wait=0, console_report=True)
            with self.assertRaisesRegex(rs.Refused, "pending verification"):
                rs.host_lock("console", lock_dir=locks, wait=0)
            os.close(rs.host_lock("console", lock_dir=locks, wait=0, console_report=True))
            os.close(rs.host_lock("grafana", lock_dir=locks, wait=0))

    def test_console_hold_covers_both_tofu_lock_paths(self):
        source = (Path(HERE).parent / "files/platform-tofu").read_text()
        funcs = source[source.index("wait_lock() {"):source.index("\n}\n", source.index("lock() { # one OpenTofu run")) + 3]
        script = """set -eu
die() { echo "$*" >&2; exit 1; }
root_dir() { :; }
no_apply_running() { :; }
workspace=; LOCK_DIR=$PWD; APPLIED_DIR=$PWD; LOCK_WAIT=1
""" + funcs + """
if [ "$2" = inherited ]; then
    exec 5>"$1.lock"; flock -x 5
    PLATFORM_TOFU_STATE_LOCK=5; PLATFORM_TOFU_JOB=reviewed-apply
fi
lock "$1"
"""
        def run(name, mode):
            return subprocess.run(["bash", "-c", script, "test", name, mode],
                                  cwd=self.dest, capture_output=True, text=True, timeout=5)
        hold = Path(self.dest, "console-2059.hold")
        for mode in ("ordinary", "inherited"):
            hold.touch()
            result = run("console", mode)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Console release pending verification", result.stderr)
            self.assertEqual(run("grafana", mode).returncode, 0)
            hold.unlink()
            self.assertEqual(run("console", mode).returncode, 0)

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

    def test_tools_root_is_the_shelf_of_this_file_or_usr_local(self):
        sha = "0123456789abcdef" * 2 + "01234567"
        self.assertEqual(rs.tools_root(f"/opt/platform-tools/releases/{sha}/sbin/platform-tofu"),
                         f"/opt/platform-tools/releases/{sha}")
        self.assertEqual(rs.tools_root(f"/opt/platform-tools/releases/{sha}/libexec/platform-runner/x"),
                         f"/opt/platform-tools/releases/{sha}")
        for path in ("/usr/local/sbin/platform-tofu", "/opt/platform-tools/releases/main/sbin/x",
                     f"/opt/platform-tools/releases/{sha.upper()}/sbin/x", f"/opt/platform-tools/releases/{sha}",
                     f"/opt/other/releases/{sha}/sbin/x", os.path.join(HERE, "..", "files", "platform-role-self")):
            self.assertEqual(rs.tools_root(path), "/usr/local", path)
        self.assertEqual(rs.LIBEXEC, "/usr/local/libexec/platform-runner")  # not on a shelf: as before

    def test_gateway_scripts_call_the_tools_of_their_own_shelf(self):
        # A fixed /usr/local path would call the current shelf, not the one the job started on.
        files = os.path.join(HERE, "..", "files")
        root = os.path.join(HERE, "..", "..", "..", "..")
        allowed = {"platform-operator-command", "platform-go-claim", "platform-job-context"}  # sudo admits fixed paths only; it holds no lock
        with open(os.path.join(HERE, "..", "defaults", "main.yml")) as f:
            defaults = f.read()
        mint = defaults[defaults.index("platform_mint_scripts:"):]
        mint = mint[:re.search(r"\n\S", mint[1:]).start() + 1]  # the list only
        paths = [os.path.join(files, n) for n in sorted(os.listdir(files))]
        paths += [os.path.join(root, src) for src in re.findall(r"src: (\S+)", mint)]
        self.assertGreater(len(paths), 40)
        for path in paths:
            name = os.path.basename(path)
            if name in allowed or not os.path.isfile(path) or "." in name and not name.endswith((".py", ".sh")):
                continue
            with open(path) as f:
                for n, line in enumerate(f, 1):
                    code = line.split("#", 1)[0]
                    if (name == "platform-ordinary-provider" and 'tail[0] not in (public,' in code
                            and 'tail[1:] != expected' in code):
                        continue  # fixed sudo original-command identity, not a tool call
                    if (name == "platform-ordinary-provider" and code.strip() ==
                            'owner = str(root_file("/usr/local/sbin/platform-role-self"))'):
                        continue  # custody check on the plain sudo entrypoint, not execution
                    if (name == "platform-role-direct" and code.strip() ==
                            'journals = self.load("direct_journal", "/usr/local/libexec/platform-runner/platform-operator-command")'):
                        continue  # read/write the fixed journal protocol under the role lock
                    if name == "mint-token" and code.startswith("WINDOW_TOOL_ROOTS = "):
                        self.assertEqual(code.strip(), 'WINDOW_TOOL_ROOTS = ("/opt/platform-tools/releases/", "/usr/local/sbin/", "/usr/local/libexec/platform-runner/")')
                        continue  # caller trust labels, not a tool invocation
                    if "PATH" in code:
                        continue  # a search path, not a tool
                    with self.subTest(file=path, line=n):
                        self.assertNotRegex(code, r"/usr/local/(sbin/|libexec/platform-runner)")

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
            for argv in ([], ["Main"], [SHA[:39]], [SHA, "-e"], [SHA + "0"], ["--check"], ["tools"],
                         ["Tools", SHA], [SHA, "tools"], ["tools", SHA, "--check"], ["tools", "tools"],
                         ["check"], ["check", "tools", SHA], ["Beta"], ["v2026.11"], ["v2026.11.1-rc.1"],
                         ["v2026.011.1"], ["v2026.11.1-beta.0"], ["2026.11.1"], ["v2026.11.1-beta.1.2"]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    rs.main(argv)

    def test_a_tools_run_holds_its_own_lock_and_the_role_lock_shared(self):
        shared = [mock.call(rs.TOOLS_LOCK), mock.call(rs.ROLE_LOCK, shared=True)]
        for argv, locks in ((["tools", SHA], shared), (["check", SHA], shared),
                            ([SHA], [mock.call(rs.ROLE_LOCK)])):
            with self.subTest(argv=argv), mock.patch.object(rs.os, "geteuid", return_value=0), \
                    mock.patch.object(rs, "host_lock") as lock, \
                    mock.patch.object(rs, "require_owner_go"), mock.patch.object(rs, "validate_role_source"), \
                    mock.patch.object(rs, "TARGET", os.path.join(self.dest, "missing")):
                self.assertEqual(rs.main(argv), 1)  # stops at the missing target file
                self.assertEqual(lock.call_args_list, locks)

    def test_a_tools_run_fills_the_shelf_only_after_a_clean_check(self):
        log = os.path.join(self.dest, "argv")
        fake = os.path.join(self.dest, "ansible-playbook")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\necho \"$*\" >>" + log + "\nprintf '%b\\n' \"$RECAP\"\nexit \"${CODE:-0}\"\n")
        os.chmod(fake, 0o755)
        check = " ".join([*rs.command("gw")[1:], "--check", "--skip-tags", "shelf"])
        fill = " ".join([*rs.command("gw")[1:], "--tags", "shelf"])
        clean = "gw : ok=40 changed=0 unreachable=0 failed=0 skipped=9 rescued=0 ignored=0"
        # Each count is checked on its own: the exit code is 0 in each bad case.
        bad = [clean.replace(f"{k}=0", f"{k}=1") for k in rs.CLEAN]
        for recap, code, ran in ((clean, "0", [check, fill]),
                                 *((line, "0", [check]) for line in bad),
                                 (clean.replace(" ignored=0", ""), "0", [check]),  # a count is missing
                                 (clean + "\\n" + clean.replace("gw", "other"), "0", [check]),  # two hosts
                                 (clean, "1", [check]),
                                 ("no recap line", "0", [check])):
            with self.subTest(recap=recap, code=code):
                if os.path.exists(log):
                    os.remove(log)
                env = {"PATH": f"{self.dest}:/usr/bin:/bin", "RECAP": recap, "CODE": code}
                before_install = mock.Mock()
                with mock.patch("sys.stdout", new=io.StringIO()):
                    result = rs.tools_only("gw", self.dest, env, before_install=before_install)
                with open(log) as f:
                    self.assertEqual(f.read().splitlines(), ran)
                self.assertEqual(before_install.call_count, int(len(ran) == 2))
                self.assertEqual(result, 0 if len(ran) == 2 else 1)

    def test_interrupted_tools_precheck_does_not_start_install(self):
        before_install = mock.Mock()
        with mock.patch.object(rs, "run_counted", return_value=(-15, [])) as run:
            self.assertEqual(rs.tools_only("gw", self.dest, {}, before_install=before_install), -15)
        run.assert_called_once()
        before_install.assert_not_called()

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

    def test_a_check_runs_the_whole_role_in_check_mode_with_its_diff(self):
        log = os.path.join(self.dest, "argv")
        fake = os.path.join(self.dest, "ansible-playbook")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\necho \"$*\" >>" + log + "\necho 'gw : ok=40 changed=2 unreachable=0 failed=0'\nexit 0\n")
        os.chmod(fake, 0o755)
        env = {"PATH": f"{self.dest}:/usr/bin:/bin"}
        with mock.patch("sys.stdout", new=io.StringIO()), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertEqual(rs.check_only("gw", self.dest, env), 0)
        with open(log) as f:
            self.assertEqual(f.read().splitlines(), [" ".join([*rs.command("gw")[1:], "--check", "--diff"])])
        self.assertIn("changed=2", err.getvalue())

    def test_a_check_writes_no_installed_commit(self):
        with mock.patch.object(rs.os, "geteuid", return_value=0), mock.patch.object(rs, "host_lock"), \
                mock.patch.object(rs, "require_owner_go"), mock.patch.object(rs, "validate_role_source"), \
                mock.patch.object(rs, "record") as record, mock.patch.object(rs, "check_only", return_value=0) as check, \
                mock.patch.object(rs, "TARGET", os.path.join(self.dest, "target")), \
                mock.patch.object(rs, "CONFIG", os.path.join(self.dest, "runner.json")), \
                mock.patch.object(rs, "WORK", self.dest), mock.patch.object(rs, "not_older"), \
                mock.patch.object(rs, "resolve", return_value=SHA), mock.patch.object(rs, "unpack"), \
                mock.patch.object(rs, "load") as load:
            with open(rs.TARGET, "w") as f:
                f.write("gw\n")
            with open(rs.CONFIG, "w") as f:
                f.write('{"repo": "o/r"}')
            load.return_value.tarball.return_value.__enter__.return_value = io.BytesIO()
            self.assertEqual(rs.main(["check", SHA]), 0)
            record.assert_not_called()
            self.assertEqual(check.call_args[0][:2], ("gw", os.path.join(self.dest, "check-" + SHA, "ansible")))

    def test_attended_role_checks_exact_target_source_and_approval_before_execution(self):
        for mode in (None, "check", "tools"):
            for target, approved in (("prod-forge-gateway", True),
                                     ("prod-forge-gateway", False), ("other-gateway", True)):
                with self.subTest(mode=mode, target=target, approved=approved), tempfile.TemporaryDirectory() as work:
                    target_file, config_file = Path(work) / "target", Path(work) / "runner.json"
                    target_file.write_text(target + "\n")
                    config_file.write_text('{"repo": "arcforgelabs/platform"}')
                    approvals = mock.Mock(mode=mode)
                    if not approved:
                        approvals.authorize.side_effect = ValueError("denied")
                    argv = [mode, SHA] if mode else [SHA]
                    with ExitStack() as stack:
                        stack.enter_context(mock.patch.multiple(rs, TARGET=target_file, CONFIG=config_file, WORK=work))
                        stack.enter_context(mock.patch.object(rs.os, "geteuid", return_value=0))
                        for name in ("validate_role_source", "finish_install", "source_digest", "not_older", "unpack"):
                            stack.enter_context(mock.patch.object(rs, name))
                        lock = stack.enter_context(mock.patch.object(rs, "host_lock", side_effect=[3, 4]))
                        arc = stack.enter_context(mock.patch.object(rs, "require_owner_go"))
                        record = stack.enter_context(mock.patch.object(rs, "record"))
                        role = stack.enter_context(mock.patch.object(rs, "full_role", return_value=0))
                        check = stack.enter_context(mock.patch.object(rs, "check_only", return_value=0))
                        def install_tools(*args, before_install, **kwargs):
                            before_install()
                            return 0
                        tools = stack.enter_context(mock.patch.object(rs, "tools_only", side_effect=install_tools))
                        resolve = stack.enter_context(mock.patch.object(rs, "resolve", return_value=SHA))
                        ci = stack.enter_context(mock.patch.object(rs, "ci_gate_passed"))
                        load = stack.enter_context(mock.patch.object(rs, "load"))
                        stack.enter_context(mock.patch("sys.stdout", new=io.StringIO()))
                        result = rs.main(argv, direct=approvals)
                    locks = [mock.call(rs.ROLE_LOCK)] if not mode else [
                        mock.call(rs.TOOLS_LOCK), mock.call(rs.ROLE_LOCK, shared=True),
                    ]
                    self.assertEqual(lock.call_args_list, locks)
                    arc.assert_not_called()
                    if target != "prod-forge-gateway":
                        resolve.assert_not_called()
                        approvals.qualify.assert_not_called()
                        approvals.authorize.assert_not_called()
                    else:
                        self.assertFalse(resolve.call_args.kwargs["trains"])
                        ci.assert_called_once_with("arcforgelabs/platform", SHA)
                        self.assertEqual(approvals.mock_calls, [
                            mock.call.qualify(load.return_value.github, "arcforgelabs/platform", load.return_value.installation_token.return_value),
                            mock.call.authorize(target, SHA),
                        ])
                    ok = target == "prod-forge-gateway" and approved
                    self.assertEqual(result, 0 if ok else 1)
                    if ok and mode != "check":
                        record.assert_called_once_with(SHA)
                    else:
                        record.assert_not_called()
                    for selected, runner in ((None, role), ("check", check), ("tools", tools)):
                        if ok and mode == selected:
                            options = dict(runner.call_args.kwargs)
                            if mode == "tools":
                                self.assertTrue(callable(options.pop("before_install")))
                            self.assertEqual(options, {"lock_fds": (3, 4)} if mode else {"lock_fd": 3})
                        else:
                            runner.assert_not_called()

    def test_direct_operation_cannot_change_after_selection(self):
        cases = ((None, ["check", SHA]), ("check", ["tools", SHA]), ("tools", [SHA]))
        with mock.patch.object(rs.os, "geteuid", return_value=0), mock.patch.object(rs, "host_lock") as lock:
            for selected, argv in cases:
                with self.subTest(selected=selected, argv=argv), self.assertRaisesRegex(ValueError, "selected role operation"):
                    rs.main(argv, direct=mock.Mock(mode=selected))
            lock.assert_not_called()

    def test_link_order_plan(self):
        direct = rs.load("link_plan_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        native = rs.load("link_provider", os.path.join(HERE, "..", "files", "platform-ordinary-provider"))
        self.assertTrue(native.link_apply(["apply", "tofu/tailscale", SHA]))
        for args in (["plan", "tofu/tailscale", SHA], ["apply", "tofu/tailscale", SHA, "extra"],
                     ["apply", "tofu/tailscale", SHA[:8]], ["apply", "tofu/other", SHA]):
            self.assertFalse(native.link_apply(args))
        digest = direct.link_policy_digest
        self.assertEqual(digest('{"x":"//,}", // note\n}'), digest('{"x":"//,}"}'))
        self.assertNotEqual(digest('{"x":",}"}'), digest('{"x":"}"}'))
        with self.assertRaises(ValueError):
            digest('{"x":1,"x":2}')
        change = dict(actions=["update"], before={"acl": "old"}, after={"acl": "new"})
        row = dict(address="tailscale_acl.policy", mode="managed", type="tailscale_acl", change=change)
        plan = dict(resource_changes=[row])
        with mock.patch.object(direct, "link_policy_digest", side_effect={
                "old": direct.BASE_ACL,
                "new": direct.CONSOLE_ACL,
                "other": "f" * 64}.__getitem__):
            direct.link_plan(plan, "console-2059-connect")
            with self.assertRaises(ValueError):
                direct.link_plan(plan, "console-2059-disconnect")
            reverse = dict(change, before=change["after"], after=change["before"])
            removal = dict(resource_changes=[dict(row, change=reverse)])
            direct.link_plan(removal, "console-2059-disconnect")
            with self.assertRaises(ValueError):
                direct.link_plan(removal, "console-2059-connect")
            with self.assertRaises(ValueError):
                direct.link_plan(plan, direct.LINK_ORDER)
            with self.assertRaises(ValueError):
                direct.link_plan(dict(plan, resource_drift=[row]), "console-2059-connect")
            with self.assertRaises(ValueError):
                direct.link_plan(dict(resource_changes=[row, dict(previous_address="a", change=dict(actions=["no-op"]))]), "console-2059-connect")
            for delta in (dict(actions=["delete"]), dict(before={"acl": "other"}),
                          dict(after={"acl": "other"}), dict(after_unknown={"acl": True}),
                          dict(after={"acl": "new", "other": 1})):
                with self.assertRaises(ValueError):
                    direct.link_plan(dict(resource_changes=[dict(row, change=dict(change, **delta))]), "console-2059-connect")
            with self.assertRaises(ValueError):
                direct.link_plan(dict(resource_changes=[row, row]), "console-2059-connect")

    def test_link_refresh_only_same_original_acl(self):
        direct = rs.load("link_refresh_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        old = dict(id="stable", acl='{"src":["one"],"dst":["two"],}')
        live = dict(old, acl='// formatted\n{ "dst": ["two"], "src": ["one"] }')
        change = dict(before=old, after=live, actions=["update"])
        row = dict(mode="managed", address="tailscale_acl.policy", type="tailscale_acl", change=change)
        plan = dict(resource_drift=[row])
        base = direct.link_policy_digest(old["acl"])
        direct.link_refresh(plan, live, base)
        self.assertFalse(direct.link_equal({"field": False}, {"field": 0}))
        for mask in (None, [], {"acl": 0}, {"acl": ""}, {"acl": None}):
            self.assertTrue(direct.link_unknown({"after_unknown": mask}))
        for bad in (dict(resource_drift=[row, row]), dict(resource_drift=None)):
            with self.assertRaises(ValueError):
                direct.link_refresh(bad, live, base)
        with self.assertRaises(ValueError):
            direct.link_refresh(plan, old, base)
        for delta in (dict(actions=["delete"]), dict(importing={}), dict(after_unknown={"acl": True}),
                      dict(before=dict(old, id="other")), dict(before=dict(old, field=False)),
                      dict(before=dict(old, acl='{"src":["other"],"dst":["two"]}'))):
            with self.assertRaises(ValueError):
                direct.link_refresh(dict(resource_drift=[dict(row, change=dict(change, **delta))]), live, base)
        for delta in (dict(address="other"), dict(mode="data"), dict(index=0),
                      dict(deposed="prior"), dict(previous_address="other")):
            with self.assertRaises(ValueError):
                direct.link_refresh(dict(resource_drift=[dict(row, **delta)]), live, base)

    def test_workspace_access_preparation(self):
        d = rs.load("access_write", os.path.join(HERE, "..", "files", "platform-role-direct"))
        native = rs.load("access_native_write", os.path.join(HERE, "..", "files", "platform-ordinary-provider"))
        status = d.Approval(rs, None, Path(HERE), ["status", d.ACCESS_WRITE_ORDER])
        self.assertEqual(status.account, d.ACCESS_WRITE_ACCOUNT)
        self.assertTrue(status.account.startswith("samuel-direct"))
        tasks = (Path(HERE).parent / "tasks/operators.yml").read_text()
        self.assertIn("    - /var/lib/platform-operator-journal/" + status.account, tasks.splitlines())
        argv = ["apply", "tofu/clawrouter-access", SHA]
        self.assertTrue(native.access_apply(argv))
        self.assertFalse(native.access_apply(argv + ["--other"]))
        self.assertFalse(native.access_apply(["apply", "tofu/clawrouter-staging", SHA]))
        self.assertEqual(d.access_digest(Path(HERE).resolve().parents[3] / "tofu/clawrouter-access"), d.ACCESS_DIGEST)
        prefix = "cloudflare_zero_trust_access_"
        rows = [dict(address=prefix + key, mode="managed", change=dict(actions=["no-op"], before={"id": "kept"}))
                for key in ("application.console", "policy.gateway", "policy.samuel[0]", "service_token.gateway")]
        common = dict(account_id="fdc03af65091401927c0557d895df743", session_duration="15m")
        def add(key, **values):
            rows.append(dict(address=prefix + key, mode="managed",
                             change=dict(actions=["create"], after=dict(common, **values))))
        add("application.workspace_status[0]", domain="clawrouter-staging.arcforge.au/workspace",
            allowed_idps=["378de144-7939-45fd-a9a7-027d372644e8"], http_only_cookie_attribute=True,
            app_launcher_visible=False)
        for role in ("admin", "status"):
            add(f'policy.workspace_console["{role}"]', name="ClawRouter - Workspace " + role,
                decision="allow", mfa_config=dict(allowed_authenticators=["security_key"],
                                                 mfa_disabled=False, session_duration="0m"))
        plan = dict(resource_changes=rows, output_changes={"workspace_status_aud": dict(actions=["create"])})
        d.access_changes(dict(plan, checks=[dict(status="pass")]))
        update = dict(actions=["update"])
        for key in ("console_aud", "gateway_access_client_id", "gateway_access_client_secret",
                    "workspace_status_aud", "private-unrecognised"):
            with self.assertRaises(ValueError) as stopped:
                d.access_changes(dict(plan, output_changes={key: update}), verify_inventory=lambda *_: True)
            self.assertNotIn("private-unrecognised", str(stopped.exception))
        inventory = dict(plan, output_changes=dict(access_apps_on_host=update))
        with self.assertRaisesRegex(ValueError, "unexpected Access output access_apps_on_host update"):
            d.access_changes(inventory)
        d.access_changes(inventory, verify_inventory=lambda p, c: p is inventory and c is update)
        for status in ("fail", "unknown", "error", None):
            with self.assertRaises(ValueError):
                d.access_changes(dict(plan, checks=[dict(status=status)]))
        for change in (dict(resource_drift=[rows[0]]), dict(resource_changes=rows[:-1]),
                       dict(resource_changes=rows + [rows[-1]]), dict(output_changes={"other": dict(actions=["update"])})):
            with self.assertRaises(ValueError):
                d.access_changes(dict(plan, **change))
        for row, delta in ((rows[0]["change"], dict(actions=["update"])),
                           (rows[4]["change"]["after"], dict(domain="other")),
                           (rows[5]["change"], dict(importing={"id": "other"})),
                           (rows[6]["change"]["after"]["mfa_config"], dict(mfa_disabled=True))):
            with mock.patch.dict(row, delta), self.assertRaises(ValueError):
                d.access_changes(plan)

    def test_access_order_stays_spent(self):
        direct = rs.load("access_write_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        ledger = rs.load("workspace_ledger", os.path.join(HERE, "..", "files", "platform-operator-command"))
        with tempfile.TemporaryDirectory() as root:
            ledger.JOURNAL = Path(root)
            path = ledger.journal_file(direct.ACCESS_WRITE_ACCOUNT)
            path.parent.mkdir(mode=0o700)
            events = ["open", "review", "start", "end", "verify", "close"]
            for action in events:
                direct.access_receipt(ledger, action, SHA, "a" * 64, 0)
            rows = ledger.journal_entries(direct.ACCESS_WRITE_ACCOUNT, strict=True)
            self.assertEqual([row["event"] for row in rows], events)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(ledger.journal_entries(direct.ACCESS_ACCOUNT, strict=True), [])
        for failure in ("start", "end", "verify", None):
            rows = []
            journal = mock.Mock()
            journal.journal_entries.return_value = rows

            def append(account, row, *, durable):
                self.assertTrue(durable)
                self.assertEqual(account, direct.ACCESS_WRITE_ACCOUNT)
                rows.append(row)

            journal.journal_append.side_effect = append
            for event in ("open", "review", "start", "end", "verify", "close"):
                if event == "start":
                    with self.assertRaises(ValueError):
                        direct.access_receipt(journal, event, SHA, "b" * 64, 0)
                direct.access_receipt(journal, event, SHA, "a" * 64, int(event == failure and event != "start"))
                if event == failure:
                    break
            for replay in ("open", "start", "close"):
                with self.assertRaises(ValueError):
                    direct.access_receipt(journal, replay, SHA, "a" * 64, 0)

    def test_link_order_stays_spent(self):
        direct = rs.load("link_journal_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        self.assertEqual(direct.Approval(rs, None, Path(HERE), ["status", direct.LINK_ORDER]).account,
                         direct.LINK_ACCOUNT)
        self.assertEqual(len(set(direct.CONSOLE_LINKS.values())), 2)
        for order, owner in direct.CONSOLE_LINKS.items():
            self.assertNotEqual(owner, direct.LINK_ACCOUNT)
            self.assertEqual(direct.Approval(rs, None, Path(HERE), ["status", order]).account, owner)
        with mock.patch.object(direct, "datetime", wraps=direct.datetime) as clock:
            clock.now.return_value = direct.datetime(2027, 1, 31, tzinfo=direct.timezone.utc)
            for event in ("open", "review", "start"):
                with self.assertRaisesRegex(ValueError, "expired"):
                    direct.link_receipt(mock.Mock(), "console-2059-connect", event, SHA, "a" * 64, 0)
        order = "console-2059-disconnect"
        for failure in ("start", "end", "verify", None):
            rows = []
            journal = mock.Mock()
            journal.journal_entries.return_value = rows

            def append(account, row, *, durable):
                self.assertTrue(durable)
                self.assertEqual(account, direct.CONSOLE_LINKS[order])
                rows.append(row)

            journal.journal_append.side_effect = append
            for event in ("open", "review", "start", "end", "verify", "close"):
                if event == "start":
                    with self.assertRaises(ValueError):
                        direct.link_receipt(journal, order, event, SHA, "b" * 64, 0)
                direct.link_receipt(journal, order, event, SHA, "a" * 64, int(event == failure and event != "start"))
                if event == failure:
                    break
            for replay in ("open", "start", "close"):
                with self.assertRaises(ValueError):
                    direct.link_receipt(journal, order, replay, SHA, "a" * 64, 0)

    def test_console_order_plan_is_fixed_and_redacts_the_tail(self):
        direct = rs.load("console_plan_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        sha, journal = SHA, direct.CONSOLE_ORDER
        for cmd in direct.CONSOLE_PLAN:
            self.assertEqual(direct.parse_request([cmd, sha, journal]), (sha, journal, None))
            for args in ([cmd, sha[:12], journal], [cmd, sha, "another"], [cmd, sha, journal, "apply"],
                         ["console-plan-2399", "5bd54359cc7f91a388ab1ab621cfaca091810731", "console-2399-release-5bd54359"]):
                with self.assertRaises(ValueError):
                    direct.parse_request(args)
        plan = (b'  # cloudflare_workers_script.console["private"] will be updated in-place\n'
                b'  ~ content_sha256 = "before" -> "after"\n  ~ private_field = "private"\n'
                b'\x1b[1mPlan:\x1b[0m 0 to add, 1 to change, 0 to destroy.\n')
        self.assertEqual(direct.console_plan_tail(plan), [
            "add=0 change=1 destroy=0", "resources=cloudflare_workers_script.console",
            "attributes=content_sha256,other"])
        self.assertEqual(direct.console_plan_tail(plan + plan), ["plan counts unavailable; reconcile"])
        listing = b"  # cloudflare_workers_kv.claws will be updated in-place\nPlan: 0 to add, 1 to change, 0 to destroy.\n"
        self.assertIn("resources=cloudflare_workers_kv.claws", direct.console_plan_tail(listing))

    def test_reef_archive_gate_reads_only_checked_evidence(self):
        tofu = (Path(HERE).parent / "files/platform-tofu").read_text()
        gate = tofu[tofu.index("archive_plan_gate() {"):].split("\n}\n", 1)[0] + "\n}\n"
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "tfplan").write_bytes(b"fixture")
            digest = hashlib.sha256(b"fixture").hexdigest()
            def run(view, key=digest):
                command = gate + f"""
tmp="$1"; workspace=box-{REEF_BOX}
tofu() {{ exit 97; }}
archive_plan_gate reef-build-reject "$tmp/tfplan" "$2" "$3"
"""
                return subprocess.run(["bash", "-ec", command, "_", directory, key, view],
                                      capture_output=True, check=False).returncode
            adds = [{"change": {"actions": ["create"]}}] * 10
            events = [dict(type="planned_change", change=dict(action="create"))] * 10
            events.append(dict(type="change_summary", changes={"operation": "plan", "add": 10, "change": 0,
                                                              "remove": 0, "import": 0, "forget": 0}))
            for deletion in (False, True):
                if deletion:
                    adds.append(dict(change=dict(actions=["delete", "create"])))
                    events.insert(0, dict(type="planned_change", change=dict(action="delete")))
                (folder / "reef.json").write_text(json.dumps(dict(resource_changes=adds)))
                (folder / "reef-events").write_text("\n".join(map(json.dumps, events)))
                for view in ("events", "json"):
                    self.assertEqual(run(view), int(deletion))
                    self.assertNotEqual(run(view, "0" * 64), 0)
            self.assertNotEqual(run("other"), 0)

    def test_reef_refresh_known_collection_masks(self):
        direct = rs.load("reef_masks", os.path.join(HERE, "..", "files", "platform-role-direct"))
        old = dict(id="same", kvm="old", tags=["customer", "env:prod"], block_devices=[], features=[{"a": 1}])
        new = dict(old, kvm="new")
        mask = dict(tags=[False, False], block_devices=[], features=[{}])
        row = dict(mode="managed", address=f'module.team_cloud["{REEF_BOX}"].vultr_instance.gateway',
                   change=dict(actions=["update"], before=old, after=new, after_unknown=mask))
        self.assertTrue(direct.reef_refresh(row, False))
        for invalid in ({"tags": [False, True]}, {"tags": [False]}, {"tags": [0, 0]},
                        {"features": [{"a": True}]}, {"extra": False}, {"id": None}):
            with mock.patch.dict(mask, invalid):
                self.assertFalse(direct.reef_refresh(row, False))
        with mock.patch.dict(new, tags=["customer", "changed"]):
            self.assertFalse(direct.reef_refresh(row, False))

    def test_reef_only_accepts_named_computed_refreshes(self):
        direct = rs.load("reef_refresh", os.path.join(HERE, "..", "files", "platform-role-direct"))
        row = dict(mode="managed", address=f'module.team_cloud["{REEF_BOX}"].vultr_block_storage.worktrees',
                   change=dict(actions=["update"], before=dict(id="same", pending_charges=1),
                               after=dict(id="same", pending_charges=2)))
        self.assertTrue(direct.reef_refresh(row, False))
        for key in ("id", "attached_to_instance", "size_gb", "region", "kvm"):
            with mock.patch.dict(row["change"]["after"], {key: "other"}):
                self.assertFalse(direct.reef_refresh(row, True))
        row["address"] = f'vultr_block_storage.reef_move["{REEF_BOX}"]'
        self.assertFalse(direct.reef_refresh(row, False))
        self.assertTrue(direct.reef_refresh(row, True))
        row["address"] = 'vultr_block_storage.reef_move["other"]'
        self.assertFalse(direct.reef_refresh(row, True))

    def test_reef_original_is_separate_and_read_only(self):
        direct = rs.load("reef_original", os.path.join(HERE, "..", "files", "platform-role-direct"))
        module = f'module.team_cloud["{REEF_BOX}"]'
        name = f"prod-gw-{REEF_BOX}-01"
        host = dict(id="11111111-1111-1111-1111-111111111111", hostname=name, label=name, region="syd",
                    plan="vx1-m-2c-16g-120s", main_ip="192.0.2.1", firewall_group_id="firewall")
        disk = dict(id="22222222-2222-2222-2222-222222222222", label=name + "-worktrees", region="syd",
                    size_gb=40, attached_to_instance=host["id"], block_type="high_perf")
        state = dict(lineage="example", version=4, resources=[])
        for kind, key, attrs in [("vultr_instance", "gateway", host), ("vultr_block_storage", "worktrees", disk)]:
            state["resources"].append(dict(mode="managed", module=module, type=kind, name=key,
                                           instances=[dict(attributes=attrs)]))
        live = {"instance": dict(host, kvm="rotated"), "block": dict(disk, pending_charges=1)}
        read = mock.Mock(side_effect=lambda kind, identity: live[kind])
        result = direct.reef_original(state, state, read)
        self.assertEqual(result[module + ".vultr_instance.gateway"], host)
        self.assertEqual(read.call_args_list, [mock.call("instance", host["id"]), mock.call("block", disk["id"])])
        for kind, fields in [("instance", host), ("block", disk)]:
            for field in fields:
                with mock.patch.dict(live[kind], {field: "different"}), self.assertRaises(ValueError):
                    direct.reef_original(state, state, read)
        with mock.patch.dict(host, id="../other"), self.assertRaises(ValueError):
            direct.reef_original(state, state, read)

    def test_reef_stage_protects_current_writer_and_checks_convergence(self):
        direct = rs.load("reef_plan", os.path.join(HERE, "..", "files", "platform-role-direct"))
        domain = f"{REEF_BOX}-02-build.arcforge.space"
        host = f"prod-gw-{REEF_BOX}-02"
        proposed = {
            "random_bytes": {},
            "vultr_instance": dict(label=host, hostname=host, region="syd", backups="disabled",
                                   plan="vx1-g-2c-8g-120s"),
            "vultr_block_storage": dict(label=host + "-worktrees", region="syd", size_gb=40,
                                        block_type="high_perf"),
            "vultr_firewall_group": {},
            "vultr_firewall_rule": dict(protocol="icmp", ip_type="v4", subnet="192.0.2.1", subnet_size=32),
            "cloudflare_dns_record": dict(name=domain),
            "cloudflare_zero_trust_access_policy": dict(decision="non_identity"),
            "cloudflare_zero_trust_access_application": dict(domain=domain),
            "cloudflare_zero_trust_tunnel_cloudflared": {},
            "cloudflare_zero_trust_tunnel_cloudflared_config": dict(config={"ingress": [
                dict(hostname=domain, service="ssh://localhost:2222"), dict(service="http_status:404")]}),
        }
        rows = [dict(mode="managed", address=f'module.team_cloud["{REEF_BOX}"].vultr_instance.gateway',
                     change=dict(actions=["no-op"]))]
        rows.append(dict(mode="managed", address=f'module.team_cloud["{REEF_BOX}"].vultr_block_storage.worktrees',
                         change=dict(actions=["no-op"])))
        for kind, value in proposed.items():
            key = "[0]" if kind.startswith("vultr_firewall_") else f'["{REEF_BOX}"]'
            rows.append(dict(mode="managed", address=kind + ".reef_move" + key,
                             change=dict(actions=["create"], before=None, after=value)))
        config = rows[-1]["change"]
        config["after_unknown"] = {"tunnel_id": True}
        plan = dict(resource_changes=rows)
        direct.reef_stage_plan(plan)
        events = [dict(type="version", tofu="1.13.1", ui="1.2")]
        state = dict(lineage="lab", version=4, resources=[])
        for row in rows[:2]:
            module, kind, name = row["address"].rsplit(".", 2)
            events.append(dict(type="refresh_complete", hook=dict(resource=dict(addr=row["address"]), id_value=kind)))
            state["resources"].append(dict(mode="managed", module=module, type=kind, name=name,
                                           instances=[dict(attributes=dict(id=kind))]))
        display = []
        for row in rows[2:]:
            addr = row["address"]
            events.append(dict(type="planned_change", change=dict(resource=dict(addr=addr), action="create")))
            display.append("  # " + addr + " will be created")
            for key, value in row["change"]["after"].items():
                if key == "config":
                    display.append("      + tunnel_id = (known after apply)")
                    for rule in value["ingress"]:
                        display.append("              + {")
                        display.extend("                  + " + k + " = " + json.dumps(v) for k, v in rule.items())
                else:
                    display.append("      + " + key + " = " + json.dumps(value))
            display.append("    }")
        events.append(dict(type="change_summary", changes={"operation": "plan", "add": 10, "change": 0,
                                                          "remove": 0, "import": 0, "forget": 0}))
        display.append("Plan: 10 to add, 0 to change, 0 to destroy.")
        view = "\n".join(display)
        direct.reef_view(events, view, state, empty=False)
        for broken, text in ((events[1:], view), (events[:-1], view), (events, view.replace("icmp", "tcp")),
                             (events, view.replace("2222", "22")), (events, view.replace("after apply", "later")),
                             (events + [dict(type="resource_drift")], view),
                             (events + [dict(type="outputs", outputs={"a": dict(action="update")})], view)):
            with self.assertRaises(ValueError):
                direct.reef_view(broken, text, state, empty=False)
        private = "private-provider-text"
        other = dict(mode="managed", address=private, change=dict(actions=["update"]))
        for delta, label in (
                (dict(resource_changes=rows + [other]), "outside the build"),
                (dict(resource_changes=rows[1:]), "identity conflict"),
                (dict(errored=True), "Unknown effect"),
                (dict(output_changes={private: dict(actions=["update"])}), "Output change"),
                (dict(resource_drift=[dict(other, change=dict(before={private: 1}, after={private: 2}))]),
                 "Provider refresh differs")):
            log = io.StringIO()
            with mock.patch("sys.stderr", log), self.assertRaises(ValueError):
                direct.reef_stage_plan(dict(plan, **delta))
            self.assertIn(label, log.getvalue())
            self.assertIn("Hold this Reef operation", log.getvalue())
            self.assertNotIn(private, log.getvalue())
        for subject, changes in (
                (config["after"], dict(tunnel_id="current-tunnel")),
                (config, dict(after_unknown={})),
                (plan, dict(resource_drift=[{}])),
                (plan, dict(output_changes={"gateways": dict(actions=["update"])})),
                (plan, dict(resource_changes=rows[:-1])),
                (plan, dict(resource_changes=rows[:1] + rows[2:])),
                (rows[0]["change"], dict(actions=["delete"])),
                (proposed["vultr_instance"], dict(plan="another-size")),
                (proposed["vultr_block_storage"], dict(size_gb=400)),
                (proposed["cloudflare_zero_trust_tunnel_cloudflared_config"]["config"]["ingress"][0],
                 dict(service="http://localhost:18789"))):
            with mock.patch.dict(subject, changes), self.assertRaises(ValueError):
                direct.reef_stage_plan(plan)
        with self.assertRaises(ValueError):
            direct.reef_stage_plan(plan, empty=True)
        for row in rows:
            row["change"]["actions"] = ["no-op"]
        direct.reef_stage_plan(plan, empty=True)

        rows[0]["change"]["after"] = dict(label=f"prod-gw-{REEF_BOX}-01", hostname=f"prod-gw-{REEF_BOX}-01",
                                          region="syd", plan="vx1-m-2c-16g-120s", main_ip="1.1.1.1",
                                          id="00000000-0000-4000-8000-000000000001")
        old = rows[0]["change"]["after"]
        old_disk = dict(proposed["vultr_block_storage"], label=old["label"] + "-worktrees",
                        attached_to_instance=old["id"], id="00000000-0000-4000-8000-000000000002")
        rows[1]["change"]["after"] = old_disk
        new, disk = proposed["vultr_instance"], proposed["vultr_block_storage"]
        new.update(main_ip="8.8.8.8", id="00000000-0000-4000-8000-000000000003")
        disk.update(id="00000000-0000-4000-8000-000000000004", attached_to_instance=new["id"])
        health = dict(mode="managed", address=f'cloudflare_zero_trust_tunnel_cloudflared.reef_move["{REEF_BOX}"]',
                      change=dict(actions=["update"], before=dict(id="t", status="inactive"),
                                  after=dict(id="t", status="healthy")))
        plan["resource_drift"] = [health]
        with mock.patch.dict(health["change"]["after"], dict(name="other")), self.assertRaises(ValueError):
            direct.reef_handoff(plan)
        binding = direct.reef_handoff(plan)
        refreshed = [events[0]]
        completed = dict(lineage="lab", version=4, resources=[])
        for row in rows:
            addr = row["address"]
            path, _, index = addr.partition(".reef_move")
            value = row["change"]["after"]
            resource = dict(mode="managed", instances=[dict(attributes=value)])
            if index:
                resource.update(type=path, name="reef_move")
                resource["instances"][0]["index_key"] = json.loads(index[1:-1])
            else:
                resource["module"], resource["type"], resource["name"] = path.rsplit(".", 2)
            completed["resources"].append(resource)
            refreshed.append(dict(type="refresh_complete", hook=dict(resource=dict(addr=addr), id_value=value.get("id"))))
        refreshed.append(dict(type="change_summary", changes=dict(events[-1]["changes"], add=0)))
        guard = rs.load("reef_state_guard", os.path.join(HERE, "..", "files", "platform-reef-plan-check"))
        with tempfile.TemporaryDirectory() as folder:
            snapshot = Path(folder) / "state"
            snapshot.write_text(json.dumps(dict(completed, serial=1)))
            parsed, _ = guard.state_fingerprint(snapshot)
        self.assertEqual(direct.reef_view(refreshed, "No changes.", parsed, empty=True), binding)
        addr = f'vultr_instance.reef_move["{REEF_BOX}"]'
        display = ('  # ' + addr + ' has changed\n  ~ resource "vultr_instance" "reef_move" {\n'
                   '      ~ kvm = "old" -> "new"\n    }')
        computed = direct.reef_computed(display)
        drift = dict(type="resource_drift", change=dict(action="update", resource=dict(addr=addr)))
        observed = [*refreshed[:-1], drift, refreshed[-1]]
        self.assertEqual(direct.reef_view(observed, "No changes.", parsed, empty=True, computed=computed), binding)
        old_edge = f'module.team_cloud["{REEF_BOX}"].module.edge'
        prior = old_edge + f'.cloudflare_dns_record.gateway["{REEF_BOX}.arcforge.space"]'
        edge = dict(module=old_edge, mode="managed", type="cloudflare_dns_record", name="gateway",
                    instances=[dict(index_key=f"{REEF_BOX}.arcforge.space", attributes={})])
        extra = dict(parsed, resources=[*parsed["resources"], edge])

        def notice(address, severity="warning"):
            return dict(type="diagnostic", diagnostic=dict(
                summary="Failed to decode resource from state", severity=severity,
                detail=f'Error decoding {json.dumps(address)} from prior state: unsupported attribute "legacy"'))

        self.assertEqual(direct.reef_view([*observed, notice(prior)], "No changes.", extra,
                                          empty=True, computed=computed), binding)
        for diagnostic in (notice(addr), notice(prior, "error"), notice(prior + "other"),
                           notice(prior.replace(REEF_BOX, "other"))):
            with self.assertRaises(ValueError):
                direct.reef_view([*observed, diagnostic], "No changes.", extra, empty=True, computed=computed)
        for kind in ("refresh_start", "refresh_complete"):
            event = dict(type=kind, hook=dict(resource=dict(addr=prior)))
            with self.assertRaises(ValueError):
                direct.reef_view([*observed, notice(prior), event], "No changes.", extra, empty=True, computed=computed)
        with self.assertRaises(ValueError):
            direct.reef_view([*refreshed, notice(prior)], "No changes.", extra, empty=True)
        for changed in (display.replace("kvm", "main_ip"), display.replace("kvm", "plan"),
                        display.replace("new", "(known after apply)"), display + "\n  + other = 1"):
            with self.assertRaises(ValueError):
                direct.reef_computed(changed)
        for invalid in (set(), {"other"}):
            with self.assertRaises(ValueError):
                direct.reef_view(observed, "No changes.", parsed, empty=True, computed=invalid)
        with mock.patch.dict(drift["change"], action="delete"), self.assertRaises(ValueError):
            direct.reef_view(observed, "No changes.", parsed, empty=True, computed=computed)
        with mock.patch.dict(new, firewall_group_id="group"):
            direct.reef_replacement(completed, binding, lambda kind, identity: new if kind == "instance" else disk)
            metadata = dict(attached_to_instance_ip=new["main_ip"], attached_to_instance_label=new["label"])
            _, verified = direct.reef_replacement(
                completed, binding, lambda kind, identity: new if kind == "instance" else dict(disk, **metadata))
            self.assertEqual(verified, metadata)
            addr = f'vultr_block_storage.reef_move["{REEF_BOX}"]'
            attachment = ('  # ' + addr + ' has changed\n  ~ resource "vultr_block_storage" "reef_move" {\n'
                          '      + attached_to_instance_ip = "8.8.8.8"\n    }')
            self.assertEqual(direct.reef_computed(attachment, verified), {addr})
            for text, proof in ((attachment, {}), (attachment.replace("8.8.8.8", "8.8.4.4"), verified),
                                (attachment.replace("+ ", "- "), verified),
                                (attachment.replace("attached_to_instance_ip", "attached_to_instance"), verified)):
                log = io.StringIO()
                with mock.patch("sys.stderr", log), self.assertRaises(ValueError):
                    direct.reef_computed(text, proof)
                self.assertNotIn("8.8.", log.getvalue())

            with self.assertRaises(ValueError):
                direct.reef_replacement(completed, binding, lambda kind, identity: dict(new, main_ip="8.8.4.4"))

        instance = next(r["instances"][0] for r in parsed["resources"] if r["type"] == "vultr_firewall_group")
        from decimal import Decimal
        for invalid in (Decimal("0.5"), Decimal("-1"), True, None, Decimal("1e100")):
            with mock.patch.dict(instance, index_key=invalid), self.assertRaises(ValueError):
                direct.reef_view(refreshed, "No changes.", parsed, empty=True)
        self.assertEqual(direct.reef_view(refreshed, "No changes.", completed, empty=True), binding)
        with mock.patch.dict(refreshed[1]["hook"], id_value="mismatch"), self.assertRaises(ValueError):
            direct.reef_view(refreshed, "No changes.", completed, empty=True)
        self.assertEqual(binding["new"], dict(server_id=new["id"], disk_id=disk["id"], public_ips=["8.8.8.8"]))
        for obj, mutation in ((new, dict(main_ip=old["main_ip"])), (new, dict(main_ip="127.0.0.1")),
                              (disk, dict(attached_to_instance=old["id"])), (disk, dict(id=old_disk["id"])),
                              (old, dict(label="wrong")), (old_disk, dict(size_gb=41))):
            with mock.patch.dict(obj, mutation), self.assertRaises(ValueError):
                direct.reef_handoff(plan)

        prefix = f'module.team_cloud["{REEF_BOX}"].module.edge.'
        def row(address, before, after=None):
            rows.append(dict(mode="managed", address=address,
                             change=dict(actions=["update"] if after else ["no-op"],
                                         before=before, after=after or before)))
        row(prefix + "cloudflare_zero_trust_tunnel_cloudflared.gateway", dict(id="source"))
        proposed["cloudflare_zero_trust_tunnel_cloudflared"]["id"] = "replacement"
        names = [f"{REEF_BOX}.arcforge.space", f"{REEF_BOX}-widgets.arcforge.space", f"{REEF_BOX}-hooks.arcforge.space"]
        for name in names:
            current = dict(id=name, name=name, content="source.cfargotunnel.com", type="CNAME", ttl=1, proxied=True)
            row(prefix + 'cloudflare_dns_record.gateway["' + name + '"]', current,
                dict(current, content="replacement.cfargotunnel.com"))
        services = [dict(hostname=names[0], service="http://localhost:18789",
                         origin_request=dict(access=dict(required=True, aud_tag=["aud"]))),
                    dict(hostname=names[1], service="http://localhost:18790"),
                    dict(hostname=names[2], service="http://localhost:18789", path="^/hubspot/webhook$")]
        row(prefix + "cloudflare_zero_trust_tunnel_cloudflared_config.gateway",
            dict(id="old", tunnel_id="source", config=dict(ingress=services + [
                dict(hostname=f"{REEF_BOX}-ssh.arcforge.space", service="ssh://localhost:2222"),
                dict(service="http_status:404")])))
        retained = rows[-1]["change"]
        original = retained["before"]
        retained.update(actions=["update"], after=dict(original, config=dict(ingress=original["config"]["ingress"][-2:])))
        with mock.patch.dict(retained, after=original), self.assertRaises(ValueError):
            direct.reef_switch_plan(plan)
        before = dict(config["after"], id="config", tunnel_id="replacement")
        ssh, deny = before["config"]["ingress"]
        config.update(actions=["update"], before=before, after=dict(before, config=dict(ingress=[ssh, *services, deny])))
        self.assertEqual(direct.reef_switch_plan(plan), binding)
        with mock.patch.dict(new, allowed_bandwidth=7):
            observation = dict(address=f'vultr_instance.reef_move["{REEF_BOX}"]', mode="managed",
                               change=dict(actions=["update"], before=dict(new, allowed_bandwidth=0), after=dict(new)))
            with mock.patch.dict(plan, resource_drift=[observation]), mock.patch.object(
                    direct, "reef_vultr", return_value=dict(new)) as provider:
                self.assertEqual(direct.reef_switch_plan(plan), binding)
                provider.assert_called_once_with("instance", new["id"])
                for mutation in (dict(allowed_bandwidth=8), dict(id=old["id"]), dict(plan=old["plan"])):
                    provider.return_value = dict(new, **mutation)
                    with self.assertRaises(ValueError):
                        direct.reef_switch_plan(plan)
                provider.return_value = dict(new)
                with mock.patch.dict(observation["change"]["before"], plan="different"), self.assertRaises(ValueError):
                    direct.reef_switch_plan(plan)

        hidden = "private-value-DO-NOT-PRINT"
        extra = dict(mode="managed", address=prefix + hidden, type="cloudflare_zero_trust_access_policy",
                     change=dict(actions=["update"], before={"include": [], hidden: hidden},
                                 after={"include": [{"group": hidden}]},
                                 after_unknown={"include": [{"group": False}], "id": True}))
        for address, expected_label in ((prefix + hidden, "01 dependency"), (hidden, "outside scope")):
            extra["address"] = address
            log = io.StringIO()
            with mock.patch.dict(plan, resource_changes=[*rows, extra]), mock.patch("sys.stderr", log):
                with self.assertRaises(ValueError):
                    direct.reef_switch_plan(plan)
            self.assertIn(expected_label + " cloudflare_zero_trust_access_policy update fields include,other unknown id",
                          log.getvalue())
            self.assertNotIn(hidden, log.getvalue())
        log = io.StringIO()
        with mock.patch.dict(config, actions=["no-op"]), mock.patch("sys.stderr", log):
            with self.assertRaises(ValueError):
                direct.reef_switch_plan(plan)
        self.assertIn("missing expected update 02 ingress", log.getvalue())
        for subject, mutation in ((rows[-2]["change"]["after"], dict(content="different")),
                                  (config, dict(actions=["delete", "create"])),
                                  (rows[0]["change"], dict(actions=["delete"])),
                                  (services[0]["origin_request"]["access"], dict(required=False))):
            with mock.patch.dict(subject, mutation), self.assertRaises(ValueError):
                direct.reef_switch_plan(plan)
        for item in rows:
            item["change"].update(actions=["no-op"], before=item["change"]["after"])
        self.assertEqual(direct.reef_switch_plan(plan, empty=True), binding)

    def test_reef_move_requires_exact_private_start_and_unused_journal(self):
        direct = rs.load("reef_move_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        sha = "39eccee8a61e2577e282f8478f47c8e1a73f0ee4"
        start = dict(operation="reef-start", journal="reef-2779-start", job="private",
                     source=sha, target=direct.TARGET, event="start")
        rows = [start, dict(start, event="end", result="done", exit=0)]
        direct.reef_private_ready(rows)
        move = dict(event="start", source="3827f8d7969866c9844649d1f0e6c5394af6766f", target=direct.TARGET,
                    at="2026-12-29T03:36:56Z", operation="reef-move", journal="reef-2779-move")
        task = "TASK [openclaw-gateway : Save the original service state and stop the Gateway] ****"
        for reason, expected in (("nonportable stopped link", "archive-link-outside-home"),
                                 ("private data", "archive-service-stop-failed")):
            payload = json.dumps(dict(rc=1, stdout=json.dumps(dict(result="failed", reason=reason))))
            self.assertEqual(direct.archive_stop_label(["fatal: [host] => " + payload, task]), expected)
        move["job"] = "interrupted"
        direct.reef_move_stopped(rows + [move])
        approval = mock.Mock(account=direct.REEF_START_ACCOUNT, journal=direct.REEF_HANDOVER_JOB,
                             mode=direct.REEF_HANDOVER, recovery_of=None, sha=SHA)
        approval.journal_owner.return_value.journal_entries.return_value = rows + [move]
        github = mock.Mock(return_value={"status": "ahead"})
        with mock.patch.object(direct, "reef_copy_files", return_value={"hold": "absent", "receipt": "absent"}) as files:
            direct.Approval.qualify(approval, github, "arcforgelabs/platform", "fake")
            files.return_value["hold"] = "present"
            with self.assertRaises(ValueError):
                direct.Approval.qualify(approval, github, "arcforgelabs/platform", "fake")
        with self.assertRaises(ValueError):
            direct.reef_move_stopped(rows + [move, move])
        self.assertEqual(direct.parse_request(["reef-snapshot", SHA, "reef-2779-snapshot"])[0], SHA)
        handover = dict(move, operation=direct.REEF_HANDOVER, journal=direct.REEF_HANDOVER_JOB,
                        source="e15117157e44d5a2dc6e3344027ab0b53b38f9be", job="handover", at="2026-12-29T04:43:30Z")
        approval.mode = direct.REEF_SNAPSHOT
        approval.journal = direct.REEF_SNAPSHOT_JOB
        approval.journal_owner.return_value.journal_entries.return_value = rows + [move, handover]
        with mock.patch.object(direct, "reef_copy_files", return_value={"hold": "absent", "receipt": "absent"}) as files:
            direct.Approval.qualify(approval, github, "arcforgelabs/platform", "fake")
            self.assertEqual(files.call_args.args[1], direct.REEF_HANDOVER_NAMESPACE)
            files.return_value["receipt"] = "present"
            with self.assertRaises(ValueError):
                direct.Approval.qualify(approval, github, "arcforgelabs/platform", "fake")
        snapshot = dict(handover, operation=direct.REEF_SNAPSHOT, journal=direct.REEF_SNAPSHOT_JOB,
                        source="ca1332e29859a329d76a8eb7f0b04a0e140c69d7", job="snapshot", at="2026-12-29T05:40:22Z")
        approval.mode = direct.REEF_FORWARD
        approval.journal = direct.REEF_FORWARD_JOB
        approval.journal_owner.return_value.journal_entries.return_value = rows + [move, handover, snapshot]
        with mock.patch.object(direct, "reef_copy_files", return_value={"hold": "present", "receipt": "present"}) as files:
            direct.Approval.qualify(approval, github, "arcforgelabs/platform", "fake")
            files.return_value["hold"] = "absent"
            with self.assertRaises(ValueError):
                direct.Approval.qualify(approval, github, "arcforgelabs/platform", "fake")
        attempt = dict(snapshot, operation=direct.REEF_FORWARD, journal=direct.REEF_FORWARD_JOB,
                       source="a6dc461b61c0562b3c096787ccb90eb547453bf8", at="2026-12-29T09:50:11Z")
        direct.reef_forward_history(rows + [move, handover, snapshot, attempt], direct.REEF_FORWARD_RECHECK, SHA)
        with self.assertRaises(ValueError):
            direct.reef_forward_history(rows + [move, handover, snapshot, dict(attempt, source=SHA)], direct.REEF_FORWARD_RECHECK, SHA)
        with self.assertRaises(ValueError):
            direct.reef_interrupted_snapshot(rows + [move, handover, dict(snapshot, source=SHA)])
        for invalid in ([], rows[:1], rows + [start], [start, dict(rows[1], exit=1)]):
            with self.assertRaises(ValueError):
                direct.reef_private_ready(invalid)
        self.assertEqual(direct.parse_request(["reef-move", SHA, "reef-2779-move"])[0], SHA)
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-move", SHA, "reef-2779-copy"])

    def test_reef_home_holds_both_locks_through_child_and_closes_on_error(self):
        direct = rs.load("reef_locks", os.path.join(HERE, "..", "files", "platform-role-direct"))
        approval = mock.Mock(mode=direct.REEF_HOME)
        role = approval.role
        role.host_lock.side_effect = [101, 102]
        calls = [mock.call(key, shared=True, wait=0) for key in (role.TOOLS_LOCK, role.ROLE_LOCK)]
        with mock.patch.object(direct.os, "close") as close:
            def inside(*args):
                self.assertEqual(role.host_lock.call_args_list, calls)
                close.assert_not_called()
                raise ValueError("approval stopped")
            with mock.patch.object(direct, "_prepare_reef", side_effect=inside), self.assertRaises(ValueError):
                direct.prepare_reef(approval, None)
            self.assertEqual(close.call_args_list, [mock.call(102), mock.call(101)])
            close.reset_mock()
            role.host_lock.side_effect = [104, BlockingIOError()]
            with mock.patch.object(direct, "_prepare_reef") as launch, self.assertRaises(BlockingIOError):
                direct.prepare_reef(approval, None)
            launch.assert_not_called()
            close.assert_called_once_with(104)

    def test_reef_home_needs_completed_runtime_and_distinct_approval(self):
        direct = rs.load("reef_home", os.path.join(HERE, "..", "files", "platform-role-direct"))
        self.assertEqual(direct.parse_request(["reef-home", SHA, "reef-2779-home-record"])[0], SHA)
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-home", SHA, "reef-2779-home-terminal"])
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-home", SHA, "reef-2779-home-policy"])
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-home", SHA, "reef-2779-home-verify"])
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-home", SHA, "reef-2779-home-sdk"])
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-home", SHA, "reef-2779-home"])
        for mode, name in (("reef-engine", "reef-2779-home"), ("reef-home", "reef-2779-runtime")):
            with self.assertRaises(ValueError):
                direct.parse_request([mode, SHA, name])
        rows = [dict(event=event, operation="reef-engine", target=direct.TARGET, job="prior",
                     journal="reef-2779-runtime", source="214f9d7869dbfb377bd1e19cee169f3852c92934")
                for event in ("start", "end")]
        rows[-1].update(result="done", exit=0)
        previous = [dict(event="start", at="2026-12-29T16:11:15Z", target=direct.TARGET, journal="reef-2779-home",
                         operation="reef-home", source="6ddfa77fe1d56207a3053db8b4b7a0842da29b58")]
        attempt = [dict(event="start", at="2026-12-29T22:49:38Z", target=direct.TARGET, journal="reef-2779-home-sdk",
                        operation="reef-home", source="5edd03b2ed3f91b9c89620b71c7cc920852ca813")]
        receipts = {direct.REEF_HOME_PRIOR: previous, direct.REEF_HOME_SDK: attempt, direct.REEF_ENGINE_ACCOUNT: rows}
        verify = [dict(event="start", at="2026-12-29T23:52:54Z", target=direct.TARGET, journal="reef-2779-home-verify",
                       operation="reef-home", source="88c82bdece557e947f63452e80ac5b951b3891a3")]
        receipts[direct.REEF_HOME_VERIFY] = verify
        policy = [dict(event="start", at="2026-12-30T00:51:41Z", target=direct.TARGET, journal="reef-2779-home-policy",
                       operation="reef-home", source="7bf9db1d22789f5c1661ec860d19aecb708b7a90")]
        receipts[direct.REEF_HOME_POLICY] = policy
        terminal = [dict(event="start", at="2026-12-30T01:35:34Z", target=direct.TARGET, journal="reef-2779-home-terminal",
                         operation="reef-home", source="2f0e0ec74e397152f6314f3c60b043a8e0d93f78")]
        receipts[direct.REEF_HOME_TERMINAL] = terminal
        direct.reef_rental_rows = mock.Mock(side_effect=receipts.__getitem__)
        for drift in (dict(event="end"), dict(source=SHA), dict(at=""), dict(journal="reef-2779-home-sdk")):
            with mock.patch.dict(terminal[0], drift), self.assertRaises(ValueError):
                direct.reef_home_binding()
            with mock.patch.dict(policy[0], drift), self.assertRaises(ValueError):
                direct.reef_home_binding()
            with mock.patch.dict(verify[0], drift), self.assertRaises(ValueError):
                direct.reef_home_binding()
        for drift in (dict(event="end"), dict(source=SHA), dict(at=""), dict(journal="reef-2779-home-verify")):
            with mock.patch.dict(attempt[0], drift), self.assertRaises(ValueError):
                direct.reef_home_binding()
        direct.reef_engine_binding = mock.Mock(return_value="pair")
        for drift in (dict(event="end"), dict(source=SHA), dict(journal="reef-2779-home-sdk")):
            with mock.patch.dict(previous[0], drift), self.assertRaises(ValueError):
                direct.reef_home_binding()
        for drift in (dict(exit=1), dict(source=SHA), dict(journal="reef-2779-home")):
            with mock.patch.dict(rows[-1], drift), self.assertRaises(ValueError):
                direct.reef_home_binding()
        direct.reef_engine_binding.assert_not_called()
        self.assertEqual(direct.reef_home_binding(), "pair")
        direct.reef_rental_rows.assert_called_with(direct.REEF_ENGINE_ACCOUNT)

    def test_reef_engine_exact_job_and_reconcile_only(self):
        direct = rs.load("reef_engine", os.path.join(HERE, "..", "files", "platform-role-direct"))
        direct.parse_request(["reef-engine", SHA, "reef-2779-runtime"])
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-engine", SHA, "reef-2779-forward"])
        sha = "b6c5105afb913679016c963849cc60dc0fc64e41"
        rows = [dict(event=e, caller="samuel", job="reef-2779-route", source=sha, target=direct.REEF_STAGE_STACK,
                     command="platform-tofu apply " + direct.REEF_STAGE_STACK + " " + sha, journal="reef-2779-switch",
                     plan_sha256="f2fba3143d4fc9356f30c2c0673a5828f66fdb62c0eb1f914e28c5cd251ae10c")
                for e in ("review", "start", "end")]
        rows[-1].update(result="reconcile", exit=1)
        previous = [dict(event="start", source="ca98259832fea772749fc2ec1b6f78ff251e021a",
                         at="2026-12-29T13:06:58Z", operation="reef-engine", target=direct.TARGET, journal="reef-2779-engine")]
        direct.reef_rental_rows = lambda account=None: previous if account == direct.REEF_ENGINE_PRIOR else rows
        with mock.patch.dict(previous[0], event="end"), self.assertRaises(ValueError):
            direct.reef_engine_binding()
        direct.reef_forward_history = mock.Mock()
        direct.reef_completed = mock.Mock()
        direct.reef_copy_files = mock.Mock(return_value={"hold": "present", "receipt": "present"})
        direct.interrupted_reef = mock.Mock(return_value="bound")
        self.assertEqual(direct.reef_engine_binding(), "bound")
        for change in (dict(exit=None), dict(exit=0), dict(source=SHA), dict(plan_sha256=SHA), dict(result="done")):
            with mock.patch.dict(rows[-1], change), self.assertRaises(ValueError):
                direct.reef_engine_binding()
        direct.reef_copy_files.return_value = {}
        with self.assertRaises(ValueError):
            direct.reef_engine_binding()

    def test_reef_forward_only_dispatches_restore_even_on_failure(self):
        direct = rs.load("reef_forward", os.path.join(HERE, "..", "files", "platform-role-direct"))
        approval = mock.Mock(sha=SHA, shelf=Path("/test"))
        approval.load.return_value.read_archive_receipt.return_value = ("point", "b" * 64)
        for status, output in [(1, b""), (0, b""), (0, b"Reef forward verified")]:
            with mock.patch.object(subprocess, "Popen") as invoke:
                child = invoke.return_value.__enter__.return_value
                child.stdout.readline.side_effect = [output, b""]
                child.wait.return_value = status
                if status or not output:
                    with self.assertRaises(ValueError):
                        direct.reef_forward(approval, "customer", {"old": {"server_id": "01"}})
                else:
                    direct.reef_forward(approval, "customer", {"old": {"server_id": "01"}})
                self.assertEqual(invoke.call_count, 1)
                self.assertEqual(invoke.call_args.args[0][1], "archive-restore")
        approval.finish.assert_called_once_with(0)

    def test_reef_copy_never_reopens_source_after_a_restore_attempt(self):
        direct = rs.load("reef_copy", os.path.join(HERE, "..", "files", "platform-role-direct"))
        approval = mock.Mock(sha="a" * 40, shelf=Path("/test"))
        reader = approval.load.return_value
        reader.Refused = ValueError
        reader.read_archive_receipt.return_value = ("point", "b" * 64)
        for codes, expected in (([1, 0], ["archive-capture", "archive-cancel"]),
                                ([0, 1], ["archive-capture", "archive-restore"]),
                                ([0, 0], ["archive-capture", "archive-restore"])):
            with mock.patch.object(subprocess, "run", side_effect=[
                    subprocess.CompletedProcess([], code) for code in codes]) as invoke:
                if any(codes):
                    with self.assertRaises(ValueError):
                        direct.copy_reef(approval, "tool", {"old": {"server_id": "source"}})
                    approval.finish.assert_not_called()
                else:
                    self.assertEqual(direct.copy_reef(approval, "tool", {"old": {"server_id": "source"}}), 0)
                    approval.finish.assert_called_once_with(0)
                self.assertEqual([call.args[0][1] for call in invoke.call_args_list], expected)

    def test_reef_allowance_requires_state_and_vultr_match(self):
        direct = rs.load("reef_allowance", os.path.join(HERE, "..", "files", "platform-role-direct"))
        addr = f'vultr_instance.reef_move["{REEF_BOX}"]'
        display = ('  # ' + addr + ' has changed\n  ~ resource "vultr_instance" "reef_move" {\n'
                   '      ~ allowed_bandwidth = 0 -> 7\n    }')
        self.assertEqual(direct.reef_computed(display, {"allowed_bandwidth": (0, 7)}), {addr})
        for proof in (None, (1, 7), (0, 8), (0, True), (0, "7"), (False, 7)):
            with self.assertRaises(ValueError):
                direct.reef_computed(display, {"allowed_bandwidth": proof})
        for bad in (display.replace("0 -> 7", "0 -> 5121"), display.replace("0 -> 7", "0 -> (known after apply)"),
                    display.replace("~ allowed", "- allowed"), display.replace("allowed_bandwidth", "plan"),
                    display.replace(addr, f'vultr_block_storage.reef_move["{REEF_BOX}"]')):
            with self.assertRaises(ValueError):
                direct.reef_computed(bad, {"allowed_bandwidth": (0, 7)})
        with self.assertRaises(ValueError):
            direct.reef_allowance("0 -> 5121", (0, 5121))

    def test_reef_connections_only_on_verified_replacement(self):
        direct = rs.load("reef_connections", os.path.join(HERE, "..", "files", "platform-role-direct"))
        addr = direct.REEF_BUILD_TUNNEL
        ip = "8.8.8.8"
        display = ('  # ' + addr + ' has changed\n  ~ resource "cloudflare_zero_trust_tunnel_cloudflared" "reef_move" {\n'
                   '      ~ connections = [\n          + {\n              + id = "one"\n'
                   '              + origin_ip = "8.8.8.8"\n          },\n        ]\n'
                   '      ~ status = "inactive" -> "healthy"\n    }')
        output = io.StringIO()
        with mock.patch("sys.stderr", output):
            self.assertEqual(direct.reef_computed(display, replacement_ip=ip), {addr})
        self.assertNotIn(ip, output.getvalue())
        for changed in (display.replace(ip, "8.8.4.4"), display.replace("origin_ip", "other"),
                        display.replace("status", "config_src"), display.replace("+ {", "- {"),
                        display.replace("        ]", ""), display.replace("id =", "origin_ip =")):
            with self.assertRaises(ValueError):
                direct.reef_computed(changed, replacement_ip=ip)
        before = dict(id="t", connections=[])
        after = dict(id="t", connections=[dict(id="one", origin_ip=ip)])
        row = dict(mode="managed", address=addr, change=dict(actions=["update"], before=before, after=after))
        self.assertTrue(direct.reef_refresh(row, True, ip))
        self.assertFalse(direct.reef_refresh(row, False, ip))
        with mock.patch.dict(after, name="different"):
            self.assertFalse(direct.reef_refresh(row, True, ip))
        with self.assertRaises(ValueError):
            direct.reef_refresh(row, True, "8.8.4.4")

    def test_reef_original_observations_are_bound_to_01(self):
        direct = rs.load("reef_old", os.path.join(HERE, "..", "files", "platform-role-direct"))
        prefix = f'module.team_cloud["{REEF_BOX}"].'
        old = dict(id="old", label=f"prod-gw-{REEF_BOX}-01", main_ip="8.8.8.8")
        before = dict(id="t", connections=[dict(id="stale", origin_ip="8.8.8.8")])
        after = dict(id="t", connections=[dict(id="live", origin_ip="8.8.8.8")])
        row = dict(mode="managed", address=prefix + "module.edge.cloudflare_zero_trust_tunnel_cloudflared.gateway",
                   change=dict(actions=["update"], before=before, after=after))
        self.assertTrue(direct.reef_refresh(row, True, observed_host=old))
        self.assertFalse(direct.reef_refresh(row, False, observed_host=old))
        with mock.patch.dict(old, main_ip="8.8.4.4"), self.assertRaises(ValueError):
            direct.reef_refresh(row, True, observed_host=old)
        before = dict(id="b" * 8 + "-1111-2222-3333-" + "a" * 12, attached_to_instance="old")
        after = dict(before, attached_to_instance_label=old["label"], attached_to_instance_ip=old["main_ip"])
        row.update(address=prefix + "vultr_block_storage.worktrees",
                   change=dict(actions=["update"], before=before, after=after))
        with mock.patch.object(direct, "reef_vultr", return_value=dict(after)) as provider:
            self.assertTrue(direct.reef_refresh(row, True, observed_host=old))
            provider.assert_called_once_with("block", before["id"])
            for key in ("attached_to_instance", "id", "attached_to_instance_ip", "attached_to_instance_label"):
                with mock.patch.dict(after, {key: "different"}):
                    self.assertFalse(direct.reef_refresh(row, True, observed_host=old))
            with mock.patch.dict(before, attached_to_instance_label="different"):
                self.assertFalse(direct.reef_refresh(row, True, observed_host=old))
            provider.return_value = dict(after, attached_to_instance="new")
            self.assertFalse(direct.reef_refresh(row, True, observed_host=old))

    def test_reef_old_disk_date_requires_matching_instant_and_live_identity(self):
        direct = rs.load("reef_date", os.path.join(HERE, "..", "files", "platform-role-direct"))
        old = dict(id="old", label=f"prod-gw-{REEF_BOX}-01")
        before = dict(id="b" * 8 + "-1111-2222-3333-" + "a" * 12, attached_to_instance="old",
                      region="syd", label=old["label"] + "-worktrees", block_type="high_perf", size_gb=40,
                      date_created="2026-01-01T10:00:00.100+10:00", pending_charges=1)
        after = dict(before, date_created="2026-01-01T00:00:00.1Z", pending_charges=2)
        row = dict(mode="managed", address=f'module.team_cloud["{REEF_BOX}"].vultr_block_storage.worktrees',
                   change=dict(actions=["update"], before=before, after=after))
        with mock.patch.object(direct, "reef_vultr", return_value=dict(after)) as provider:
            self.assertTrue(direct.reef_refresh(row, True, observed_host=old))
            provider.assert_called_once_with("block", before["id"])
            self.assertFalse(direct.reef_refresh(row, False, observed_host=old))
            self.assertFalse(direct.reef_refresh(row, True))
            for value in (None, ""):
                with mock.patch.dict(before, date_created=value):
                    self.assertTrue(direct.reef_refresh(row, True, observed_host=old))
            for value in ("2026-01-01T00:00:01.1Z", "2026-01-01T00:00:00.100000001Z",
                          "2026-01-01T00:00:00.1", "2026-01-01T00:00:00.1-00:00", "bad", False):
                with mock.patch.dict(before, date_created=value):
                    self.assertFalse(direct.reef_refresh(row, True, observed_host=old))
            for field in ("date_created", "id", "label", "attached_to_instance", "region", "size_gb", "block_type"):
                provider.return_value = dict(after, **{field: "different"})
                self.assertFalse(direct.reef_refresh(row, True, observed_host=old))

    def test_reef_inspect_only_the_interrupted_attempt(self):
        direct = rs.load("reef_interrupted", os.path.join(HERE, "..", "files", "platform-role-direct"))
        journal = "reef-2779-state"
        prior = dict(operation="reef-inspect", journal="reef-2779-inspect", job="one", target=direct.TARGET,
                     source="2d9c58947203496fe7fb4efed200f99e4811897b")
        start = dict(prior, event="start", at="2026-12-28T13:03:23Z")
        end = dict(prior, event="end", at="2026-12-28T13:03:50Z", exit=1, result="inspection-incomplete")
        direct.reef_prior_inspection([start, end])
        state = dict(prior, journal="reef-2779-state", job="two", source="bd8a2a7129585129986ffbce0fee3a7ee6627f37")
        rows = [start, end, dict(state, event="start", at="2026-12-28T13:32:16Z"),
                dict(state, event="end", at="2026-12-28T13:32:45Z", result="inspection-incomplete", exit=1)]
        direct.reef_prior_state(rows)
        restored = dict(operation="reef-preserve", journal="reef-2779-preserve", target=direct.TARGET,
                        job="trial", source="145047a217ed965b2cd845513f21281d16cfbd27")
        complete = rows + [dict(restored, event="start"), dict(restored, event="end", exit=0, result="done")]
        direct.reef_preserved(complete)
        stopped = dict(operation="reef-final", source="8900b0502056858f54fb05f3fcd1f62bfabc4c63",
                       target=direct.TARGET, event="start", at="2026-12-28T14:35:37Z", journal="reef-2779-final")
        direct.reef_stopped_comparison(complete + [stopped])
        self.assertEqual(direct.parse_request(["reef-start", "a" * 40, "reef-2779-start"])[0], "a" * 40)
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-start", "a" * 40, "reef-2779-final"])
        for extra in ([], [stopped, end], [dict(stopped, source="x")], [dict(stopped, event="end")]):
            with self.assertRaises(ValueError):
                direct.reef_stopped_comparison(complete + extra)
        self.assertEqual(direct.parse_request(["reef-compare", "a" * 40, "reef-2779-compare"])[0], "a" * 40)
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-compare", "a" * 40, "reef-2779-final"])
        for bad in (complete[:-1], complete + [end], complete[:-1] + [dict(complete[-1], exit=1)],
                    complete[:-1] + [dict(complete[-1], job="other")]):
            with self.assertRaises(ValueError):
                direct.reef_preserved(bad)
        self.assertEqual(direct.parse_request(["reef-final", "a" * 40, "reef-2779-final"])[0], "a" * 40)
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-final", "a" * 40, "reef-2779-copy"])
        for bad in (rows[:-1], rows + [end], rows[:-1] + [dict(rows[-1], exit=0)]):
            with self.assertRaises(ValueError):
                direct.reef_prior_state(bad)
        self.assertEqual(direct.parse_request(["reef-preserve", "a" * 40, "reef-2779-preserve"])[0], "a" * 40)
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-preserve", "a" * 40, journal])
        for rows in ([], [start], [start, end, start], [start, dict(end, job="other")],
                     [start, dict(end, exit=0)], [dict(start, source="other"), end]):
            with self.assertRaises(ValueError):
                direct.reef_prior_inspection(rows)
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-inspect", "a" * 40, "reef-2779-inspect"])
        self.assertEqual(direct.parse_request(["reef-inspect", "a" * 40, journal]), ("a" * 40, journal, None))
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-inspect", "a" * 40, "reef-2779-copy"])
        entry = dict(event="start", operation="reef-copy", target=direct.TARGET, journal="reef-2779-copy",
                     source="9753ac31161926a2ec59a899c9333bf413004c0e", at="2026-12-28T12:03:46Z")
        with mock.patch.object(direct, "prepared_reef", return_value="pair") as ready:
            self.assertEqual(direct.interrupted_reef([{}, entry]), "pair")
            ready.assert_called_once_with([{}])
            for key in entry:
                with self.assertRaises(ValueError):
                    direct.interrupted_reef([{}, dict(entry, **{key: "changed"})])

    def test_reef_copy_status_only_reports_fixed_local_evidence(self):
        direct = rs.load("reef_files", os.path.join(HERE, "..", "files", "platform-role-direct"))
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(direct, "private_journal"), \
                mock.patch.object(direct, "trusted_file", side_effect=lambda p: p):
            root = Path(folder)
            receipts = root / "archive-receipts"
            receipts.mkdir()
            self.assertEqual(direct.reef_copy_files(root), {"hold": "absent", "receipt": "absent"})
            hold = root / "archive-hold"
            hold.write_bytes((direct.REEF_NAMESPACE + "\n").encode())
            (receipts / (direct.REEF_NAMESPACE + ".json")).write_text("private")
            self.assertEqual(direct.reef_copy_files(root), {"hold": "present", "receipt": "present"})
            hold.write_text("private")
            self.assertEqual(direct.reef_copy_files(root)["hold"], "different")
        role = mock.Mock()
        role.Refused = RuntimeError
        role.host_lock.side_effect = [42, RuntimeError()]
        with mock.patch.object(direct.os, "close") as close:
            self.assertEqual(direct.reef_copy_status(role), {"evidence": "unavailable"})
            close.assert_called_once_with(42)

    def test_reef_witnessed_clock_is_independent_of_old_disk(self):
        direct = rs.load("reef_witness", os.path.join(HERE, "..", "files", "platform-role-direct"))
        second = "22222222-2222-2222-2222-222222222222"
        pair = dict(old=dict(server_id="host", disk_id="disk"), new=dict(server_id="new", disk_id=second))
        rows = [{}, dict(at="2026-12-28T02:50:00Z"), dict(at="2026-12-28T02:52:00Z"), {}]
        before = dict(id="disk", attached_to_instance="host", mount_id="first", date_created="2026-11-24T02:20:00Z")
        after = dict(before, date_created="2026-11-23 21:20:00")
        witness = dict(id=second, attached_to_instance="new", mount_id="second", date_created="2026-12-27 21:51:00",
                       size_gb=40, block_type="high_perf", label=f"prod-gw-{REEF_BOX}-02-worktrees", region="syd")
        with mock.patch.object(direct, "reef_reconciled", return_value=pair) as receipt, \
                mock.patch.object(direct, "reef_vultr", return_value=witness) as read:
            def check(old=before):
                return direct.reef_disk_clock(old, after, after, lambda: rows)

            self.assertTrue(check())
            receipt.assert_called_once_with(rows)
            read.assert_called_once_with("block", second)
            for delta in (dict(id="other"), dict(date_created="2026-11-24T02:20:01Z"),
                          dict(date_created="2026-11-24T02:20:00.1Z")):
                self.assertFalse(check(dict(before, **delta)))
            for delta in (dict(id="other"), dict(mount_id="first"), dict(attached_to_instance="host"),
                          dict(date_created="2026-12-27 21:52:01"), dict(date_created="2026-12-27 20:51:00"),
                          dict(date_created="2026-12-27T21:51:00Z")):
                with mock.patch.dict(witness, delta):
                    self.assertFalse(check())
            rows[2]["at"] = "2026-12-28T03:05:00Z"
            self.assertFalse(check())

    def test_reef_wall_clock_requires_same_mount_and_explicit_utc_reference(self):
        direct = rs.load("reef_clock", os.path.join(HERE, "..", "files", "platform-role-direct"))
        before = dict(date_created="2026-01-01 12:13:14", mount_id="verified-mount")
        for suffix in ("Z", "+00:00", "+0000", " UTC", ".000Z"):
            after = dict(before, date_created="2026-01-01T12:13:14" + suffix)
            self.assertTrue(direct.reef_disk_clock(before, after, after))
            self.assertTrue(direct.reef_disk_clock(after, before, before))
        for stamp in ("2026-01-01T12:13:15Z", "2026-01-01T12:13:14.000000001Z",
                      "2026-01-01T12:13:14+01:00", "2026-01-01T12:13:14-00:00", before["date_created"]):
            self.assertFalse(direct.reef_disk_clock(before, dict(after, date_created=stamp), after))
        for mount in ("", "other", None):
            for index in range(3):
                inputs = [dict(before), dict(after), dict(after)]
                inputs[index]["mount_id"] = mount
                self.assertFalse(direct.reef_disk_clock(*inputs))
        with self.assertRaises(ValueError):
            direct.reef_disk_instant("2026-01-01T12:13:14-0000")

    def test_reef_reconciliation_only_closes_the_one_failed_postcheck(self):
        direct = rs.load("reef_reconcile", os.path.join(HERE, "..", "files", "platform-role-direct"))
        journal = rs.load("reef_log", os.path.join(HERE, "..", "files", "platform-operator-command"))
        pair = dict(old=dict(server_id="a", disk_id="b"), new=dict(server_id="c", disk_id="d"))
        with tempfile.TemporaryDirectory() as tmp:
            journal.JOURNAL = Path(tmp)
            (journal.JOURNAL / direct.REEF_STAGE_ACCOUNT).mkdir()
            for event in ("review", "start", "end"):
                direct.reef_stage_receipt(journal, event, direct.REEF_CREATE_SOURCE, direct.REEF_CREATE_DIGEST, 1)
            rows = journal.journal_entries(direct.REEF_STAGE_ACCOUNT, strict=True)
            with self.assertRaises(ValueError):
                direct.reef_binding(rows)
            direct.reef_reconcile(journal, "a" * 40, "b" * 64, pair)
            closed = journal.journal_entries(direct.REEF_STAGE_ACCOUNT, strict=True)
            self.assertEqual(rows, closed[:-1])
            self.assertEqual(direct.reef_binding(closed), pair)
            for key, value in (("source", "b" * 40), ("plan_sha256", "d" * 64), ("exit", 0)):
                with mock.patch.dict(closed[-2], {key: value}), self.assertRaises(ValueError):
                    direct.reef_binding(closed)
            with self.assertRaises(ValueError):
                direct.reef_reconcile(journal, "a" * 40, "b" * 64, pair)

    def test_reef_stage_records_one_apply_and_refuses_replay(self):
        direct = rs.load("reef_receipt", os.path.join(HERE, "..", "files", "platform-role-direct"))
        journal = rs.load("reef_ledger", os.path.join(HERE, "..", "files", "platform-operator-command"))
        for status in (0, 1):
            with tempfile.TemporaryDirectory() as tmp:
                journal.JOURNAL = Path(tmp)
                (journal.JOURNAL / direct.REEF_STAGE_ACCOUNT).mkdir()
                def record(action, digest="3" * 64):
                    direct.reef_stage_receipt(journal, action, "1" * 40, digest, status,
                                              {"old": {}, "new": {}} if action == "end" and not status else None)
                record("review", "2" * 64)
                record("review")
                with self.assertRaises(ValueError):
                    record("start", "2" * 64)
                record("start")
                for action in ("review", "start", "end"):
                    with self.assertRaises(ValueError):
                        record(action, "4" * 64)
                record("end")
                with self.assertRaises(ValueError):
                    record("start")
                rows = journal.journal_entries(direct.REEF_STAGE_ACCOUNT, strict=True)
                self.assertEqual([row["event"] for row in rows],
                                 ["open", "review", "start", "end"] + ([] if status else ["close"]))
                self.assertEqual(rows[3]["exit"], status)

    def test_access_plan_requires_provider_refresh(self):
        sandbox = (Path(HERE).parent / "files/platform-tofu-sandbox").read_text()
        guard = sandbox.split("# #2377 must observe", 1)[1].split("\n", 1)[1].split("refresh=()", 1)[0]
        for stack, refresh, status in (("tofu/clawrouter-access", "false", 1),
                                       ("tofu/clawrouter-staging", "false", 1),
                                       ("tofu/clawrouter-staging", "", 0),
                                       ("tofu/clawrouter-access", "", 0), ("tofu/other", "false", 0)):
            result = subprocess.run(["bash", "-c", guard], env={"stack": stack, "PLAN_REFRESH": refresh},
                                    capture_output=True)
            self.assertEqual(result.returncode, status)

    def test_access_diagnostic_discloses_only_fixed_labels(self):
        guard = rs.load("access_guard", os.path.join(HERE, "..", "files", "platform-access-diagnosis"))
        prefix = "cloudflare_zero_trust_access_"
        drift = [dict(address=prefix + "service_token.gateway",
                      change=dict(before={"last_seen_at": "private", "private": 1},
                                  after={"last_seen_at": "different", "private": 2})),
                 dict(address="private"), None]
        for delta, expected in [
            (dict(resource_drift=drift), "resource_drift service_token.gateway.last_seen_at "
             "service_token.gateway.other unknown"),
            (dict(errored=True), "errored"),
            (dict(deferred_changes=["private"]), "deferred_changes"),
            (dict(complete=False), "complete=false"),
            (dict(applyable=False), "applyable=false"),
            (dict(complete=False, errored=True), "errored complete=false"),
        ]:
            labels = guard.access_stop_reason(delta).split()
            self.assertEqual(guard.checked(json.dumps(labels)), expected.split())
        for bad in (["private"], ["no-stop-flags", "errored"], ["application.console.private"], {}, None):
            self.assertFalse(guard.checked(json.dumps(bad)))
        self.assertFalse(guard.checked(b"private"))
        self.assertEqual(guard.checked(b'["no-stop-flags"]'), ["no-stop-flags"])

    def test_access_staff_fields_and_linkage(self):
        guard = rs.load("access_fields", os.path.join(HERE, "..", "files", "platform-access-diagnosis"))
        email = "@".join(("samuel", "arcforge.au"))
        staff = dict(account_id=guard.ACCOUNT, id="private", name="ClawRouter Console: Samuel via private Staff",
                     decision="allow", session_duration="15m", include=[dict(email=dict(email=email))],
                     require=[dict(saml=dict(identity_provider_id=guard.IDP, attribute_name="staff_username",
                                             attribute_value="samuel")), dict(login_method=dict(id=guard.IDP))],
                     app_count=1, reusable=True, approval_required=False, isolation_required=False,
                     purpose_justification_required=False, exclude=[], approval_groups=None,
                     connection_rules=None, mfa_config=None, purpose_justification_prompt=None)
        app = dict(account_id=guard.ACCOUNT, id=guard.CONSOLE, type="self_hosted", name="ClawRouter Console",
                   domain=guard.HOST + guard.PATHS[0], allowed_idps=[guard.IDP], session_duration="1h",
                   http_only_cookie_attribute=True, app_launcher_visible=False,
                   destinations=[dict(type="public", uri=guard.HOST + path) for path in guard.PATHS],
                   policies=[dict(id="private", precedence=2), dict(id="gateway", precedence=1)])
        def entry(name, obj):
            return dict(address=guard.PREFIX + name, mode="managed", change=dict(actions=["no-op"], before=obj))
        rows = [entry("policy.samuel[0]", staff), entry("application.console", app),
                entry("policy.gateway", dict(account_id=guard.ACCOUNT, id="gateway"))]
        drift = entry("policy.samuel[0]", dict(staff, app_count=0))
        drift["change"].update(actions=["update"], after=staff.copy())
        plan = dict(resource_changes=rows, resource_drift=[drift], variables=dict(samuel_email=dict(value=email)))
        self.assertTrue(guard.verified_staff_count(plan))
        gateway = "ClawRouter admin: staff gateway service token only"
        rows[2]["change"]["before"].update(name=gateway, decision="non_identity")
        item = dict(id=guard.CONSOLE, name=app["name"], paths=[d["uri"] for d in app["destinations"]])
        prior = dict(item, policies=[gateway])
        current = dict(item, policies=[gateway, staff["name"]])
        update = dict(actions=["update"], before=[prior], after=[current], after_unknown=[dict(paths=[False])])
        self.assertTrue(guard.verified_inventory(plan, update))
        for obj, delta in ((update, dict(actions=["create"])), (update, dict(after_unknown=[dict(paths=[True])])),
                           (update, dict(after=[current, current])), (prior, dict(id="other")),
                           (current, dict(paths=item["paths"][:-1])), (current, dict(policies=[gateway])),
                           (current, dict(extra=None)), (app, dict(policies=[])),
                           (rows[2]["change"]["before"], dict(decision="allow"))):
            with mock.patch.dict(obj, delta):
                self.assertFalse(guard.verified_inventory(plan, update))
        direct = rs.load("access_count", os.path.join(HERE, "..", "files", "platform-role-direct"))
        with self.assertRaisesRegex(ValueError, "incomplete Access plan"):
            direct.access_changes(plan, verify_count=guard.verified_staff_count)
        for change in (dict(errored=True), dict(complete=False), dict(applyable=False),
                       dict(deferred_changes=[{}]), dict(resource_drift=[drift, drift])):
            with self.assertRaisesRegex(ValueError, "unexpected Access drift"):
                direct.access_changes(dict(plan, **change), verify_count=guard.verified_staff_count)
        for obj, delta in ((drift, dict(previous_address="moved")),
                           (drift["change"]["before"], dict(reusable=False)),
                           (drift["change"]["before"], dict(extra=None)),
                           (drift["change"]["before"], dict(app_count=True)),
                           (drift["change"]["before"], dict(app_count=1)),
                           (app, dict(policies=[])), (staff, dict(app_count=2))):
            with mock.patch.dict(obj, delta):
                self.assertFalse(guard.verified_staff_count(plan))
        facts = guard.access_stop_reason(plan).split() + guard.readback(plan)
        self.assertEqual(facts, ["resource_drift", "policy.samuel[0].app_count"] +
                         [key + ".match" for key in guard.CHECKS])
        self.assertTrue(guard.complete(guard.checked(json.dumps(facts))))
        self.assertFalse(guard.complete(facts[:-1]))
        self.assertFalse(guard.checked(json.dumps(facts + [email])))
        with mock.patch.dict(drift["change"], before=staff.copy()):
            self.assertEqual(guard.access_stop_reason(plan), "resource_drift policy.samuel[0].equal-json")
        for obj, delta, label in [(staff, dict(require=[]), "staff"), (staff, dict(isolation_required=True), "controls"),
                                  (app, dict(policies=app["policies"][:1]), "linkage"),
                                  (app, dict(allowed_idps=[]), "console"), (staff, dict(app_count=2), "attachments")]:
            with mock.patch.dict(obj, delta):
                self.assertIn(label + ".different", guard.readback(plan))
        with mock.patch.dict(rows[0]["change"], actions=["update"]):
            self.assertIn("staff.unknown", guard.readback(plan))
        with mock.patch.dict(staff):
            del staff["mfa_config"]
            self.assertIn("controls.unknown", guard.readback(plan))
            staff["approval_required"] = True
            self.assertIn("controls.different", guard.readback(plan))
        with mock.patch.dict(staff, approval_required=True):
            self.assertIn("refresh.different", guard.readback(plan))
        self.assertTrue(guard.complete(guard.checked(json.dumps(["no-stop-flags"] + guard.readback(plan)))))

    def test_access_plan_only_once_at_the_reviewed_tree(self):
        d = rs.load("access_plan_order", os.path.join(HERE, "..", "files", "platform-role-direct"))
        order = "clawrouter-2377-groups-plan-01"
        for verb in d.ACCESS_PLAN:
            self.assertEqual(d.parse_request([verb, SHA, order]), (SHA, order, None))
            for args in ([verb, SHA[:8], order], [verb, SHA, order, "apply"], [verb, SHA, d.CONSOLE_ORDER]):
                with self.assertRaises(ValueError):
                    d.parse_request(args)
        plan = (b'  # cloudflare_zero_trust_access_policy.workspace_console["admin"] will be created\n'
                b'  # cloudflare_zero_trust_access_policy.workspace_console["status"] will be created\n'
                b'  # cloudflare_zero_trust_access_application.workspace_status[0] will be created\n'
                b'    + name = "private"\nPlan: 3 to add, 0 to change, 0 to destroy.\n')
        for bad in (plan * 2, plan.replace(b"admin", b"status"), plan.replace(b"0 to change", b"1 to change"),
                    b"Warning: incomplete\n" + plan, b"Note: Objects have changed outside of OpenTofu\n" + plan):
            self.assertFalse(d.access_summary(bad))
        a = mock.Mock(argv=[d.ACCESS_PLAN[0], SHA, order], sha=SHA)
        a.admitted_session.return_value = a.session
        a.trusted.side_effect = Path
        rows = []
        j = a.journal_owner.return_value
        j.journal_entries.return_value = rows
        def append(account, row, *, durable):
            self.assertTrue(durable)
            self.assertEqual(account, "samuel-direct-access-2377")
            rows.append(row)
        j.journal_append.side_effect = append
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(d.subprocess, "run") as run:
            d.CONSOLE_PLAN_ROOT = tmp
            d.SHELVES = Path(tmp, "releases")
            a.shelf = d.SHELVES / SHA
            Path(tmp, "current").symlink_to(a.shelf)
            a.role.CONFIG = Path(tmp, "config")
            a.role.CONFIG.write_text('{"repo":"arcforgelabs/platform"}')
            a.role.PATH = "/fixed"
            installed = a.role.installed_source.return_value
            installed.snapshot.return_value = tmp
            installed.selected.return_value = SHA
            for name in ("platform-role-direct", "platform-ordinary-provider", "platform-tofu"):
                for directory in (a.shelf / "sbin", Path(tmp, "ansible/roles/gateway-runner/files")):
                    directory.mkdir(parents=True, exist_ok=True)
                    (directory / name).write_text(name)
            launcher = a.shelf / "sbin/platform-role-direct"
            stack = Path(tmp, "fixture")
            stack.mkdir()
            (stack / "main.tf").write_text("reviewed")
            d.ACCESS_DIGEST = d.access_digest(stack)
            def checkout(sha, dest):
                shutil.copytree(stack, Path(dest, "tofu/clawrouter-access"))
            installed.checkout.side_effect = checkout
            with mock.patch.object(d, "ACCESS_DIGEST", "other"), self.assertRaisesRegex(ValueError, "Access source"):
                d.access_plan(a, launcher)
            self.assertFalse(rows)
            run.assert_not_called()
            run.return_value = mock.Mock(returncode=0, stdout=plan)
            self.assertEqual(d.access_plan(a, launcher), 0)
            self.assertEqual(run.call_args.args[0], [str(a.shelf / "sbin/platform-tofu"), "plan", "tofu/clawrouter-access"])
            self.assertEqual([r["event"] for r in rows], ["open", "start", "end"])
            self.assertNotIn("private", str(rows))
            with self.assertRaisesRegex(ValueError, "reconcile"):
                d.access_plan(a, launcher)
            a.argv[0] = d.ACCESS_PLAN[1]
            self.assertEqual(d.access_plan(a, launcher), 0)
            run.assert_called_once()
            for verb in d.ACCESS_DIAG:
                self.assertEqual(d.parse_request([verb, SHA, d.DIAG_ORDER]), (SHA, d.DIAG_ORDER, None))
                for bad in ([verb, SHA, order], [verb, SHA, d.DIAG_ORDER, "apply"], [verb, SHA[:8], d.DIAG_ORDER]):
                    with self.assertRaises(ValueError):
                        d.parse_request(bad)
            a.argv = [d.ACCESS_DIAG[0], SHA, d.DIAG_ORDER]
            for name in ("platform-tofu-sandbox", "platform-access-diagnosis"):
                for directory in (a.shelf / "libexec/platform-runner", Path(tmp, "ansible/roles/gateway-runner/files")):
                    directory.mkdir(parents=True, exist_ok=True)
                    (directory / name).write_text(name)
            guard = rs.load("diag_guard", os.path.join(HERE, "..", "files", "platform-access-diagnosis"))
            a.load.side_effect = lambda name, path: guard if name == "access_diagnosis" else mock.Mock()
            diag = []
            j.journal_entries.return_value = diag
            def record(account, row, *, durable):
                self.assertEqual(account, d.DIAG_ACCOUNT)
                self.assertTrue(durable)
                diag.append(row)
            j.journal_append.side_effect = record
            run.return_value = mock.Mock(returncode=0, stdout=b'["complete=false"]')
            self.assertEqual(d.access_plan(a, launcher), 0)
            self.assertEqual(run.call_args.args[0], [str(a.shelf / "sbin/platform-tofu"), "access-diagnose-2377"])
            self.assertEqual([r["event"] for r in diag], ["open", "start", "end"])
            self.assertEqual(diag[-1]["tail"], ["complete=false"])
            with self.assertRaisesRegex(ValueError, "reconcile"):
                d.access_plan(a, launcher)
            a.argv[0] = d.ACCESS_DIAG[1]
            self.assertEqual(d.access_plan(a, launcher), 0)
            self.assertEqual(run.call_count, 2)
            a.argv = [d.ACCESS_DIAG[0], SHA, d.FIELD_ORDER]
            self.assertEqual(d.parse_request(a.argv), (SHA, d.FIELD_ORDER, None))
            with self.assertRaises(ValueError):
                d.parse_request([d.ACCESS_DIAG[0], SHA, d.FIELD_ORDER + "x"])
            fields = []
            j.journal_entries.return_value = fields
            def field_record(account, row, *, durable):
                self.assertEqual(account, d.FIELD_ACCOUNT)
                self.assertTrue(durable)
                fields.append(row)
            j.journal_append.side_effect = field_record
            run.return_value = mock.Mock(returncode=0, stdout=json.dumps(["no-stop-flags"] + guard.readback({})))
            self.assertEqual(d.access_plan(a, launcher), 0)
            self.assertEqual([r["event"] for r in fields], ["open", "start", "end"])
            self.assertEqual(fields[-1]["journal"], d.FIELD_ORDER)
            self.assertEqual(diag[-1]["journal"], d.DIAG_ORDER)
            with self.assertRaisesRegex(ValueError, "reconcile"):
                d.access_plan(a, launcher)

            preview = []
            j.journal_entries.return_value = preview
            def preview_record(account, row, *, durable):
                self.assertEqual(account, d.STAGE_PREVIEW_ACCOUNT)
                self.assertTrue(durable)
                preview.append(row)
            j.journal_append.side_effect = preview_record
            for verb in d.STAGE_PREVIEW:
                self.assertEqual(d.parse_request([verb, SHA, d.STAGE_PREVIEW_ORDER]), (SHA, d.STAGE_PREVIEW_ORDER, None))
                for bad in ([verb, SHA, order], [verb, SHA, "clawrouter-2377-release-01"],
                            [verb, SHA, d.STAGE_PREVIEW_ORDER, "apply"], [verb, SHA[:8], d.STAGE_PREVIEW_ORDER]):
                    with self.assertRaises(ValueError):
                        d.parse_request(bad)
            output = (b"  # cloudflare_workers_script.stage will be updated in-place\n"
                      b"private\nPlan: 0 to add, 1 to change, 0 to destroy.\n")
            for bad in (output * 2, output.replace(b"stage", b"other"), b"Changes to Outputs:" + output,
                        b"Warning: incomplete\n" + output, b"Objects have changed outside\n" + output,
                        b"  # other will be created\n" + output):
                self.assertFalse(d.stage_preview_summary(bad))
            a.argv = [d.STAGE_PREVIEW[0], SHA, d.STAGE_PREVIEW_ORDER]
            installed.checkout.side_effect = lambda sha, dest: shutil.copytree(stack, Path(dest, "tofu/clawrouter-staging"))
            run.reset_mock()
            with self.assertRaisesRegex(ValueError, "Access source"):
                d.access_plan(a, launcher)
            self.assertFalse(preview)
            run.assert_not_called()
            d.STAGING_CUTS["release"] = (d.access_digest(stack), "0/1/0")
            run.return_value = mock.Mock(returncode=0, stdout=output)
            self.assertEqual(d.access_plan(a, launcher), 0)
            self.assertEqual(run.call_args.args[0], [str(a.shelf / "sbin/platform-tofu"), "plan", "tofu/clawrouter-staging"])
            self.assertEqual([row["event"] for row in preview], ["open", "start", "end"])
            self.assertNotIn("private", str(preview))
            with self.assertRaisesRegex(ValueError, "reconcile"):
                d.access_plan(a, launcher)
            a.argv[0] = d.STAGE_PREVIEW[1]
            self.assertEqual(d.access_plan(a, launcher), 0)
            run.assert_called_once()

            checks = []
            j.journal_file.side_effect = lambda account: account
            d.private_journal = mock.Mock(side_effect=ValueError("custody unavailable"))
            journals = {d.STAGE_CHECK_ACCOUNT: checks, d.STAGE_PREVIEW_ACCOUNT: preview,
                        d.STAGING_JOBS["clawrouter-2377-release-01"]: []}
            j.journal_entries.side_effect = lambda account, strict: journals[account]
            def capture_check(account, row, *, durable):
                self.assertTrue(durable)
                self.assertEqual(account, d.STAGE_CHECK_ACCOUNT)
                checks.append(row)
            j.journal_append.side_effect = capture_check
            for verb in d.STAGE_CHECK:
                self.assertEqual(d.parse_request([verb, SHA, d.STAGE_CHECK_ORDER]), (SHA, d.STAGE_CHECK_ORDER, None))
                for bad in ([verb, SHA, d.STAGE_PREVIEW_ORDER], [verb, SHA, d.STAGE_CHECK_ORDER, "apply"]):
                    with self.assertRaises(ValueError):
                        d.parse_request(bad)
            a.argv = [d.STAGE_CHECK[0], SHA, d.STAGE_CHECK_ORDER]
            run.reset_mock()
            with self.assertRaisesRegex(ValueError, "custody"):
                d.access_plan(a, launcher)
            d.private_journal.side_effect = None
            for row in preview:
                row["source"] = "c2569d9fa4b3ef9a222b9f377262b26d59f9ae26"
            with self.assertRaisesRegex(ValueError, "prerequisite"):
                d.access_plan(a, launcher)
            preview[-1].update(exit=1, provider_exit=1)
            release = journals[d.STAGING_JOBS["clawrouter-2377-release-01"]]
            release.append({"event":"open"})
            with self.assertRaisesRegex(ValueError, "prerequisite"):
                d.access_plan(a, launcher)
            release.clear()
            run.assert_not_called()
            run.return_value = mock.Mock(returncode=1, stdout=b"private: the stack has no plan keys on this host")
            self.assertEqual(d.access_plan(a, launcher), 1)
            self.assertEqual(run.call_args.args[0][1:], ["plan", "tofu/clawrouter-staging"])
            self.assertEqual([r["event"] for r in checks], ["open","start","end"])
            d.private_journal.assert_any_call(d.STAGE_PREVIEW_ACCOUNT, a.trusted)
            d.private_journal.assert_any_call(d.STAGING_JOBS["clawrouter-2377-release-01"], a.trusted)
            self.assertEqual(checks[-1]["tail"], ["plan-input-absent"])
            self.assertNotIn("private", str(checks))
            with self.assertRaisesRegex(ValueError, "reconcile"):
                d.access_plan(a, launcher)
            a.argv[0] = d.STAGE_CHECK[1]
            self.assertEqual(d.access_plan(a, launcher), 0)
            run.assert_called_once()
            self.assertEqual(d.stage_check_label(b"private", 1), "preview-failed-unclassified")
            self.assertEqual(d.stage_check_label(b"Error: Authentication error private", 1), "provider-auth-failed")
            self.assertEqual(d.stage_check_label(output, 0), "preview-shape-matched")
            self.assertEqual(d.stage_check_label(output * 2, 0), "preview-shape-differs")

            fresh = journals[d.STAGE_FRESH_ACCOUNT] = []
            for verb in d.STAGE_PREVIEW:
                self.assertEqual(d.parse_request([verb, SHA, d.STAGE_FRESH_ORDER]), (SHA, d.STAGE_FRESH_ORDER, None))
                with self.assertRaises(ValueError):
                    d.parse_request([verb, SHA, "clawrouter-2377-stage-plan-03"])
            a.argv = [d.STAGE_PREVIEW[0], SHA, d.STAGE_FRESH_ORDER]
            run.reset_mock()
            with self.assertRaisesRegex(ValueError, "diagnosis"):
                d.access_plan(a, launcher)
            for row in checks:
                row["source"] = "3f63e40cab8f77767d9c8ac3683976596feaaf83"
            for change in (dict(tail=["provider-auth-failed"]), dict(provider_exit=0), dict(caller="other")):
                with mock.patch.dict(checks[-1], change), self.assertRaisesRegex(ValueError, "diagnosis"):
                    d.access_plan(a, launcher)
            release.append({"event": "open"})
            with self.assertRaisesRegex(ValueError, "prerequisite"):
                d.access_plan(a, launcher)
            release.clear()
            run.assert_not_called()
            def capture_fresh(account, row, *, durable):
                self.assertTrue(durable)
                self.assertEqual(account, d.STAGE_FRESH_ACCOUNT)
                fresh.append(row)
            j.journal_append.side_effect = capture_fresh
            run.return_value = mock.Mock(returncode=0, stdout=output)
            self.assertEqual(d.access_plan(a, launcher), 0)
            self.assertEqual(run.call_args.args[0][1:], ["plan", "tofu/clawrouter-staging"])
            self.assertEqual(fresh[-1]["tail"], d.stage_preview_summary(output))
            self.assertEqual(checks[-1]["tail"], ["plan-input-absent"])
            with self.assertRaisesRegex(ValueError, "reconcile"):
                d.access_plan(a, launcher)
            a.argv[0] = d.STAGE_PREVIEW[1]
            self.assertEqual(d.access_plan(a, launcher), 0)
            run.assert_called_once()

    def test_console_plan_journals_once_with_no_apply_or_replay(self):
        direct = rs.load("console_plan_order", os.path.join(HERE, "..", "files", "platform-role-direct"))
        request = mock.Mock(argv=[direct.CONSOLE_PLAN[0], SHA, direct.CONSOLE_ORDER], sha=SHA)
        request.admitted_session.return_value = request.session
        journals = request.journal_owner.return_value
        # A completed earlier order stays in the journal. An unfinished one blocks.
        earlier = dict(journal="console-2399-release-5bd54359", job="console-2399-apply")
        entries = [dict(earlier, event="start")]
        migration = []
        journals.journal_entries.side_effect = lambda account, **kw: (
            migration if account == direct.ARCHIVE_ACCOUNT else entries)
        request.role.installed_source.return_value.selected.return_value = SHA
        def append(account, event, *, durable):
            self.assertEqual(account, "samuel-direct-console-release")
            self.assertTrue(durable)
            entries.append(event)
        journals.journal_append.side_effect = append
        source = [b"another Worker"]
        def checkout(sha, dest):
            self.assertEqual(sha, SHA)
            path = Path(dest, "tofu/console/bundle/dist-worker/index.js")
            path.parent.mkdir(parents=True)
            path.write_bytes(source[0])
        request.role.installed_source.return_value.checkout.side_effect = checkout
        direct.CONSOLE_WORKER = hashlib.sha256(b"reviewed Worker").hexdigest()
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(direct.subprocess, "run") as run, \
                mock.patch.object(direct, "private_journal"):
            direct.CONSOLE_PLAN_ROOT = temp
            direct.SHELVES = Path(temp, "releases")
            request.shelf = direct.SHELVES / "selected"
            Path(temp, "current").symlink_to(request.shelf)
            request.trusted.side_effect = Path
            request.role.PATH = "/fixed"
            request.role.CONFIG = Path(temp, "config")
            request.role.CONFIG.write_text('{"repo":"arcforgelabs/platform"}')
            request.role.installed_source.return_value.snapshot.return_value = temp
            for name in ("platform-role-direct", "platform-tofu"):
                for directory in ("releases/selected/sbin", "ansible/roles/gateway-runner/files"):
                    path = Path(temp, directory, name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(name)
            launcher = request.shelf / "sbin/platform-role-direct"
            approved = dict(journal="console-2766-d1", source=SHA, target="arcforge-console-orders",
                            operation="console-d1-0055", job="approval")
            for row in (dict(approved, event="start"), dict(approved, event="end", exit=0, result="done")):
                with self.assertRaisesRegex(ValueError, "migration receipt"):
                    direct.console_plan(request, launcher)
                migration.append(row)
            with self.assertRaisesRegex(ValueError, "earlier Console order"):
                direct.console_plan(request, launcher)
            run.assert_not_called()
            entries.append(dict(earlier, event="end", exit=0))
            run.side_effect = [mock.Mock(stdout=b"")]
            with self.assertRaisesRegex(ValueError, "reviewed Worker"):
                direct.console_plan(request, launcher)
            self.assertEqual(len(entries), 2)
            source[0] = b"reviewed Worker"
            run.reset_mock(side_effect=True)
            run.side_effect = [mock.Mock(stdout=b""), mock.Mock(returncode=0, stdout=b"private")]
            with mock.patch("builtins.print"):
                self.assertEqual(direct.console_plan(request, launcher), 1)
                with self.assertRaisesRegex(ValueError, "already opened"):
                    direct.console_plan(request, launcher)
            self.assertEqual([e["event"] for e in entries[2:]], ["open", "start", "end"])
            self.assertEqual({e["source"] for e in entries[2:]}, {SHA})
            self.assertEqual(entries[-1]["exit"], 1)
            self.assertEqual(entries[-1]["provider_exit"], 0)
            self.assertNotIn("private", str(entries))
            self.assertEqual(run.call_count, 2)
            self.assertEqual(run.call_args.args[0], [str(request.shelf / "sbin/platform-tofu"), "plan", "tofu/console"])

    def test_first_reply_retries_only_known_empty_delivery(self):
        direct = rs.load("delivery_journal", os.path.join(HERE, "..", "files", "platform-role-direct"))
        approval = direct.Approval(rs, None, None, [direct.LOCAL_HANDOFF, SHA, direct.LOCAL_JOURNAL])
        ledger = mock.Mock()
        approval.journal_owner = lambda: ledger
        start = dict(event="start", job="one", journal=approval.journal, operation=approval.mode)
        ledger.journal_entries.return_value = [start]
        with self.assertRaisesRegex(ValueError, "already used"):
            approval.qualify(None, None, None)
        approval.approved = (ledger, {"job": "one", "journal": approval.journal})
        approval.rehearsal_finished = True
        approval.finish(1)
        end = ledger.journal_append.call_args.args[1]
        self.assertEqual(end["result"], "no-handoff")
        ledger.journal_entries.return_value = [start, end]
        approval.qualify(None, None, None)
        ledger.journal_entries.return_value = [start, dict(end, result="done", exit=0)]
        with self.assertRaisesRegex(ValueError, "already used"):
            approval.qualify(None, None, None)

    def test_first_reply_requires_active_source_and_same_session_through_write(self):
        direct = rs.load("delivery_checks", os.path.join(HERE, "..", "files", "platform-role-direct"))
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(direct.sys, "stdout", new=mock.Mock()) as stream, \
                mock.patch.object(direct.tempfile, "TemporaryDirectory", return_value=mock.MagicMock()) as work:
            work.return_value.__enter__.return_value = folder
            shelf = Path(folder, "current")
            shelf.mkdir()
            direct.SHELVES = Path(folder, "releases")
            launcher = shelf / "sbin/platform-role-direct"
            approval = mock.Mock(shelf=shelf, sha=SHA, argv=[direct.LOCAL_HANDOFF, SHA, direct.LOCAL_JOURNAL])
            source = approval.role.installed_source.return_value
            source.selected.return_value = "other"
            with self.assertRaisesRegex(ValueError, "active source"):
                direct.local_handoff(approval, launcher)
            approval.authorize.assert_not_called()
            source.selected.return_value = SHA
            source.snapshot.return_value = folder
            approval.trusted.return_value.read_bytes.return_value = b'{"repo":"arcforgelabs/platform"}'
            approval.trusted.return_value.read_text.return_value = "age1yubikey1" + "a" * 32
            job = mock.MagicMock()
            approval.load.return_value.start.return_value = job
            result = job.__enter__.return_value.run.return_value
            result.stdout = b"{}"
            result.returncode = 0
            with mock.patch.object(direct, "seal_local_delivery", return_value=b"sealed"):
                approval.admitted_session.return_value = "changed"
                with self.assertRaisesRegex(ValueError, "before handoff"):
                    direct.local_handoff(approval, launcher)
                approval.finish.assert_called_once_with(1)
                stream.buffer.write.assert_not_called()
                approval.finish.reset_mock()
                approval.admitted_session.return_value = approval.session
                stream.buffer.write.return_value = 2
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    direct.local_handoff(approval, launcher)
                approval.finish.assert_not_called()
                stream.buffer.write.return_value = 6
                self.assertEqual(direct.local_handoff(approval, launcher), 0)
                stream.buffer.flush.assert_called_once()
                approval.finish.assert_called_once_with(0)

    def test_first_reply_delivery_is_exact_and_never_seals_another_pairing(self):
        direct = rs.load("local_delivery", os.path.join(HERE, "..", "files", "platform-role-direct"))
        context = rs.load("local_delivery_job", os.path.join(HERE, "..", "files", "platform-job-context"))
        argv = [direct.LOCAL_HANDOFF, SHA, direct.LOCAL_JOURNAL]
        self.assertEqual(direct.parse_request(argv), (SHA, direct.LOCAL_JOURNAL, None))
        for bad in (argv[:-1], argv + ["extra"], argv[:-1] + ["wrong"], [argv[0], "main", argv[2]]):
            with self.assertRaises(ValueError):
                direct.parse_request(bad)
        for request in (argv, ["status", direct.LOCAL_JOURNAL]):
            approval = direct.Approval(rs, None, None, request)
            self.assertEqual(approval.account, "samuel-direct-first-reply")
        ordinary = direct.Approval(rs, None, None, [SHA, "other-role"])
        self.assertNotEqual(ordinary.account, approval.account)
        job = SimpleNamespace(owner="/installed/platform-role-direct", sha=SHA, owner_args=argv,
                              authority={"kind": "installed"})
        output = ["output", "tofu/console"]
        context.Job._policy(job, output, {})
        for args in (["output", "tofu/stripe"], output + ["extra"], ["apply", "tofu/console", SHA]):
            with self.assertRaises(ValueError):
                context.Job._policy(job, args, {})
        for bad in (argv[:-1] + ["wrong"], ["tools", SHA, argv[2]], [argv[0], "b" * 40, argv[2]]):
            job.owner_args = bad
            with self.assertRaises(ValueError):
                context.Job._policy(job, output, {})
        selected = {"account": direct.LOCAL_ACCOUNT, "enrollment": direct.LOCAL_PAIRING,
                    "report_id": "synthetic-report-id", "report_secret": "synthetic-secret",
                    "tunnel_token": "synthetic-tunnel"}
        pin = "age1yubikey1" + "a" * 32
        sealed = b"-----BEGIN AGE ENCRYPTED FILE-----\nfixture\n-----END AGE ENCRYPTED FILE-----"
        harbor = dict(selected, account=direct.HARBOR_ACCOUNT, enrollment=direct.HARBOR_PAIRING)
        store = {direct.LOCAL_PAIRING: selected, direct.HARBOR_PAIRING: harbor, "other": {"secret": "never"}}
        row = {"value": store, "sensitive": True}
        outputs = {"local_gateway_credentials": row, "self_hosted_pilot_credentials": {"value": "never"}}
        with mock.patch.object(direct.subprocess, "run", return_value=SimpleNamespace(stdout=sealed, returncode=0)) as age:
            second = [direct.HARBOR_HANDOFF, SHA, direct.HARBOR_JOURNAL]
            self.assertEqual(direct.parse_request(second), (SHA, direct.HARBOR_JOURNAL, None))
            self.assertEqual(direct.Approval(rs, None, None, second).account, "samuel-direct-harbor")
            job.owner_args = second
            context.Job._policy(job, output, {})
            for cross in (argv[:-1] + second[-1:], second[:-1] + argv[-1:]):
                job.owner_args = cross
                with self.assertRaises(ValueError):
                    direct.parse_request(cross)
                with self.assertRaises(ValueError):
                    context.Job._policy(job, output, {})
            self.assertEqual(direct.seal_local_delivery(outputs, pin, {}, direct.HARBOR_HANDOFF), sealed)
            self.assertEqual(json.loads(age.call_args.kwargs["input"]), harbor)
            store[direct.HARBOR_PAIRING] = selected
            with self.assertRaises(ValueError):
                direct.seal_local_delivery(outputs, pin, {}, direct.HARBOR_HANDOFF)
            age.reset_mock()
            self.assertEqual(direct.seal_local_delivery(outputs, pin, {}), sealed)
            self.assertEqual(json.loads(age.call_args.kwargs["input"]), selected)
            self.assertEqual(age.call_args.args[0][-1], pin)
            age.reset_mock()
            for wrong in (dict(selected, account="cother"), dict(selected, enrollment="other"),
                          dict(selected, extra="no"), dict(selected, tunnel_token="")):
                store[direct.LOCAL_PAIRING] = wrong
                with self.assertRaises(ValueError):
                    direct.seal_local_delivery(outputs, pin, {})
            del store[direct.LOCAL_PAIRING]
            with self.assertRaises(KeyError):
                direct.seal_local_delivery(outputs, pin, {})
            age.assert_not_called()

    def test_direct_check_and_tools_requests_are_exact_and_keep_old_forms(self):
        direct = rs.load("direct_modes_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        for mode in ("check", "tools", "grafana-key-dates", "grafana-key-dates-reconcile",
                     "archive-migrate", "archive-migrate-reconcile", "console-d1-0041", "console-d1-0041-reconcile",
                     "console-d1-0042", "console-d1-0042-reconcile", "console-d1-0043", "console-d1-0043-reconcile"):
            args = [mode, SHA, "review-reef"]
            self.assertEqual(direct.parse_request(args), (SHA, "review-reef", None))
            self.assertEqual(direct.Approval(None, None, None, args).mode, mode)
        migration = direct.Approval(None, None, None, ["archive-migrate", SHA, "archive-console"])
        status = direct.Approval(None, None, None, ["archive-migrate-status", "archive-console"])
        self.assertEqual(migration.account, "samuel-direct-console")
        self.assertEqual(status.account, migration.account)
        status = direct.Approval(None, None, None, ["console-d1-0041-status", "support-console"])
        self.assertEqual(status.account, migration.account)
        sure = direct.Approval(None, None, None, ["sure-activate", SHA, "sure-fixture"])
        self.assertEqual(sure.account, "samuel-direct-sure")
        self.assertEqual(direct.main(["sure-activate", SHA, "sure-fixture"]), 2)
        for args in (["apply", SHA, "review-reef"], ["check", "main", "review-reef"],
                     ["grafana-key-dates", "main", "review-grafana"],
                     ["grafana-key-dates-reconcile", SHA, "review-grafana", "--write"],
                     ["console-d1-0042", "main", "reef-console"],
                     ["console-d1-0043", "main", "reef-console"],
                     ["console-d1-0042", SHA, "reef-console", "--sql"],
                     ["console-d1-0043", SHA, "reef-console", "--sql"],
                     ["console-d1-0041", "main", "support-console"],
                     ["console-d1-0041", SHA, "support-console", "--sql"],
                     ["check", SHA, "Bad Journal"], ["tools", SHA, "review-reef", "--extra"],
                     ["recover", "tools", SHA, "prior-reef", "review-reef"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                direct.parse_request(args)
        self.assertEqual(direct.parse_request([SHA, "review-reef"]), (SHA, "review-reef", None))
        self.assertEqual(direct.parse_request(["status", "review-reef"]), ("status", "review-reef", None))
        self.assertEqual(direct.parse_request(["recover", SHA, "prior-reef", "review-reef"]),
                         (SHA, "review-reef", "prior-reef"))

    def test_arc_reader_blocks_residue_and_wrong_identity(self):
        d = rs.load("arc_reader_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        api = mock.Mock()
        api.tokens.return_value = [{"name": d.ARC_JOURNAL}]
        with self.assertRaises(ValueError):
            d.arc_reader_absent(api)
        for status, identity in (("disabled", "a"), ("active", "b")):
            api.request.return_value = {"result": {"status": status, "id": identity}}
            with self.assertRaises(ValueError):
                d.arc_reader_active(api, "a")
        api.refused = False
        api.request.side_effect = SystemExit(1)
        with self.assertRaises(SystemExit):
            d.arc_reader_active(api, "a")

    def test_arc_no_handoff_checks_removal_without_replaying_post(self):
        d = rs.load("arc_failed_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        mint, customer, minter, api = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        mint.Api.side_effect = [minter, api]
        minter.tokens.return_value = []
        parent = {"id": "b" * 32, "value": "synthetic"}
        minter.request.side_effect = [{"result": []}, {"result": parent}, {"success": True}]
        customer.customer_backup.return_value = {"backup_passphrase": "synthetic"}
        api.request.side_effect = [{"result": {"id": parent["id"], "status": "active"}}, SystemExit(1)]
        with mock.patch.object(d, "arc_point", return_value="point"), self.assertRaises(SystemExit):
            d.roboforge_read_config(mint, customer, arc=True)
        self.assertEqual(api.request.call_count, 2)
        minter.request.assert_called_with("DELETE", "user/tokens/" + parent["id"])
        self.assertEqual(minter.tokens.call_count, 2)

    def test_target2_attended_owner_uses_pin_and_fixed_modules(self):
        import sqlite3
        d = rs.load("target2_attended", os.path.join(HERE, "..", "files", "platform-role-direct"))
        snapshot = Path(HERE).parents[3]
        files = Path(HERE).parent / "files"
        job = mock.Mock(mode=d.PAYG_OWNER, sha=SHA, shelf=files)
        ids = [str(n) * 8 + "-2222-4333-8444-555555555555" for n in range(1, 4)]
        job.argv = [job.mode, SHA, job.mode + "-814", *ids, "b"*64, "1900000000"]
        job.trusted = lambda path: files / path.name
        job.admitted_session.return_value = job.session
        runner = mock.Mock()
        setup = rs.load("target2_attended_reader", str(files / "platform-order-setup"))
        setup._attended_reporting_key = mock.Mock()
        setup.openai_page = mock.Mock()
        def load(name, path):
            if name.startswith("evidence_"):
                return runner if path.name == "platform-order-runner" else setup
            return rs.load(name, str(path))
        job.load = load
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE daily_fx(day, rate, observed)")
        db.execute("INSERT INTO daily_fx VALUES(0, '3/2', 600000)")
        p = dict(approval_source="f"*40, order_id=ids[0], buyer_uid=ids[1], hold=ids[2], account_id="cmanat",
                 ai_project="proj_1b1wJsNyXWbtiw1oTSPvnDE8", ai_key_id="key_fixture", start=600, expires=4200)
        runner.target2_placements.return_value = {"inference": [10, 20, 30]}
        runner.trial_database.return_value = (db, p)
        runtime = runner.InstalledTrial.return_value
        runtime.pin, runtime.digest = p, "b"*64
        runtime.wallet._row.return_value = (None,) * 4
        setup._attended_reporting_key.return_value = b"fixture\n"
        setup.openai_page.return_value = dict(object="page", has_more=False,
            data=[dict(object="bucket", start_time=0, end_time=86400, results=[])])
        with mock.patch("time.time_ns", return_value=700000000000), mock.patch("time.time", return_value=700):
            compare = mock.Mock(return_value="ahead")
            self.assertNotEqual(SHA, p["approval_source"])
            self.assertEqual(d.target2_evidence(job, snapshot, None, compare), 0)
            compare.assert_called_once_with(p["approval_source"], SHA)
            runner.trial_database.return_value = (sqlite3.connect(":memory:"), p)
            compare.return_value = "diverged"
            with self.assertRaisesRegex(ValueError, "descend"):
                d.target2_evidence(job, snapshot, None, compare)
        runner.trial_database.assert_called_with(readonly=True)
        job.authorize.assert_called_once_with(d.TARGET, SHA)
        job.finish.assert_called_once_with(0)
        self.assertEqual(job.placements, runner.target2_placements.return_value)
        self.assertEqual(runner.target2_placements.call_count, 2)
        self.assertIn(p["ai_key_id"], job.evidence_scope)
        self.assertNotIn("supplier_reader", sys.modules)

    def test_target2_evidence(self):
        d = rs.load("evidence_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        ids = [str(n) * 8 + "-2222-4333-8444-555555555555" for n in range(1, 4)]
        for task in d.PAYG_EVIDENCE:
            args = [task, SHA, task + "-814", *ids, "a" * 64]
            if task == d.PAYG_OWNER:
                args.append("1900000000")
            job = d.Approval(None, None, None, args)
            self.assertEqual(job.account, "samuel-direct-target2-" + task.split("-")[-1])
            self.assertEqual(d.Approval(None, None, None, ["status", args[2]]).account, job.account)
            for invalid in (args[:-1], args + ["1"], args[:2] + ["payg-trial-cleanup-814"] + args[3:]):
                with self.assertRaises(ValueError):
                    d.parse_request(invalid)
        import hashlib
        journal = mock.Mock()
        job.journal_owner = lambda: journal
        digest = hashlib.sha256(" ".join(args[3:]).encode()).hexdigest()
        who = dict(operation=d.PAYG_DAY, journal=args[2], target=d.TARGET, source=SHA, job="prior")
        entries = [dict(who, event="start", command=f"{d.PAYG_DAY} {SHA} {digest}"),
                   dict(who, event="end", result="evidence-unconfirmed", exit=1)]
        journal.journal_entries.return_value = entries
        job.qualify(None, None, None)
        for bad in (entries[:1], [entries[0], dict(entries[1], result="done", exit=0)],
                    [dict(entries[0], command="different"), entries[1]]):
            journal.journal_entries.return_value = bad
            self.assertRaises(ValueError, job.qualify, None, None, None)
        job, runtime = mock.Mock(), mock.Mock()
        setup = rs.load("target2_reader", os.path.join(HERE, "..", "files", "platform-order-setup"))
        setup._attended_reporting_key = mock.Mock()
        setup.openai_page = mock.Mock()
        runtime.pin = dict(ai_project="project", ai_key_id="id", expires=1999999999)
        runtime.wallet._row.return_value = (None,) * 4
        setup.openai_page.return_value = dict(object="page", has_more=False,
            data=[dict(object="bucket", start_time=86400, end_time=172800, results=[])])
        setup._attended_reporting_key.return_value = b"fixture\n"
        reader = setup.Target2Reports(job, None, runtime, 86400000)
        job.approved = None
        self.assertRaises(ValueError, reader.unused)
        setup._attended_reporting_key.assert_not_called()
        job.approved = object()
        job.admitted_session.return_value = job.session
        reader.unused()
        self.assertEqual(setup.openai_page.call_count, 2)
        setup.openai_page.return_value["data"][0]["results"] = [{}]
        self.assertRaises(ValueError, reader.unused)
        self.assertRaises(ValueError, reader.verified_reporting_token, "other")
        job.mode = d.PAYG_DAY
        runtime.owner_eligibility.return_value = 2000000000
        self.assertTrue(reader.exclusive_text_key("project", "id", 86400000, 172800000))
        self.assertFalse(reader.exclusive_text_key("project", "other", 86400000, 172800000))

    def test_target2_cleanup_separate_single_use_approval(self):
        d = rs.load("cleanup_direct_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        ids = [str(n) * 8 + "-2222-4333-8444-555555555555" for n in range(1, 4)]
        args = [d.PAYG_CLEANUP, SHA, d.PAYG_CLEANUP + "-814", *ids, "a" * 64]
        for invalid in (args[:-1], args[:-1] + ["bad"], args[:3] + [ids[0]] * 3 + args[-1:],
                        args[:2] + ["payg-store-prepare-814"] + args[3:]):
            with self.assertRaises(ValueError):
                d.parse_request(invalid)
        job = d.Approval(None, None, None, args)
        self.assertEqual(job.account, "samuel-direct-target2-cleanup")
        self.assertEqual(d.Approval(None, None, None, ["status", args[2]]).account, job.account)
        journal = mock.Mock()
        job.journal_owner = lambda: journal
        journal.journal_entries.return_value = []
        job.qualify(None, None, None)
        journal.journal_entries.return_value = [dict(event="start", job="prior", journal=args[2],
                                                       operation=args[0])]
        with self.assertRaises(ValueError):
            job.qualify(None, None, None)

    def test_target2_fixed_store_and_recovery(self):
        import hashlib
        d = rs.load("payg_direct_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        order = "11111111-2222-4333-8444-555555555555"
        buyer = "22222222-2222-4333-8444-555555555555"
        for mode in d.PAYG_STORE:
            args = [mode, SHA, mode + "-814", order, buyer]
            for invalid in (args[:3], args[:-1] + [order], args[:2] + ["other", order, buyer],
                            args + ["extra"], [mode, "main", *args[2:]]):
                with self.assertRaises(ValueError):
                    d.parse_request(invalid)
            job = d.Approval(None, None, None, args)
            self.assertEqual(job.account, "samuel-direct-target2")
            entries = [dict(event="start", job="id", operation=mode, journal=args[2], source=SHA,
                            target=d.TARGET, command=mode + " " + SHA + " " +
                            hashlib.sha256((order + " " + buyer).encode()).hexdigest())]
            journal = mock.Mock()
            journal.journal_entries.return_value = entries
            job.journal_owner = lambda: journal
            if mode == d.PAYG_STORE[1]:
                with self.assertRaises(ValueError):
                    job.qualify(None, None, None)
                entries.insert(0, dict(event="end", job="prior", journal=d.PAYG_STORE[0] + "-814",
                                       operation=d.PAYG_STORE[0], result="done", exit=0))
            job.qualify(None, None, None)
            self.assertEqual(job.retry_of, args[2])
            other = d.Approval(None, None, None, args[:3] + [buyer, order])
            other.journal_owner = lambda: journal
            with self.assertRaises(ValueError):
                other.qualify(None, None, None)
            entries.append(dict(event="end", job="id", journal=args[2], result="done"))
            with self.assertRaises(ValueError):
                job.qualify(None, None, None)

    def test_arc_recovery_selects_only_latest_and_pins_recipient(self):
        d = rs.load("arc_direct_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        args = [d.ARC_RECOVERY, SHA, d.ARC_JOURNAL, d.ARC_RECIPIENT]
        for invalid in (args[:3], args[:3] + ["a" * 64], args[:2] + [d.ROBOFORGE_JOURNAL, args[3]]):
            with self.assertRaises(ValueError):
                d.parse_request(invalid)
        for wire in (args, ["status", d.ARC_JOURNAL]):
            self.assertEqual(d.Approval(None, None, None, wire).account, "samuel-direct-arc-drill")
        mint = mock.Mock(ACCOUNT_ID="a" * 32)
        minter, api, customer = mock.Mock(), mock.Mock(), mock.Mock()
        mint.Api.side_effect = [minter, api]
        parent = {"id": "b" * 32, "value": "synthetic"}
        minter.request.side_effect = [{"result": []}, {"result": parent}]
        minter.tokens.return_value = []
        api.refused = True
        api.request.side_effect = [
            SystemExit(1), {"result": {"id": parent["id"], "status": "active"}},
            {"result": {"accessKeyId": "read", "secretAccessKey": "temporary", "sessionToken": "session"}}]
        customer.customer_backup.return_value = {"backup_passphrase": "synthetic"}
        prefix = f"openclaw/backups/prod-gw-{REHEARSAL_BOX}-01/"
        point = "20261227T060000Z-0123abcd.tar.gz"
        xml = ('<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
               f'<Name>{REHEARSAL_BOX}-gw-backups</Name><Prefix>{prefix}</Prefix><IsTruncated>false</IsTruncated>'
               f'<Contents><Key>{prefix}{point}</Key></Contents>'
               f'<Contents><Key>{prefix}20261226T060000Z-0123abcd.tar.gz</Key></Contents>'
               f'<Contents><Key>{prefix}other/20261228T060000Z-0123abcd.tar.gz</Key></Contents>'
               '</ListBucketResult>').encode()
        mint.purge_run.side_effect = [b"denied\n403", xml + b"\n200"]
        with mock.patch.object(d.time, "sleep"):
            result = d.roboforge_read_config(mint, customer, arc=True)
        self.assertEqual(api.request.call_args_list[:2], [mock.call("GET", "user/tokens/verify")] * 2)
        self.assertEqual(mint.purge_run.call_count, 2)
        mint.purge_run.side_effect = None
        self.assertEqual(result["point"], point)
        customer.customer_backup.assert_called_once_with(REHEARSAL_BOX, initialize=False)
        self.assertEqual(mint.token_body.call_args.args[3], [f"{REHEARSAL_BOX}-gw-backups"])
        request = api.request.call_args.args[2]
        self.assertEqual(request["objects"], ["openclaw/openclaw-storage.json", prefix + point])
        self.assertEqual(request["permission"], "object-read-only")
        self.assertEqual(request["bucket"], f"{REHEARSAL_BOX}-gw-backups")
        for bad in (xml.replace(b"false", b"true"), xml.replace(f"{REHEARSAL_BOX}".encode(), b"other"), b"<bad"):
            mint.purge_run.return_value = bad + b"\n200"
            with self.assertRaises(ValueError):
                d.arc_point(mint, parent)

    def test_roboforge_recovery_binds_recipient_and_exposes_only_the_named_objects(self):
        direct = rs.load("direct_recovery_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        args = [direct.ROBOFORGE_RECOVERY, SHA, direct.ROBOFORGE_JOURNAL, "a" * 64]
        self.assertEqual(direct.parse_request(args), (SHA, direct.ROBOFORGE_JOURNAL, None))
        for invalid in (args[:3], [*args[:2], "other-backup", args[3]], [*args[:3], "missing"]):
            with self.assertRaises(ValueError):
                direct.parse_request(invalid)
        approval = direct.Approval(None, None, None, args)
        status = direct.Approval(None, None, Path("/shelf"), ["status", direct.ROBOFORGE_JOURNAL])
        self.assertEqual(approval.account, "samuel-direct-roboforge")
        self.assertEqual(status.account, approval.account)

        mint = mock.Mock(ACCOUNT_ID="a" * 32)
        minter, api = mock.Mock(), mock.Mock()
        mint.Api.side_effect = [minter, api]
        minter.request.side_effect = [{"result": []}, {"result": {"id": "b" * 32, "value": "synthetic-parent"}}]
        api.request.return_value = {"result": {"accessKeyId": "read", "secretAccessKey": "temporary",
                                               "sessionToken": "session"}}
        customer = mock.Mock()
        customer.customer_backup.return_value = {"backup_passphrase": "synthetic"}
        config = direct.roboforge_read_config(mint, customer)["storage"]["locations"]["offsite"]
        self.assertEqual(config["encryption"]["passphrase"], "synthetic")
        self.assertEqual(config["settings"]["bucket"], f"{TEAM_BOX}-gw-backups")
        customer.customer_backup.assert_called_once_with(TEAM_BOX, initialize=False)
        self.assertEqual(mint.token_body.call_args.args[2:4],
                         (["Workers R2 Storage Bucket Item Read"], [f"{TEAM_BOX}-gw-backups"]))
        api.request.assert_called_with("POST", f"accounts/{mint.ACCOUNT_ID}/r2/temp-access-credentials", {
            "bucket": f"{TEAM_BOX}-gw-backups",
            "parentAccessKeyId": "b" * 32,
            "ttlSeconds": 10800,
            "permission": "object-read-only",
            "objects": ["openclaw/openclaw-storage.json",
                        "openclaw/backups/archive-df32a702-6ac7-4f10-b2e8-1dfdc4e7968d/"
                        "20261213T110540Z-a7d43421.tar.gz"],
        })
        api.close.assert_called_once_with()
        minter.close.assert_called_once_with()

        start = {"journal": direct.ROBOFORGE_JOURNAL, "operation": direct.ROBOFORGE_RECOVERY,
                 "event": "start", "job": "job-1"}
        journal = mock.Mock()
        with mock.patch.object(approval, "journal_owner", return_value=journal):
            journal.journal_entries.return_value = [start, dict(start, event="end", result="no-handoff")]
            approval.qualify(None, None, None)
            for entries in ([start], [start, dict(start, event="end", result="done")]):
                journal.journal_entries.return_value = entries
                with self.assertRaisesRegex(ValueError, "already used"):
                    approval.qualify(None, None, None)
        approval.approved = (journal, {key: value for key, value in start.items() if key != "event"})
        approval.rehearsal_finished = True
        approval.finish(1)
        self.assertEqual(journal.journal_append.call_args.args[1]["result"], "no-handoff")
        expiry = int(time.time()) + 100
        approval.finish(0, recovery_receipt=("synthetic-sealed-input", expiry))
        journal_account, recorded = journal.journal_append.call_args.args
        self.assertEqual(journal_account, "samuel-direct-roboforge")
        self.assertEqual(recorded["sealed_config"], "synthetic-sealed-input")
        self.assertTrue(journal.journal_append.call_args.kwargs["durable"])
        journal.journal_entries.return_value = [start, recorded]
        with (mock.patch.object(status, "load"), mock.patch.object(status, "journal_owner", return_value=journal),
              mock.patch.object(direct, "require_tailnet"), mock.patch("builtins.print") as output):
            self.assertEqual(status.status(), 0)
            output.assert_called_once()
            payload = json.loads(output.call_args.args[0])
        self.assertEqual(payload, {"journal": direct.ROBOFORGE_JOURNAL, "sealed_config": "synthetic-sealed-input"})

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required for the recovery handoff")
    def test_roboforge_recovery_config_can_only_be_opened_by_the_recipient(self):
        direct = rs.load("direct_recovery_cms_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        with tempfile.TemporaryDirectory() as scratch:
            certificate = os.path.join(scratch, "recipient.pem")
            key = os.path.join(scratch, "recipient.key")
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-noenc",
                            "-subj", "/CN=Fixture", "-keyout", key, "-out", certificate],
                           check=True, capture_output=True)
            config = {"passphrase": "synthetic-recovery-phrase"}
            sealed = direct.seal_recovery_config(certificate, config)
            self.assertNotIn(config["passphrase"], sealed)
            opened = subprocess.run(
                ["openssl", "cms", "-decrypt", "-binary", "-inform", "DER", "-recip", certificate, "-inkey", key],
                input=direct.base64.b64decode(sealed), check=True, capture_output=True,
            )
            self.assertEqual(json.loads(opened.stdout), config)

    def test_sure_approval_is_attended_and_does_not_share_the_role_journal(self):
        direct = rs.load("direct_sure_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        native = mock.Mock()
        journals = mock.Mock()
        staff = mock.Mock()
        address = mock.Mock()
        address.openbao_addr.return_value = "https://synthetic.example"
        role = mock.Mock()
        role.load.side_effect = lambda name, _: {"direct_native": native, "direct_journal": journals,
                                                "direct_staff": staff, "direct_address": address}[name]
        trusted = mock.Mock()
        staff.login.side_effect = lambda deliver, **kwargs: deliver("https://synthetic.example/device")
        for foreground, sessions in ((False, ["bound"]), (True, ["bound", "changed"])):
            with self.subTest(foreground=foreground), mock.patch("builtins.open", mock.mock_open()), \
                    mock.patch.object(direct.os, "tcgetpgrp", return_value=10 if foreground else 20), \
                    mock.patch.object(direct.os, "getpgrp", return_value=10):
                approval = direct.Approval(role, trusted, Path("/shelf"), ["sure-activate", SHA, "sure-new"])
                approval.admitted_session = mock.Mock(side_effect=sessions)
                approval.session = "bound"
                approval.ledger = journals, []
                with self.assertRaises(ValueError):
                    approval.authorize("sure-1", SHA)
        journals.journal_append.assert_not_called()
        approval = direct.Approval(role, trusted, Path("/shelf"), ["sure-activate", SHA, "sure-new"])
        approval.journal_owner = mock.Mock(return_value=journals)
        journals.journal_entries.return_value = [{"event": "start", "operation": "sure-activate",
            "source": "b" * 40, "target": "sure-1", "job": "job-old", "journal": "sure-old"}]
        github = mock.Mock(return_value={"status": "behind"})
        with self.assertRaises(ValueError):
            approval.qualify(github, "arcforgelabs/platform", "fixture")
        github.return_value = {"status": "ahead"}
        approval.qualify(github, "arcforgelabs/platform", "fixture")
        self.assertEqual(approval.retry_of, "sure-old")
        personal = direct.Approval(role, trusted, Path("/shelf"), ["sure-personal", SHA, "sure-next"])
        self.assertEqual(personal.account, direct.SURE_ACCOUNT)
        personal.journal_owner = mock.Mock(return_value=journals)
        with self.assertRaises(ValueError):
            personal.qualify(github, "arcforgelabs/platform", "fixture")
        self.assertEqual(direct.main(["sure-personal", SHA, "sure-next"]), 2)
        journals.journal_entries.assert_called_with("samuel-direct-sure", strict=True)

    def test_reef_prepare_requires_a_closed_consistent_record(self):
        direct = rs.load("reef_prep", os.path.join(HERE, "..", "files", "platform-role-direct"))
        sha = "a" * 40
        self.assertEqual(direct.parse_request(["reef-prepare", sha, "reef-2779-prepare"])[0], sha)
        with self.assertRaises(ValueError):
            direct.parse_request(["reef-prepare", sha, "other"])
        base = dict(caller="samuel", source=sha, journal=direct.REEF_STAGE_ORDER, target=direct.REEF_STAGE_STACK,
                    plan_sha256="b" * 64)
        job = dict(base, job="reef-2779-create")
        handoff = dict(old=dict(server_id="old", disk_id="1"), new=dict(server_id="new", disk_id="2"))
        rows = [dict(base, event="open", order="https://github.com/arcforgelabs/platform/pull/2779"),
                dict(job, event="start"), dict(job, event="end", exit=0, handoff=handoff),
                dict(base, event="close", result="done")]
        self.assertEqual(direct.reef_binding(rows), handoff)
        entries = list(rows)
        journal = mock.Mock()
        journal.journal_entries.side_effect = lambda account, strict: list(entries)
        journal.journal_append.side_effect = lambda account, item, durable: entries.append(item)
        def record(action):
            direct.reef_switch_receipt(journal, action, sha, "c" * 64, 0, handoff)
        with self.assertRaises((ValueError, KeyError)):
            record("review")
        for op in ("prepare", "copy"):
            if op == "copy":
                self.assertTrue(direct.reef_preview(entries, handoff))
                with self.assertRaises(ValueError):
                    direct.reef_preview(entries, {})
                with self.assertRaises((KeyError, ValueError)):
                    record("review")
            event = dict(target=direct.TARGET, operation="reef-" + op, job=op,
                         journal="reef-2779-" + op, source=sha)
            entries.extend([dict(event, event="start"), dict(event, event="end", result="done", exit=0)])
        old = list(entries)
        entries[-2:] = [dict(entries[-2], source="9753ac31161926a2ec59a899c9333bf413004c0e",
                             at="2026-12-28T12:03:46Z")]
        recovery = [{} for _ in range(6)]
        final = dict(operation="reef-final", journal="reef-2779-final", job="new", target=direct.TARGET, source=sha)
        with mock.patch.object(direct, "reef_rental_rows", return_value=recovery), mock.patch.object(
                direct, "reef_preserved"):
            self.assertTrue(direct.reef_preview(entries, handoff))
            recovery.append(dict(final, event="start"))
            self.assertFalse(direct.reef_preview(entries, handoff))
            with self.assertRaises(ValueError):
                record("review")
            recovery.append(dict(final, event="end", exit=0, result="done"))
            for field in ("job", "source", "operation", "target", "journal"):
                with mock.patch.dict(recovery[-1], {field: "different"}), self.assertRaises(ValueError):
                    record("review")
            record("review")
            record("start")
            record("end")
            with self.assertRaises(ValueError):
                record("review")
        entries[:] = old
        self.assertFalse(direct.reef_preview(entries, handoff))
        with mock.patch.dict(entries[-1], dict(exit=1)), self.assertRaises(ValueError):
            record("review")
        record("review")
        with self.assertRaises(ValueError):
            direct.reef_switch_receipt(journal, "start", sha, "d" * 64, 0, handoff)
        record("start")
        with self.assertRaises(ValueError):
            record("start")
        record("end")
        with self.assertRaises(ValueError):
            record("review")
        for row, change in [(rows[2], dict(exit=1)), (rows[3], dict(source="c" * 40)),
                            (handoff["new"], dict(disk_id="1")), (rows[1], dict(plan_sha256="c" * 64))]:
            with mock.patch.dict(row, change), self.assertRaises(ValueError):
                direct.reef_binding(rows)
        with self.assertRaises(ValueError):
            direct.reef_binding(rows[:-1])

    def test_reef_approval_check_stops_before_the_provider_job(self):
        direct = rs.load("direct_reef_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        operation = direct.REEF_CHECK
        plan = "b" * 64
        args = [operation, SHA, "review-reef", plan]
        self.assertEqual(direct.parse_request(args), (SHA, "review-reef", None))
        with self.assertRaises(ValueError):
            direct.parse_request([operation, SHA, "review-reef", "latest"])

        approval = mock.Mock(argv=args, sha=SHA, journal="review-reef", shelf=Path("/shelf"), session="session")
        approval.admitted_session.return_value = approval.session
        approval.trusted.return_value.read_bytes.return_value = b'{"repo":"arcforgelabs/platform"}'
        installed = approval.role.installed_source.return_value
        request = mock.Mock(BOX=REEF_BOX, ApprovalExpired=TimeoutError, StaffSignInRefused=PermissionError)
        source = mock.Mock()
        address = mock.Mock()
        imports = {"reef_native_session": mock.Mock(), "reef_native_approval": request,
                   "reef_github": source, "reef_openbao_address": address}
        approval.load.side_effect = lambda name, _path: imports[name]
        request.approve.return_value = {"expires_at": time.time() + 60, "request_sha256": "c" * 64}
        tempdir = tempfile.TemporaryDirectory
        with tempdir() as fixture:
            snapshot = Path(fixture, "verified")
            for path in ("customers", "tofu/customers", "tofu/modules"):
                (snapshot / path).mkdir(parents=True)
            installed.snapshot.return_value = snapshot
            output = io.StringIO()
            with (mock.patch.object(direct.tempfile, "TemporaryDirectory", side_effect=lambda **_: tempdir(dir=fixture)),
                  mock.patch.object(direct.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="{}")) as run,
                  mock.patch("builtins.open", mock.mock_open()), mock.patch("sys.stdout", output)):
                self.assertEqual(direct.reef_support(approval, Path("/shelf/sbin/platform-role-direct")), 0)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ["/shelf/sbin/platform-tofu", "plan", "tofu/customers",
                                                "--reef-support-verify", plan])
        self.assertEqual(request.approve.call_args.kwargs, {"operation": operation})
        installed.checkout.assert_not_called()
        self.assertEqual(json.loads(output.getvalue()), {
            "operation": operation, "box": REEF_BOX, "source": SHA, "journal": "review-reef", "plan_sha256": plan,
            "result": "checked", "applied": False, "spent_wrap_refused": True, "request_sha256": "c" * 64,
        })

    def test_archive_reconciliation_closes_only_its_own_uncertain_receipt(self):
        direct = rs.load("direct_archive_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        approval = direct.Approval(None, None, Path("/shelf"), ["archive-migrate-reconcile", SHA, "review-archive"])
        start = {"event": "start", "source": SHA, "target": "arcforge-console-orders",
                 "operation": "archive-migrate", "job": "archive-attempt", "journal": "review-archive"}
        journal = mock.Mock()
        with (mock.patch.object(approval, "journal_owner", return_value=journal),
              mock.patch.object(approval, "load"),
              mock.patch.object(approval, "admitted_session", return_value=approval.session)):
            journal.journal_entries.return_value = [start]
            attempt = approval.migration_reconciliation()
            with self.assertRaisesRegex(ValueError, "still uncertain"):
                approval.finish_migration_reconciliation(attempt, 1)
            journal.journal_append.assert_not_called()
            approval.finish_migration_reconciliation(attempt, 4)
            account, receipt = journal.journal_append.call_args.args
            self.assertEqual((account, receipt["job"], receipt["result"]),
                             ("samuel-direct-console", "archive-attempt", "reconciled-pending"))
            journal.journal_entries.return_value = [start, receipt]
            with self.assertRaisesRegex(ValueError, "latest unresolved"):
                approval.migration_reconciliation()

    def test_archive_stop_status_is_for_one_request_and_never_prints_log_text(self):
        direct = rs.load("direct_archive_stop", os.path.join(HERE, "..", "files", "platform-role-direct"))
        archive = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
        journal = f"archive-{archive}"
        approval = direct.Approval(None, None, Path("/shelf"), ["status", journal])
        marker = f"platform-order-runner: archive {archive} stopped: "
        native = mock.Mock()
        native.root_file.return_value = Path("/usr/bin/journalctl")
        records = mock.Mock()
        records.journal_entries.return_value = []
        with (mock.patch.object(approval, "load", return_value=native),
              mock.patch.object(approval, "journal_owner", return_value=records),
              mock.patch.object(direct, "require_tailnet"),
              mock.patch.object(direct.subprocess, "run") as run):
            for reason, expected in (
                    ("the standing minter could not preview a replacement backup key", "backup-minter-preview-failed"),
                    ("Keycloak request failed; nothing deployed", "owner-lookup-unavailable"),
                    ("the archive request must come from an account Owner", "owner-check-failed"),
                    (f"tofu plan in tofu/customers@box-{TEAM_BOX} exited 2", "provider-plan-failed"),
                    (f"the tofu/customers@box-{TEAM_BOX} plan cannot be read", "provider-plan-unreadable"),
                    ("unsupported code and data pair: private fixture path", "unsupported-customer-file"),
                    ("[capture] platform-customer-gateway archive-capture exited 1", "gateway-archive-capture-failed"),
                    ("[source-plan] fixture log data", "archive-source-plan-failed"),
                    ("[unknown-label] fixture log data", "unclassified-stop"),
                    ("fixture log data", "unclassified-stop")):
                run.return_value = mock.Mock(stdout=json.dumps({"MESSAGE": marker + reason}), stderr="", returncode=0)
                with self.subTest(reason=reason), mock.patch("builtins.print") as output:
                    self.assertEqual(approval.status(), 0)
                    self.assertEqual(json.loads(output.call_args.args[0]),
                                     {"journal": journal, "archive_stop": expected})
                native.native_admission.assert_called_with(["status", journal], direct_role=True)
                command, = run.call_args.args
                self.assertEqual(command[0], "/usr/bin/journalctl")
                self.assertIn("_SYSTEMD_UNIT=platform-archive-runner.service", command)
                self.assertIn("--lines=1", command)
                self.assertIn(f"--grep=^{marker}", command)
            run.return_value = mock.Mock(stdout="", stderr="", returncode=1)
            with mock.patch("builtins.print") as output:
                self.assertEqual(approval.status(), 0)
                self.assertEqual(json.loads(output.call_args.args[0])["archive_stop"], "no-stop-in-last-30-days")
            run.side_effect = FileNotFoundError()
            with mock.patch("builtins.print") as output:
                self.assertEqual(approval.status(), 0)
                self.assertEqual(json.loads(output.call_args.args[0])["archive_stop"], "journal-unavailable")
            run.reset_mock()
            records.journal_entries.return_value = [{"event": "end", "journal": journal, "exit": 0}]
            with mock.patch("builtins.print") as output:
                self.assertEqual(approval.status(), 0)
                self.assertEqual(json.loads(output.call_args.args[0]),
                                 {"journal": journal, "entries": records.journal_entries.return_value})
            run.assert_not_called()

    def test_archive_capture_status_reads_only_the_failed_invocation(self):
        direct = rs.load("direct_archive_capture_stop", os.path.join(HERE, "..", "files", "platform-role-direct"))
        request = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
        invocation = "1" * 32
        stopped = {
            "MESSAGE": f"platform-order-runner: archive {request} stopped: [capture] "
                       "platform-customer-gateway archive-capture exited 1",
            "_SYSTEMD_INVOCATION_ID": invocation,
        }
        native = mock.Mock()
        native.root_file.return_value = Path("/usr/bin/journalctl")
        with mock.patch.object(direct.subprocess, "run") as run:
            for text, expected in (
                ('fatal: [box]: FAILED! => {"msg": "save and verify the separate worktree filesystem", '
                 '"detail": "private fixture data"}\n'
                 'fatal: [box]: FAILED! => {"msg": "openclaw backup create exited 2"}',
                 "archive-worktree-backup-required"),
                ('fatal: [box]: UNREACHABLE! => {"msg": "Permission denied (publickey)"}',
                 "archive-host-ssh-refused"),
                ('fatal: [box]: FAILED! => {"assertion": "roboforge_instance.stdout == roboforge_server_id"}',
                 "archive-host-identity-mismatch"),
                ('fatal: [box]: FAILED! => {"msg": "the Gateway did not stop", '
                 '"stderr": "fixture text\u2028save and verify the separate worktree filesystem"}',
                 "archive-service-stop-failed"),
                ("fatal: [box]: FAILED! with a new reason\n"
                 "TASK [openclaw-gateway : Install the archive recovery checker] *****\n"
                 "fatal: [box]: FAILED! openclaw backup create exited 2",
                 "archive-checker-install-failed"),
                ("fatal: [box]: FAILED! with a new summary\n"
                 "TASK [openclaw-gateway : Stop the Archive job after capture or recheck fails] *****\n"
                 "TASK [openclaw-gateway : Resume the Gateway after the disk is writable] *****\n"
                 'fatal: [box]: FAILED! => {"msg": "the archive filesystem could not be synced"}\n'
                 "TASK [openclaw-gateway : Return the worktree filesystem and its boot mount to their original mode] *****\n"
                 'fatal: [box]: FAILED! => {"msg": "the worktree archive contains an unsupported entry"}\n'
                 "TASK [openclaw-gateway : Require the verified archive receipt] *****",
                 "archive-worktree-payload-invalid"),
                ("fatal: [box]: FAILED! with a new error\n"
                 "TASK [openclaw-gateway : Resume the Gateway after the disk is writable] *****\n"
                 'fatal: [box]: FAILED! => {"msg": "the backup omits or changes stopped Knowledge or Lossless data"}',
                 "archive-service-resume-failed"),
                ('fatal: [box]: FAILED! => {"msg": "the archive filesystem could not be synced"}\n'
                 "TASK [openclaw-gateway : Return the worktree filesystem and its boot mount to their original mode] *****\n"
                 'fatal: [box]: FAILED! => {"msg": "the worktree archive could not be read"}',
                 "archive-worktree-thaw-failed"),
                ("[ERROR]: Task failed: Action failed: Archive stopped in Require the verified archive receipt. "
                 "a required recovery file or directory is missing\n"
                 "TASK [openclaw-gateway : Stop the Archive job after capture or recheck fails] *****\n"
                 "[ERROR]: Task failed: Action failed: a required recovery file or directory is missing\n"
                 "TASK [openclaw-gateway : Require the verified archive receipt] *****",
                 "archive-recovery-file-missing"),
                ("[ERROR]: Task failed: Finalization of task args for 'ansible.builtin.assert' failed: "
                 "Error while resolving value for 'fail_msg': The filter plugin 'ansible.builtin.from_json' "
                 "failed: Expecting value: line 1 column 1 (char 0)\n"
                 "TASK [openclaw-gateway : Require the verified archive receipt] *****",
                 "archive-receipt-output-invalid"),
                ("[ERROR]: Task failed: Error while resolving value for 'fail_msg': 'receipt' is undefined\n"
                 "TASK [openclaw-gateway : Require the verified archive receipt] *****",
                 "archive-receipt-rejected"),
                ("[ERROR]: Task failed: Action failed: Lossless has an unsafe SQLite sidecar\n"
                 "TASK [openclaw-gateway : Require the verified archive receipt] *****",
                 "archive-knowledge-lossless-invalid"),
                ("[ERROR]: Task failed: Action failed: the recovery payload contains an unsupported file type\n"
                 "TASK [openclaw-gateway : Require the verified archive receipt] *****",
                 "archive-recovery-file-type-unsupported"),
                ("[ERROR]: Task failed: Action failed: a durable SQLite database could not be compared\n"
                 "TASK [openclaw-gateway : Require the verified archive receipt] *****",
                 "archive-recovery-sqlite-compare-failed"),
                ("[ERROR]: Task failed: Action failed: the restore has 2 manifests, not 1\n"
                 "TASK [openclaw-gateway : Require the verified archive receipt] *****",
                 "archive-recovery-manifest-invalid"),
            ):
                with self.subTest(expected=expected):
                    run.reset_mock()
                    run.side_effect = [
                        mock.Mock(stdout=json.dumps(stopped), returncode=0),
                        mock.Mock(stdout=text, returncode=0),
                    ]
                    self.assertEqual(direct.archive_stop_status(native, request), expected)
                    first, lookup = [call.args[0] for call in run.call_args_list]
                    self.assertIn("--output-fields=MESSAGE,_SYSTEMD_INVOCATION_ID", first)
                    self.assertIn(f"_SYSTEMD_INVOCATION_ID={invocation}", lookup)
                    self.assertIn("_SYSTEMD_UNIT=platform-archive-runner.service", lookup)
                    self.assertIn("--lines=40", lookup)
                    self.assertIn("--reverse", lookup)
            run.reset_mock(side_effect=True)
            stopped["_SYSTEMD_INVOCATION_ID"] = "unsafe invocation"
            run.return_value = mock.Mock(stdout=json.dumps(stopped), returncode=0)
            self.assertEqual(direct.archive_stop_status(native, request), "gateway-archive-capture-failed")
            run.assert_called_once()

    def test_attended_request_journals_one_consumption_and_refuses_replay(self):
        direct = rs.load("direct_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        records = []
        native = mock.Mock()
        native.native_admission.return_value = {"local": ("100.64.0.1", 2222), "remote": ("100.64.0.2", 3000)}
        def probe(argv):
            if argv[0] == "/usr/bin/tailscale":
                return mock.Mock(stdout='{"Node":{"Addresses":["100.64.0.2/32"],"Tags":["tag:workstation"],"StableID":"fixture"}}')
            return mock.Mock(stdout='[{"dev": "tailscale0"}]')

        native.native_probe.side_effect = probe
        native.root_file.side_effect = Path
        journals = mock.Mock()
        journals.journal_entries.side_effect = lambda _, strict: list(records)
        journals.journal_append.side_effect = lambda account, entry, durable: records.append(entry) if durable else self.fail()
        staff = mock.Mock()
        staff.login.return_value = {"approval_id": "synthetic-id", "staff_subject": "synthetic-subject",
                                   "proof_sha256": "a" * 64, "deadline": float("inf")}
        address = mock.Mock()
        address.openbao_addr.return_value = "https://synthetic.example"
        role = mock.Mock()
        role.load.side_effect = lambda name, _: {"direct_native": native, "direct_journal": journals,
                                                "direct_staff": staff, "direct_address": address}[name]
        trusted = mock.Mock()
        trusted.return_value.read_text.return_value = "prod-forge-gateway\n"
        trusted.side_effect = lambda path: trusted.return_value if path == direct.SWITCH else Path(path)
        argv = [SHA, "test-workstation"]
        github = mock.Mock(return_value={"status": "ahead"})

        def prepared(args):
            approval = direct.Approval(role, trusted, Path("/shelf"), args)
            approval.prepare()
            approval.qualify(github, "arcforgelabs/platform", "synthetic")
            return approval

        with mock.patch.object(direct, "private_journal"), mock.patch.object(Path, "resolve", return_value=Path("/usr/bin/ip")), \
                mock.patch("builtins.open", mock.mock_open()):
            approval = prepared(argv)
            approval.authorize("prod-forge-gateway", SHA)
            self.assertEqual([record["event"] for record in records], ["start"])
            self.assertEqual(records[0]["command"], "role-run " + SHA)
            approval.finish(1)
            with self.assertRaisesRegex(ValueError, "reconciliation"):
                prepared([SHA, "test-other"])
            recovery_sha = "b" * 40
            recovery_argv = ["recover", recovery_sha, "test-workstation", "test-recovery"]
            github.return_value = {"status": "identical"}
            with self.assertRaisesRegex(ValueError, "strictly newer"):
                prepared(recovery_argv)
            github.return_value = {"status": "ahead"}
            with self.assertRaisesRegex(ValueError, "latest unresolved"):
                prepared(["recover", recovery_sha, "test-other", "test-recovery"])
            recovery = prepared(recovery_argv)
            self.assertEqual(github.call_args.args[1], f"/repos/arcforgelabs/platform/compare/{SHA}...{recovery_sha}?per_page=1")
            staff.login.return_value.update(approval_id="synthetic-recovery", proof_sha256="b" * 64, deadline=0)
            with self.assertRaisesRegex(ValueError, "expired"):
                recovery.authorize("prod-forge-gateway", recovery_sha)
            self.assertEqual(len(records), 1)
            staff.login.return_value["deadline"] = float("inf")
            recovery.authorize("prod-forge-gateway", recovery_sha)
            recovery.finish(0)
            self.assertEqual([record["event"] for record in records], ["start", "start", "end"])
            self.assertEqual(records[-1]["recovery_of"], "test-workstation")
            role.installed_status.return_value = {"activation": "verified", "installed_floor": recovery_sha}
            with mock.patch("sys.stdout", new=io.StringIO()) as output:
                status = direct.Approval(role, trusted, Path("/shelf"), ["status", "test-recovery"])
                self.assertEqual(status.status(), 0)
            reported = json.loads(output.getvalue())
            role.installed_status.assert_called_once_with(recovery_sha)
            self.assertEqual(reported["installation"], role.installed_status.return_value)
            self.assertNotIn("staff_subject", reported["entries"][0])
            with self.assertRaisesRegex(ValueError, "already used"):
                prepared(argv)
            staff.login.return_value["approval_id"] = "synthetic-new-bao-id"
            with self.assertRaisesRegex(ValueError, "receipt already consumed"):
                prepared([recovery_sha, "test-another"]).authorize("prod-forge-gateway", recovery_sha)
            self.assertEqual(staff.login.call_count, 4)
            self.assertTrue(staff.login.call_args.kwargs["gateway_role"])
            receipt = dict(staff.login.return_value, approval_id="synthetic-check", proof_sha256="c" * 64)
            def deliver_approval(deliver, **kwargs):
                self.assertTrue(kwargs["gateway_role"])
                deliver("https://synthetic.example/approve")
                return receipt

            staff.login.side_effect = deliver_approval
            check = prepared(["check", recovery_sha, "test-check"])
            check.authorize("prod-forge-gateway", recovery_sha)
            check.rehearsal_finished = True
            check.finish(1)
            self.assertEqual(records[-2]["command"], "role-check " + recovery_sha)
            self.assertEqual(records[-1]["operation"], "check")
            self.assertEqual(records[-1]["result"], "rehearsal-failed")
            self.assertIn("Rehearse gateway role", "".join(
                call.args[0] for call in open().write.call_args_list if call.args
            ))
            with self.assertRaisesRegex(ValueError, "receipt already consumed"):
                prepared(["grafana-key-dates", recovery_sha, "test-grafana"]).authorize("prod-forge-gateway", recovery_sha)
            receipt.update(approval_id="synthetic-grafana", proof_sha256="e" * 64)
            grafana = prepared(["grafana-key-dates", recovery_sha, "test-grafana"])
            grafana.authorize("prod-forge-gateway", recovery_sha)
            self.assertEqual(records[-1]["event"], "start")
            self.assertEqual(records[-1]["command"], "2117 grafana-key-dates " + recovery_sha)
            self.assertEqual(records[-1]["operation"], "grafana-key-dates")
            with self.assertRaisesRegex(ValueError, "already used"):
                prepared(["grafana-key-dates", recovery_sha, "test-grafana"])
            with self.assertRaisesRegex(ValueError, "receipt already consumed"):
                prepared(["grafana-key-dates", recovery_sha, "test-grafana-retry"]).authorize(
                    "prod-forge-gateway", recovery_sha)
            with self.assertRaisesRegex(ValueError, "latest unresolved"):
                prepared(["recover", recovery_sha, "test-grafana", "test-role-recovery"])
            self.assertIn("Approve Grafana paging for expired keys", "".join(
                call.args[0] for call in open().write.call_args_list if call.args
            ))
            receipt.update(approval_id="synthetic-tools", proof_sha256="d" * 64)
            tools = prepared(["tools", recovery_sha, "test-tools"])
            tools.authorize("prod-forge-gateway", recovery_sha)
            tools.finish(1)
            self.assertEqual(records[-1]["event"], "start")
            with self.assertRaisesRegex(ValueError, "reconciliation"):
                prepared(["check", recovery_sha, "test-after-tools"])
            with self.assertRaisesRegex(ValueError, "prior direct job needs reconciliation"):
                prepared(["grafana-key-dates", recovery_sha, "test-grafana-after-tools"])

    def test_attended_tailnet_path_rejects_other_source_or_interface(self):
        direct = rs.load("direct_net_fixture", os.path.join(HERE, "..", "files", "platform-role-direct"))
        native = mock.Mock()
        native.native_probe.return_value.stdout = '[{"dev": "eth0"}]'
        with mock.patch.object(Path, "resolve", return_value=Path("/usr/bin/ip")):
            with self.assertRaisesRegex(ValueError, "outside the tailnet"):
                direct.require_tailnet(native, {"local": ("100.64.0.1", 2222), "remote": ("192.0.2.5", 3000)})
            native.native_probe.assert_not_called()
            with self.assertRaisesRegex(ValueError, "enrolled network path"):
                direct.require_tailnet(native, {"local": ("100.64.0.1", 2222), "remote": ("100.64.0.2", 3000)})
            native.native_probe.side_effect = [
                mock.Mock(stdout='[{"dev": "tailscale0"}]'),
                mock.Mock(stdout='{"Node":{"Addresses":["100.64.0.2/32"],"Tags":["tag:maintenance"],"StableID":"fixture"}}'),
            ]
            with self.assertRaisesRegex(ValueError, "enrolled workstations"):
                direct.require_tailnet(native, {"local": ("100.64.0.1", 2222), "remote": ("100.64.0.2", 3000)})

    def test_attended_journal_preserves_previous_receipts_if_publication_fails(self):
        journals = rs.load("attended_journal_fixture", os.path.join(HERE, "..", "files", "platform-operator-command"))
        with tempfile.TemporaryDirectory() as work, mock.patch.object(journals, "JOURNAL", Path(work)):
            account = "samuel-direct"
            path = journals.journal_file(account)
            path.parent.mkdir(mode=0o700)
            journals.journal_append(account, {"event": "start"}, durable=True)
            with mock.patch.object(os, "replace", side_effect=OSError("interrupted before publication")):
                with self.assertRaises(OSError):
                    journals.journal_append(account, {"event": "end"}, durable=True)
            self.assertEqual(list(path.parent.iterdir()), [path])
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual([row["event"] for row in journals.journal_entries(account, strict=True)], ["start"])
            journals.journal_append(account, {"event": "end"}, durable=True)
            self.assertEqual([row["event"] for row in journals.journal_entries(account, strict=True)], ["start", "end"])

    def test_a_release_tag_resolves_to_its_annotated_commit_on_main_or_its_train(self):
        TAGSHA, C = "c" * 40, "d" * 40
        def github_for(names, kind="tag", target="commit", main="ahead", train="ahead"):
            calls = []
            def github(method, path, token):
                calls.append(path)
                if path.endswith("/git/matching-refs/tags/v"):
                    return [{"ref": "refs/tags/" + n} for n in names]
                if "/git/ref/tags/" in path:
                    return {"object": {"type": kind, "sha": TAGSHA}}
                if path.endswith("/git/tags/" + TAGSHA):
                    return {"object": {"type": target, "sha": C}}
                if path.endswith("...main?per_page=1"):
                    return {"status": main}
                if "/compare/main...release/" in path:
                    return {"ahead_by": 0, "commits": []}  # a train with no fix yet
                return {"status": train}
            return github, calls
        names = ["v2026.11.1-beta.1", "v2026.11.1", "v2026.11.2-beta.1", "v2026.11.2-beta.10",
                 "v2026.11.2-beta.2", "v2026.9.3", "v2026.11.1-rc.1", "accounts-theme-v0.4.0"]
        with mock.patch("sys.stderr", new_callable=io.StringIO), mock.patch.object(rs, "ci_gate_passed", lambda repo, sha: None):
            github, calls = github_for(names)
            self.assertEqual(rs.resolve(github, "o/r", "t", "beta"), C)
            self.assertIn("/repos/o/r/git/ref/tags/v2026.11.2-beta.10", calls)
            github, calls = github_for(names)
            self.assertEqual(rs.resolve(github, "o/r", "t", "stable"), C)
            self.assertIn("/repos/o/r/git/ref/tags/v2026.11.1", calls)
            github, calls = github_for(["v2026.11.1-beta.3", "v2026.11.1"])
            rs.resolve(github, "o/r", "t", "beta")  # stable sorts after its own betas
            self.assertIn("/repos/o/r/git/ref/tags/v2026.11.1", calls)
            github, calls = github_for(names, main="diverged")
            self.assertEqual(rs.resolve(github, "o/r", "t", "v2026.11.1"), C)  # a fix on its train's branch
            self.assertEqual(calls[-2:], ["/repos/o/r/compare/" + C + "...release/2026.11.1?per_page=1",
                                          "/repos/o/r/compare/main...release/2026.11.1?per_page=100"])
            for github, why in ((github_for(["v2026.11.1-beta.1"])[0], "stable channel has no release tag"),
                                (github_for([], kind="commit")[0], "not an annotated tag"),
                                (github_for([], target="tree")[0], "does not name a commit"),
                                (github_for([], main="diverged", train="behind")[0], "neither main nor release/2026.11.1")):
                with self.subTest(why=why), self.assertRaisesRegex(rs.Refused, why):
                    rs.resolve(github, "o/r", "t", "stable" if "channel" in why else "v2026.11.1")

    def test_a_commit_on_a_release_branch_of_clean_picks_resolves_as_one_on_main(self):
        PICK, ORIG, BASE = "e" * 40, "c" * 40, "f" * 40
        patch = "@@ -10,2 +10,3 @@ def x():\n+    gate()\n"
        def github_for(branches, on, messages=None, pick_patch=None, orig_on_main=True, ahead_by=None,
                       orig_after_base="ahead", renamed_from=None):
            messages = [f"fix: a\n\n(cherry picked from commit {ORIG})"] if messages is None else messages
            calls = []
            def github(method, path, token):
                calls.append(path)
                if path.endswith("/git/matching-refs/heads/release/"):
                    return [{"ref": "refs/heads/" + b} for b in branches]
                if "/compare/main...release/" in path:
                    return {"ahead_by": len(messages) if ahead_by is None else ahead_by, "merge_base_commit": {"sha": BASE},
                            "commits": [{"sha": PICK, "commit": {"message": m}} for m in messages]}
                if path.endswith(f"/compare/{BASE}...{ORIG}?per_page=1"):
                    return {"status": orig_after_base}
                if path.endswith("/commits/" + PICK):
                    moved = {"previous_filename": renamed_from} if renamed_from else {}
                    return {"files": [{"filename": "f", "status": "modified", **moved,
                                       "patch": pick_patch or patch.replace("-10,2 +10,3", "-40,2 +41,3")}]}
                if path.endswith("/commits/" + ORIG):
                    return {"files": [{"filename": "f", "status": "modified", "patch": patch}]}
                if path.endswith(f"/compare/{ORIG}...main?per_page=1"):
                    return {"status": "ahead" if orig_on_main else "diverged"}
                return {"status": "ahead" if any(path.endswith("..." + b + "?per_page=1") for b in on) else "diverged"}
            return github, calls
        gates = []
        with mock.patch.object(rs, "ci_gate_passed", lambda repo, sha: gates.append(sha)):
            github, calls = github_for(["release/2026.11.4", "release/2026.12.1"], ["release/2026.12.1"])
            self.assertEqual(rs.resolve(github, "o/r", "t", SHA), SHA)
            self.assertEqual(gates, [SHA])  # one CI run on the commit itself
            github, calls = github_for(["release/2026.11.4"], ["main"])
            self.assertEqual(rs.resolve(github, "o/r", "t", SHA), SHA)
            self.assertEqual(len(calls), 1)  # on main: no branch list
            with self.assertRaisesRegex(rs.Refused, "neither main "):
                rs.resolve(github_for(["release/2026.12.1"], ["release/2026.12.1"])[0], "o/r", "t", SHA, trains=False)
            on = (["release/2026.12.1"], ["release/2026.12.1"])
            for why, github in (
                    ("new code pushed to the branch", github_for(*on, messages=["feat: not on main"])[0]),
                    ("a pick of a commit not on main", github_for(*on, orig_on_main=False)[0]),
                    ("a pick that had to change", github_for(*on, pick_patch="@@ -1 +1,2 @@\n+    gate()\n+    skip()\n")[0]),
                    ("not every commit listed", github_for(*on, ahead_by=101)[0]),
                    ("a replay of an older main commit", github_for(*on, orig_after_base="behind")[0]),
                    ("a pick of what the base already has", github_for(*on, orig_after_base="identical")[0]),
                    ("a pick that renames another file", github_for(*on, renamed_from="g")[0])):
                with self.subTest(why=why), self.assertRaisesRegex(rs.Refused, "release/2026.12.1: "):
                    rs.resolve(github, "o/r", "t", SHA)
        for branches, on in ((["release/2026.11.4"], []), (["release/x", "feature"], ["release/x", "feature"]), ([], [])):
            with self.subTest(branches=branches), self.assertRaisesRegex(rs.Refused, "neither main nor a release branch"):
                rs.resolve(github_for(branches, on)[0], "o/r", "t", SHA)

    def test_a_release_commit_needs_its_own_passed_ci_gate(self):
        def runs(*found):
            return lambda method, path, token: {"check_runs": list(found)}
        ok = {"app": {"slug": "github-actions"}, "status": "completed", "conclusion": "success"}
        rs.ci_gate_passed("o/r", SHA, "t", runs(ok))
        for why, found in (("none yet", ()), ("still running", ({**ok, "status": "in_progress", "conclusion": None},)),
                           ("failed", ({**ok, "conclusion": "failure"},)),
                           ("another App's run", ({**ok, "app": {"slug": "other"}},)),
                           ("one of two failed", (ok, {**ok, "conclusion": "cancelled"}))):
            with self.subTest(why=why), self.assertRaisesRegex(rs.Refused, "ci-gate has not passed"):
                rs.ci_gate_passed("o/r", SHA, "t", runs(*found))

    def test_a_run_can_leave_a_release_branch_for_a_commit_that_holds_its_picks(self):
        path = os.path.join(self.dest, "installed")
        last, fix, other, pick = "b" * 40, "e" * 40, "f" * 40, "a" * 40
        rs.record(last, path)
        patch = "@@ -10,2 +10,3 @@ def x():\n+    gate()\n"
        def github_for(messages, has=(fix,), ahead_by=None, pick_patch=None):
            def github(method, url, token):
                if url.endswith(f"/compare/{last}...{SHA}?per_page=1"):
                    return {"status": "diverged"}
                if url.endswith(f"/compare/{SHA}...{last}?per_page=100"):
                    return {"status": "ahead", "ahead_by": len(messages) if ahead_by is None else ahead_by,
                            "commits": [{"sha": pick, "commit": {"message": m}} for m in messages]}
                if url.endswith("/commits/" + pick):
                    return {"files": [{"filename": "f", "status": "modified",
                                       "patch": pick_patch or patch.replace("-10,2 +10,3", "-40,2 +41,3")}]}
                if "/commits/" in url:
                    return {"files": [{"filename": "f", "status": "modified", "patch": patch}]}
                picked = url.split("/compare/")[1].split("...")[0]
                return {"status": "ahead" if picked in has else "diverged"}
            return github
        older = lambda github: rs.not_older(github, "o/r", "t", SHA, path, path, self.dest)
        older(github_for([f"fix: a\n\n(cherry picked from commit {fix})"]))  # the same change at other lines
        for why, github in (("not a pick", github_for(["fix: a hand edit on the branch"])),
                            ("pick of a commit the new one lacks", github_for([f"fix\n\n(cherry picked from commit {other})"])),
                            ("one of two is not a pick", github_for([f"fix\n\n(cherry picked from commit {fix})", "feat: new"])),
                            ("more commits than listed", github_for([f"fix\n\n(cherry picked from commit {fix})"], ahead_by=101)),
                            ("a pick that had to change", github_for([f"fix\n\n(cherry picked from commit {fix})"],
                                                                      pick_patch="@@ -1 +1,2 @@\n+    gate()\n+    skip()\n")),
                            ("no commits", github_for([]))):
            with self.subTest(why=why), self.assertRaisesRegex(rs.Refused, "never goes back"):
                older(github)

    def test_a_role_run_never_goes_back_to_an_older_commit(self):
        path = os.path.join(self.dest, "installed")
        ref, shelves = os.path.join(self.dest, "box-users-sync.ref"), os.path.join(self.dest, "releases")
        calls = []
        def github(status):
            return lambda method, url, token: calls.append(url) or {"status": status}
        older = lambda status: rs.not_older(github(status), "o/r", "t", SHA, path, ref, shelves)
        older("behind")  # a new box: no record, no pin, no shelf
        os.mkdir(shelves)
        os.mkdir(os.path.join(shelves, "c" * 40))
        with self.assertRaisesRegex(rs.Refused, "a person must check"):
            older("ahead")  # tools but no record: never fail open
        with open(ref, "w") as f:
            f.write("\n")  # the role's empty pin counts as none
        os.chmod(ref, 0o644)  # as the role writes it, whatever the test's umask
        with self.assertRaisesRegex(rs.Refused, "a person must check"):
            older("ahead")
        with open(ref, "w") as f:
            f.write("d" * 40 + "\n")  # before this tool's first run: the role's own pin
        os.chmod(ref, 0o644)
        with self.assertRaisesRegex(rs.Refused, "never goes back"):
            older("behind")
        older("ahead")
        self.assertEqual(calls[-1], "/repos/o/r/compare/" + "d" * 40 + "..." + SHA + "?per_page=1")
        calls.clear()
        rs.record("b" * 40, path)
        self.assertEqual(open(path).read(), "b" * 40 + "\n")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        rs.not_older(github("behind"), "o/r", "t", "b" * 40, path, ref, shelves)  # the same commit again; the record wins
        self.assertEqual(calls, [])
        rs.not_older(github("ahead"), "o/r", "t", SHA, path, ref, shelves)
        self.assertEqual(calls, ["/repos/o/r/compare/" + "b" * 40 + "..." + SHA + "?per_page=1"])
        for status in ("behind", "diverged", "identical", None):
            with self.subTest(status=status), self.assertRaisesRegex(rs.Refused, "never goes back"):
                rs.not_older(github(status), "o/r", "t", SHA, path, ref, shelves)
        os.chmod(path, 0o666)
        with self.assertRaisesRegex(rs.Refused, "root-only"):
            rs.not_older(github("ahead"), "o/r", "t", SHA, path, ref, shelves)
        os.chmod(path, 0o600)
        with open(path, "w") as f:
            f.write("main\n")
        with self.assertRaisesRegex(rs.Refused, "does not hold a commit"):
            rs.not_older(github("ahead"), "o/r", "t", SHA, path, ref, shelves)
        os.remove(path)
        os.symlink(os.path.join(self.dest, "elsewhere"), path)
        with self.assertRaises(OSError):
            rs.not_older(github("ahead"), "o/r", "t", SHA, path, ref, shelves)

    def test_safe_preflight_failure_does_not_spend_any_role_wire(self):
        for args in ([SHA], ["tools", SHA], ["check", SHA]):
            with self.subTest(args=args), mock.patch.object(rs.os, "geteuid", return_value=0),                     mock.patch.object(rs, "require_owner_go") as claim,                     mock.patch.object(rs, "host_lock", side_effect=rs.Refused("busy")),                     mock.patch.object(rs, "load") as load:
                self.assertEqual(rs.main(args), 1)
                claim.assert_not_called()
                load.assert_not_called()

    def test_preparation_finishes_before_exact_claim_and_candidate_execution(self):
        import json
        for failure in ("target", "resolve", "floor", "unpack", "layout", "claim", None):
            events = []
            target = os.path.join(self.dest, "target")
            config = os.path.join(self.dest, "config")
            with open(target, "w") as f: f.write("!bad" if failure == "target" else "gw")
            with open(config, "w") as f: json.dump({"repo": "o/r"}, f)
            def step(name):
                def run(*a, **k):
                    events.append(name)
                    if name == failure: raise rs.Refused("fixture")
                    return SHA if name == "resolve" else 0
                return run
            with mock.patch.multiple(rs, TARGET=target, CONFIG=config, WORK=self.dest),                     mock.patch.object(rs.os, "geteuid", return_value=0),                     mock.patch.object(rs, "host_lock", side_effect=step("lock")),                     mock.patch.object(rs, "require_owner_go", side_effect=step("claim")),                     mock.patch.object(rs, "resolve", side_effect=step("resolve")),                     mock.patch.object(rs, "not_older", side_effect=step("floor")),                     mock.patch.object(rs, "unpack", side_effect=step("unpack")), mock.patch.object(rs, "validate_role_source", side_effect=step("layout")),                     mock.patch.object(rs, "check_only", side_effect=step("candidate")),                     mock.patch.object(rs, "load") as load:
                load.return_value.tarball.return_value.__enter__.return_value = io.BytesIO()
                self.assertEqual(rs.main(["check", SHA]), int(failure is not None))
            if failure in ("target", "resolve", "floor", "unpack", "layout"):
                self.assertNotIn("claim", events)
            if failure:
                self.assertNotIn("candidate", events)
            else:
                self.assertLess(events.index("unpack"), events.index("claim"))
                self.assertEqual(events[-2:], ["claim", "candidate"])

    def test_status_never_fetches_claims_or_runs_candidate_and_sanitizes_values(self):
        import json
        output = io.StringIO()
        with mock.patch.object(rs.os, "geteuid", return_value=0),                 mock.patch.object(rs, "diagnostic_file", return_value=b"private provider failure"),                 mock.patch.object(rs, "installed_source") as approved,                 mock.patch.object(rs, "require_owner_go") as claim,                 mock.patch.object(rs, "host_lock") as lock,                 mock.patch.object(rs, "load") as load, mock.patch("sys.stdout", output):
            approved.return_value.snapshot.side_effect = FileNotFoundError("private path")
            self.assertEqual(rs.main(["status", SHA]), 0)
            claim.assert_not_called(); load.assert_not_called(); lock.assert_not_called()
        body = json.loads(output.getvalue())
        self.assertEqual(body["activation"], "missing")
        self.assertEqual(body["installed_floor"], "invalid")
        self.assertNotIn("private", output.getvalue())

    def test_status_never_imports_an_untrusted_or_missing_source_owner(self):
        import json
        for failure in (ValueError("private custody failure"),
                        FileNotFoundError("private missing helper")):
            output = io.StringIO()
            def observed(path, limit=65536):
                if path == f"{rs.LIBEXEC}/platform-approved-source":
                    raise failure
                return SHA.encode()
            with self.subTest(failure=type(failure).__name__), \
                    mock.patch.object(rs, "diagnostic_file", side_effect=observed), \
                    mock.patch.object(rs, "installed_source") as approved, \
                    mock.patch("sys.stdout", output):
                self.assertEqual(rs.source_status(SHA), 0)
                approved.assert_not_called()
            body = json.loads(output.getvalue())
            self.assertEqual(body["activation"], "unavailable")
            self.assertNotEqual(body["dependencies"]["source-owner"], "present")
            self.assertNotIn("private", output.getvalue())

    def test_status_broken_installed_reader_is_sanitized_unavailable(self):
        import json
        for error in (AttributeError("private helper"), ImportError("private dependency"),
                      SyntaxError("private bytes"), ValueError("private receipt")):
            output = io.StringIO()
            with self.subTest(error=type(error).__name__), \
                    mock.patch.object(rs, "diagnostic_file", return_value=SHA.encode()), \
                    mock.patch.object(rs, "installed_source", side_effect=error), \
                    mock.patch("sys.stdout", output):
                self.assertEqual(rs.source_status(SHA), 0)
            self.assertEqual(json.loads(output.getvalue())["activation"], "unavailable")
            self.assertNotIn("private", output.getvalue())

    def test_layout_checks_data_only_and_refuses_special_or_escaped_source(self):
        for relative in ("ansible/ansible.cfg", "ansible/playbooks/gateway-runner.yml",
                         "ansible/inventory/hosts.yml"):
            path = os.path.join(self.dest, relative)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as stream:
                stream.write("not executable; not parsed")
        rs.validate_role_source(self.dest)
        fifo = os.path.join(self.dest, "special")
        os.mkfifo(fifo)
        with self.assertRaises(rs.Refused): rs.validate_role_source(self.dest)
        os.unlink(fifo)
        path = os.path.join(self.dest, "ansible/ansible.cfg")
        os.unlink(path)
        os.symlink("/etc/passwd", path)
        with self.assertRaises(rs.Refused): rs.validate_role_source(self.dest)

    def test_candidate_failure_outcome_stays_unknown(self):
        import json
        output = io.StringIO()
        with mock.patch("sys.stdout", output):
            self.assertEqual(rs.execution_result(7, SHA), 7)
        self.assertEqual(json.loads(output.getvalue())["outcome"], "unknown")

    def test_only_completed_full_role_writes_success_receipt_and_failure_clears_it(self):
        path = os.path.join(self.dest, "success")
        cwd = os.path.join(self.dest, "source", "ansible")
        os.makedirs(cwd)
        approved = mock.Mock()
        with mock.patch.object(rs, "SUCCESS", path), mock.patch.object(rs, "installed_source", return_value=approved):
            for code in (0, 7):
                with open(path, "w") as previous:
                    previous.write("b" * 40 + "\n")
                def run(*a, **k):
                    self.assertFalse(os.path.exists(path), "old success survived into execution")
                    self.assertEqual(k["pass_fds"], (13,))
                    return subprocess.CompletedProcess(a[0], code)
                with mock.patch.object(rs.subprocess, "run", side_effect=run):
                    self.assertEqual(rs.full_role("gw", cwd, {}, SHA, lock_fd=13), code)
                if code == 0:
                    with open(path) as receipt:
                        self.assertEqual(receipt.read(), SHA + "\n")
                else:
                    self.assertFalse(os.path.exists(path))

    def test_failed_verification_never_writes_success(self):
        path = os.path.join(self.dest, "success")
        cwd = os.path.join(self.dest, "source", "ansible")
        os.makedirs(cwd)
        approved = mock.Mock()
        approved.activate.side_effect = ValueError("installed bytes differ")
        with mock.patch.object(rs, "SUCCESS", path), mock.patch.object(rs, "installed_source", return_value=approved), \
                mock.patch.object(rs.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)):
            self.assertEqual(rs.full_role("gw", cwd, {}, SHA), 1)
            self.assertFalse(os.path.exists(path))

    def test_check_observation_does_not_erase_prior_full_role_success(self):
        path = os.path.join(self.dest, "success")
        with open(path, "w") as stream:
            stream.write(SHA + "\n")
        with mock.patch.object(rs, "SUCCESS", path), mock.patch.object(rs, "run_counted", return_value=(7, [])):
            self.assertEqual(rs.check_only("gw", self.dest, {}), 7)
        with open(path) as stream:
            self.assertEqual(stream.read(), SHA + "\n")

    def test_source_substitution_during_install_prevents_activation(self):
        path = os.path.join(self.dest, "success")
        cwd = os.path.join(self.dest, "source", "ansible")
        os.makedirs(cwd)
        approved = mock.Mock()
        def changed(*args, **kwargs):
            with open(os.path.join(self.dest, "source", "substituted"), "w") as stream:
                stream.write("not the downloaded source")
            return subprocess.CompletedProcess([], 0)
        with mock.patch.object(rs, "SUCCESS", path), mock.patch.object(rs, "installed_source", return_value=approved), \
                mock.patch.object(rs.subprocess, "run", side_effect=changed):
            self.assertEqual(rs.full_role("gw", cwd, {}, SHA), 1)
        approved.activate.assert_not_called()
        self.assertFalse(os.path.exists(path))

    def test_root_only(self):
        with mock.patch.object(rs.os, "geteuid", return_value=1000):
            with self.assertRaises(SystemExit):
                rs.main([SHA])


if __name__ == "__main__":
    unittest.main()
