"""Offline identity and ordering fixtures only. No installed service or account."""
from contextlib import ExitStack
import os
from pathlib import Path
from types import SimpleNamespace
import time
import unittest
from unittest.mock import Mock, MagicMock, patch

import stage_launch as launch
import stage_listener as staff
import stage_unit as unit


class Fifth(unittest.TestCase):
    def setUp(self):
        self.ids = {role: (100+i, 200+i) for i, role in enumerate(launch.WORKERS)}
        self.row = {role:300+i for i, role in enumerate(launch.WORKERS)}
        self.window = SimpleNamespace(uid=self.ids["watch"][0], check=lambda a: "f"*64,
                                      end=int(time.time())+900)
        self.row.update(launcher=91, deadline_ns=time.monotonic_ns()+900_000_000_000,
                        pin="f"*64, end=self.window.end)

    def test_no_spawn_on_watchdog_loss(self):
        with patch.object(launch.select, "select", return_value=([18], [], [])), \
                patch.object(launch, "_launch") as start:
            with self.assertRaises(RuntimeError):
                launch._fifth(SimpleNamespace(window=self.window, deadline_ns=self.row["deadline_ns"]),
                              self.ids, 90, 18, "fixture")
            start.assert_not_called()

    def test_membership_required_before_publication(self):
        p = SimpleNamespace(window=self.window, attempt=SimpleNamespace(), watch=Mock(pid=302, uid=101, gid=201),
                            deadline_ns=self.row["deadline_ns"])
        party, control = Mock(pid=304, uid=104, gid=204), MagicMock()
        with patch.object(launch.select, "select", return_value=([], [], [])), \
             patch.object(launch, "_launch", return_value=(party, control)), \
             patch.object(launch.wire, "receive", return_value={"bound": "f"*64}), \
             patch.object(launch.wire, "send") as send, patch.object(os, "open", return_value=11), \
             patch.object(os, "close"), patch.object(launch, "_publish") as publish, \
             patch.object(launch.cutoff, "_peers", side_effect=RuntimeError()) as peers:
            with self.assertRaises(RuntimeError):
                launch._fifth(p, self.ids, 90, 18, "fixture")
            peers.assert_called_once_with(p, 11, linode=party)
            publish.assert_not_called()
            self.assertEqual(send.call_count, 1)
            peers.side_effect = None
            peers.return_value = "f"*64
            with patch("stage_planner_child.start", side_effect=RuntimeError()) as child:
                with self.assertRaises(RuntimeError):
                    launch._fifth(p, self.ids, 90, 18, "fixture")
                publish.assert_not_called()
                self.assertEqual(send.call_count, 2)
                child.side_effect = None
                planner = child.return_value
                self.assertEqual(launch._fifth(p, self.ids, 90, 18, "fixture"), (party, planner))
                publish.assert_called_once_with(p, 90, 18, party, planner)
            self.assertEqual(send.call_args.args[1], {"release":"f"*64, "planner":planner.pid})

    def test_frozen_roster_not_live_process_count(self):
        def read(path):
            if path.name == "cgroup":
                return staff.channel.GROUP
            self.assertEqual(path.name, "status")
            role = launch.WORKERS[int(path.parent.name)-300]
            uid, gid = self.ids[role]
            return "PPid: 91\nUid: " + (str(uid)+" ")*4 + "\nGid: " + (str(gid)+" ")*4

        with ExitStack() as stack, patch.object(staff, "accounts", return_value=self.ids), \
                patch.object(staff, "_party", side_effect=lambda stack, pid, uid, gid: Mock(pid=pid, uid=uid, gid=gid)), \
                patch.object(Path, "read_text", read):
            pins, extra = staff._peers(stack, self.window, None, self.row)
            self.assertEqual(extra.pid, 304)
            self.assertFalse(hasattr(pins, "linode"))
            with self.assertRaises(RuntimeError):
                staff._peers(stack, self.window, None, dict(self.row,linode=self.row["broker"]))

    def test_lock_and_no_surviving_fifth(self):
        group = SimpleNamespace(gr_name="writer-stage-linode", gr_gid=204, gr_mem=[])
        with patch.object(unit.subprocess, "run") as run, patch.object(os, "getgrouplist", return_value=[204]), \
                patch.object(unit.grp, "getgrgid", return_value=group), \
                patch.object(unit.grp, "getgrnam", return_value=group), \
                patch.object(unit.pwd, "getpwuid", return_value=SimpleNamespace(pw_name=group.gr_name)):
            run.return_value.stdout = b"writer-stage-linode L 2026-12-23 0 99999 7 -1\n"
            unit._locked("linode", 104, 204)
            run.return_value.stdout = b"writer-stage-linode P 2026-12-23 0 99999 7 -1\n"
            with self.assertRaises(RuntimeError):
                unit._locked("linode", 104, 204)
        with self.assertRaises(RuntimeError):
            unit._process(b"Uid: 0 104 0 0\n", b"0::/other", set(range(100, 105)), {204})
        with self.assertRaises(RuntimeError):
            unit._process(b"Uid: 0 0 0 0\nGid: 0 0 0 0\nGroups: 204\n", b"0::/other", {104}, {204})

    def test_account_and_group_retirement(self):
        def root_only(name):
            if name == "root":
                return SimpleNamespace(pw_uid=0, gr_gid=0)
            raise KeyError()

        uids = {k: v[0] for k,v in self.ids.items()}
        gids = {k: v[1] for k,v in self.ids.items()}
        with patch.object(unit.pwd, "getpwnam", side_effect=root_only), \
                patch.object(unit.pwd, "getpwuid", side_effect=KeyError), \
                patch.object(unit.grp, "getgrnam", side_effect=root_only), \
                patch.object(unit.grp, "getgrgid", side_effect=KeyError) as group:
            unit._retired(uids, gids)
            group.side_effect = lambda gid: object() if gid == 204 else root_only(gid)
            with self.assertRaises(RuntimeError):
                unit._retired(uids, gids)


if __name__ == "__main__":
    unittest.main()
