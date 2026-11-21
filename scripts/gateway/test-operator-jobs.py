#!/usr/bin/env python3
"""Detached gateway jobs (#1170): start, live read by offset, list. Offline; no SSH or sudo."""
import base64
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


client = load("client", ROOT / "scripts/gateway/operator-client.py")
forced = load("forced", ROOT / "ansible/roles/gateway-runner/files/platform-operator-command")
SHA = "c" * 40


class Selector(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.jobs = Path(folder.name)
        for account in ("arc-operator", "aegis-operator"):
            (self.jobs / account).mkdir(mode=0o700)
            (self.jobs / account).chmod(0o700)
        for patcher in (patch.object(forced, "JOBS", self.jobs), patch.object(forced.sys, "argv", ["selector"])):
            patcher.start()
            self.addCleanup(patcher.stop)
        # Before the folder goes: a detached job (a real double fork) may still be writing.
        self.addCleanup(self.wait_for_jobs)
        self.account("arc-operator")

    def wait_for_jobs(self, seconds=10):
        until = time.monotonic() + seconds
        for job in [job for account in self.jobs.iterdir() for job in account.iterdir() if (job / "command").exists()]:
            while not (job / "exit").exists() and time.monotonic() < until:
                time.sleep(0.02)

    def account(self, name):
        patcher = patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def wire(self, command):
        out = io.StringIO()
        with patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": command}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = forced.main()
        return code, (json.loads(out.getvalue()) if out.getvalue() else None)

    @staticmethod
    def owner(lines, code=0, seen=None):
        """Stands in for sudo: a real child that prints the lines and exits with code."""
        real = subprocess.Popen
        def popen(argv, **kwargs):
            if seen is not None:
                seen.append(argv)
            script = "".join("printf '%s\\n' " + repr(line.rstrip("\n")) + ";" for line in lines) + " exit " + str(code)
            return real(["/bin/sh", "-c", script], **kwargs)
        return popen

    def test_job_outlives_the_caller_and_its_output_reads_live_by_offset(self):
        # Real double fork: the caller returns at once, the job finishes on its own.
        lines = ["waiting: role-run holds gateway-role.lock\n", "got gateway-role.lock\n", "Plan: 0 to add\n"]
        seen = []
        with patch.object(forced.subprocess, "Popen", side_effect=self.owner(lines, seen=seen)):
            code, started = self.wire("job-start tofu-plan-console " + SHA)
        self.assertEqual(code, 0)
        self.assertRegex(started["job"], forced.JOB_ID)
        self.assertEqual(started["command"], "tofu-plan-console " + SHA)
        self.assertEqual(seen, [])  # The owner runs in the detached child, not in the caller.
        directory = self.jobs / "arc-operator" / started["job"]
        for _ in range(200):
            if (directory / "exit").exists():
                break
            time.sleep(0.02)
        code, first = self.wire("job-read " + started["job"] + " 0")
        self.assertEqual((code, first["state"], first["exit"]), (0, "done", 0))
        self.assertEqual(first["text"], "".join(lines))  # The lock lines show, not only stdout.
        code, again = self.wire("job-read " + started["job"] + " " + str(first["next"]))
        self.assertEqual((again["text"], again["more"]), ("", False))
        code, listed = self.wire("job-list")
        self.assertEqual(listed["jobs"][0], {"job": started["job"], "command": "tofu-plan-console " + SHA, "caller": None,
                                             "key_id": None, "serial": None, "state": "done", "exit": 0})

    @staticmethod
    def auth_file(folder, key_id, kind=b"ssh-ed25519-cert-v01@openssh.com", cut=None):
        """What sshd writes with ExposeAuthInfo: the method, the key type and the certificate."""
        def text(value):
            return len(value).to_bytes(4, "big") + value
        blob = text(kind) + text(b"n" * 32) + text(b"k" * 32) + (7).to_bytes(8, "big") + (1).to_bytes(4, "big") + text(key_id) + b"rest"
        path = Path(folder) / "auth"
        path.write_text("publickey " + kind.decode() + " " + base64.b64encode(blob[:cut]).decode() + "\n")
        return str(path)

    def test_job_records_the_caller_label_and_the_certificate_key_id(self):
        key_id = b"vault-cert-prod-arc-haven-0123abcd"
        with tempfile.TemporaryDirectory() as folder, patch.object(forced.subprocess, "Popen", side_effect=self.owner(["ok\n"])), \
                patch.dict(os.environ, {"SSH_USER_AUTH": self.auth_file(folder, key_id)}):
            code, started = self.wire("job-start-as sub-agent.7 tofu-plan-console " + SHA)
        self.assertEqual((code, started["caller"], started["command"]), (0, "sub-agent.7", "tofu-plan-console " + SHA))
        mine = {"caller": "sub-agent.7", "key_id": key_id.decode(), "serial": "7"}
        code, read = self.wire("job-read " + started["job"] + " 0")
        self.assertEqual({name: read[name] for name in mine}, mine)
        code, listed = self.wire("job-list")
        self.assertEqual({name: listed["jobs"][0][name] for name in mine}, mine)
        # The label is the caller's own word; the key id comes only from sshd's file.
        with patch.object(forced.subprocess, "Popen", side_effect=self.owner(["ok\n"])), patch.dict(os.environ, {"SSH_USER_AUTH": "/nonexistent"}):
            code, plain = self.wire("job-start tofu-plan-console " + SHA)
        code, read = self.wire("job-read " + plain["job"] + " 0")
        self.assertEqual((read["caller"], read["key_id"], read["serial"]), (None, None, None))

    def test_bad_caller_labels_and_bad_certificates_are_refused_or_ignored(self):
        for wire in ("job-start-as Sub tofu-plan-console " + SHA, "job-start-as a/b tofu-plan-console " + SHA, "job-start-as x", "job-start-as "
                     + "a" * 41 + " tofu-plan-console " + SHA, "job-start-as x 781 device-pickup 12", "job-start-as x nothing"):
            with self.subTest(wire=wire):
                self.assertEqual(self.wire(wire), (2, None))
        self.assertEqual(list((self.jobs / "arc-operator").iterdir()), [])
        with tempfile.TemporaryDirectory() as folder:
            for path in (self.auth_file(folder, b"bad id\n"), self.auth_file(folder, b"x" * 201), self.auth_file(folder, b"ok", cut=60),
                         self.auth_file(folder, b"ok", kind=b"ssh-rsa-cert-v01@openssh.com")):
                with self.subTest(path=Path(path).read_text()[:60]), patch.dict(os.environ, {"SSH_USER_AUTH": path}):
                    self.assertIsNone(forced.certificate_identity())
            good = Path(self.auth_file(folder, b"good-id")).read_text()
            Path(folder, "auth").write_text("password\nnot three\npublickey ssh-ed25519-cert-v01@openssh.com !!!\n")
            with patch.dict(os.environ, {"SSH_USER_AUTH": str(Path(folder, "auth"))}):
                self.assertIsNone(forced.certificate_identity())
            # Bad lines before a good certificate line do not hide it.
            Path(folder, "auth").write_text("keyboard-interactive/pam\npublickey ssh-ed25519-cert-v01@openssh.com !!!\n" + good)
            with patch.dict(os.environ, {"SSH_USER_AUTH": str(Path(folder, "auth"))}):
                self.assertEqual(forced.certificate_identity(), {"key_id": "good-id", "serial": "7"})

    def test_nonzero_and_unknown_outcomes_keep_the_sync_codes(self):
        directory = self.jobs / "arc-operator" / "20261113T000000Z-00000001"
        directory.mkdir()
        rows = forced.commands("wazuh-manager " + SHA)
        seen = []
        with patch.object(forced.subprocess, "Popen", side_effect=self.owner(["failed\n"], 3, seen)):
            self.assertEqual(forced.run_job(directory, rows), 3)
        self.assertEqual(seen, [["/usr/bin/sudo", "-n", "/usr/local/sbin/platform-wazuh", "manager", SHA]],
                         "a nonzero owner stops the follow-up status")
        self.assertEqual((directory / "exit").read_text(), "3")
        other = self.jobs / "arc-operator" / "20261113T000000Z-00000002"
        other.mkdir()
        with patch.object(forced.subprocess, "Popen", side_effect=OSError):
            self.assertEqual(forced.run_job(other, rows), 124)
        self.assertIn("reconcile", (other / "output").read_text())

    def test_running_lost_and_whole_line_reads(self):
        directory = self.jobs / "arc-operator" / "20261113T000000Z-0000000a"
        directory.mkdir()
        (directory / "command").write_text("role-run " + SHA)
        (directory / "output").write_bytes(b"x" * 70000 + b"\nend\n")
        (directory / "pid").write_text(str(os.getpid()) + " " + forced.start_ticks(os.getpid()))
        code, part = self.wire("job-read " + directory.name + " 0")
        self.assertEqual((part["state"], part["exit"], part["more"]), ("running", None, True))
        self.assertTrue(part["text"].endswith("\n") or len(part["text"]) == forced.READ_LIMIT)
        code, rest = self.wire("job-read " + directory.name + " " + str(part["next"]))
        self.assertTrue((part["text"] + rest["text"]).endswith("\nend\n"))
        (directory / "pid").write_text(str(os.getpid()) + " 1")  # Same PID, other start: reused.
        self.assertEqual(self.wire("job-read " + directory.name + " 0")[1]["state"], "lost")
        self.assertEqual(self.wire("job-read " + directory.name + " 999999999")[1]["text"], "")

    def test_refusals_before_any_owner_runs(self):
        bad = ["job-start 781 device-pickup 1234", "job-start job-list", "job-start job-start role-run " + SHA,
               "job-start role-run main", "job-start admit role-run " + SHA, "job-start role-run " + SHA + ";id", "job-start ", "job-start",
               "job-read ../../etc 0", "job-read 20261113T000000Z-0000000z 0", "job-read 20261113T000000Z-00000001 -1",
               "job-read 20261113T000000Z-00000001 01", "job-read 20261113T000000Z-00000001", "job-list all",
               "job-read 20261113T000000Z-00000099 0", "job-stop 20261113T000000Z-00000001"]
        with patch.object(forced.subprocess, "run") as run, patch.object(forced, "detach") as detach:
            for wire in bad:
                with self.subTest(wire=wire):
                    self.assertEqual(self.wire(wire)[0], 2)
            run.assert_not_called()
            detach.assert_not_called()

    def test_account_bounds_hold_for_jobs(self):
        self.account("aegis-operator")
        with patch.object(forced, "detach") as detach:
            for fixed in ("tofu-plan-console", "1184 widgets-state-key", "1184 widgets-bootstrap-plan",
                          "1184 widgets-bootstrap", "1184 widgets-mint", "1184 widgets-plan", "1184 widgets-apply"):
                self.assertEqual(self.wire("job-start " + fixed + " " + SHA)[0], 2)  # Haven only.
            self.assertEqual(self.wire("job-start 846 team-check " + SHA)[0], 0)
            detach.assert_called_once()
        self.assertEqual(len(list((self.jobs / "arc-operator").iterdir())), 0)  # Aegis writes only its own.
        self.account("samuel")
        with patch.object(forced, "detach") as detach:
            self.assertEqual(self.wire("job-list")[0], 2)
            self.assertEqual(self.wire("job-start role-run " + SHA)[0], 2)
            detach.assert_not_called()

    def test_unsafe_job_folder_is_refused(self):
        (self.jobs / "arc-operator").chmod(0o755)
        with patch.object(forced, "detach") as detach:
            self.assertEqual(self.wire("job-start role-run " + SHA)[0], 2)
            detach.assert_not_called()

    def test_prune_removes_only_old_finished_jobs(self):
        root = self.jobs / "arc-operator"
        old, fresh, running = (root / ("20261101T000000Z-0000000" + n) for n in "123")
        for directory in (old, fresh, running):
            directory.mkdir()
        (old / "exit").write_text("0")
        os.utime(old / "exit", (time.time() - 8 * 86400,) * 2)
        (fresh / "exit").write_text("0")
        (running / "pid").write_text(str(os.getpid()) + " " + forced.start_ticks(os.getpid()))
        forced.prune(root)
        self.assertEqual(sorted(p.name for p in root.iterdir()), sorted([fresh.name, running.name]))

    def test_output_limit_keeps_the_job_running_and_total_limit_refuses_start(self):
        directory = self.jobs / "arc-operator" / "20261113T000000Z-000000b1"
        directory.mkdir()
        with patch.object(forced, "JOB_OUTPUT_LIMIT", 10), patch.object(forced.subprocess, "Popen", side_effect=self.owner(["0123456789abcdef", "more"], 0)):
            self.assertEqual(forced.run_job(directory, forced.commands("role-run " + SHA)), 0)
        text = (directory / "output").read_text()
        self.assertTrue(text.startswith("0123456789\n[job output limit reached"))
        self.assertNotIn("more", text)
        with patch.object(forced, "ALL_OUTPUT_LIMIT", 5), patch.object(forced, "detach") as detach:
            self.assertEqual(self.wire("job-start role-run " + SHA)[0], 2)
            detach.assert_not_called()

    def test_partial_line_waits_while_running_and_fork_failure_leaves_no_job(self):
        directory = self.jobs / "arc-operator" / "20261113T000000Z-000000c1"
        directory.mkdir()
        (directory / "command").write_text("role-run " + SHA)
        (directory / "output").write_bytes("one\ntwo half \xc3".encode("latin-1"))
        (directory / "pid").write_text(str(os.getpid()) + " " + forced.start_ticks(os.getpid()))
        first = self.wire("job-read " + directory.name + " 0")[1]
        self.assertEqual((first["text"], first["next"]), ("one\n", 4))
        (directory / "exit").write_text("0")
        self.assertTrue(self.wire("job-read " + directory.name + " 4")[1]["text"].startswith("two half"))
        with patch.object(forced.os, "fork", side_effect=OSError):
            self.assertEqual(self.wire("job-start role-run " + SHA)[0], 2)
        self.assertEqual([d.name for d in (self.jobs / "arc-operator").iterdir()], [directory.name])

    def test_exit_written_just_before_the_process_ends_reads_done(self):
        directory = self.jobs / "arc-operator" / "20261113T000000Z-000000d1"
        directory.mkdir()
        (directory / "pid").write_text(str(os.getpid()) + " 1")
        real = forced.start_ticks
        def ended(pid):
            (directory / "exit").write_text("0")  # Lands between the two reads.
            return real(pid)
        with patch.object(forced, "start_ticks", side_effect=ended):
            self.assertEqual(forced.job_state(directory), ("done", 0))


class Client(unittest.TestCase):
    def test_wire_forms_are_checked_before_credentials(self):
        for wire in ("job-start 781 device-pickup 12", "job-start role-run main", "job-start admit role-run " + SHA, "job-start nothing",
                     "job-read 20261113T000000Z-00000001 -1", "job-read x 0", "job-list now", "job-start",
                     "job-start-as x 781 device-pickup 12", "job-start-as BAD role-run " + SHA, "job-start-as x admit role-run " + SHA, "job-start-as x"):
            with self.subTest(wire=wire), patch.object(client, "trusted_file") as read:
                with self.assertRaises(client.Refused):
                    client.request(wire, {})
                read.assert_not_called()
        with patch.object(client, "trusted_file") as read, self.assertRaises(client.Refused):
            client.request("job-start tofu-plan-console " + SHA, {"machine_identity": "prod-arc-maint-01"})
        read.assert_not_called()

        class CredentialBoundary(Exception):
            pass
        cfg = {"gateway_host": "gateway.example", "openbao_addr": "https://bao.example",
               "known_hosts": "/unused", "machine_token_file": "/unused"}
        for wire in ("job-start role-run " + SHA, "job-start 1184 widgets-mint " + SHA, "job-start-as claude.thread-1 role-run " + SHA,
                     "job-read 20261113T000000Z-00000001 0", "job-list"):
            with self.subTest(wire=wire), patch.object(client, "trusted_file", side_effect=CredentialBoundary):
                with self.assertRaises(CredentialBoundary):
                    client.request(wire, cfg)

    def test_follow_streams_each_piece_and_stops_at_the_end(self):
        job = "20261113T000000Z-000000ff"
        answers = iter([
            {"job": job, "state": "running", "text": "waiting: x holds y\n", "next": 19, "more": False},
            {"job": job, "state": "running", "text": "a" * 10, "next": 29, "more": True},
            {"job": job, "state": "done", "exit": 0, "text": "done\n", "next": 34, "more": False},
        ])
        sent, pieces, naps = [], [], []
        def transport(command, config):
            sent.append(command)
            return json.dumps(next(answers)).encode()
        with patch.object(client, "request", side_effect=transport):
            last = client.follow(job, {}, pieces.append, sleep=naps.append, poll=7)
        self.assertEqual(last["exit"], 0)
        self.assertEqual(pieces, ["waiting: x holds y\n", "a" * 10, "done\n"])
        self.assertEqual(sent, ["job-read " + job + " 0", "job-read " + job + " 19", "job-read " + job + " 29"])
        self.assertEqual(naps, [7])  # No wait while more output is ready.

    def test_follow_gives_back_the_offset_when_a_read_fails(self):
        job = "20261113T000000Z-000000ee"
        replies = [json.dumps({"job": job, "state": "running", "text": "a\n", "next": 2, "more": False}).encode(), client.Refused("transport")]
        with patch.object(client, "request", side_effect=replies):
            with self.assertRaises(client.FollowBroken) as broken:
                client.follow(job, {}, lambda text: None, sleep=lambda s: None)
        self.assertEqual((broken.exception.job, broken.exception.offset), (job, 2))

    def test_start_and_read_check_the_answer(self):
        with patch.object(client, "request", return_value=b'{"job": "../x"}'), self.assertRaises(client.Refused):
            client.start("role-run " + SHA, {})
        with patch.object(client, "request", return_value=b'{"job": "20261113T000000Z-00000001", "state": "odd"}'), self.assertRaises(client.Refused):
            client.read("20261113T000000Z-00000001", 0, {})
        with patch.object(client, "request") as request, self.assertRaises(client.Refused):
            client.read("20261113T000000Z-00000001", -5, {})
        request.assert_not_called()

    def test_start_sends_the_caller_label_only_when_it_is_valid(self):
        with patch.object(client, "request", return_value=b'{"job": "20261113T000000Z-00000001"}') as request:
            client.start("role-run " + SHA, {}, caller="sub-agent.7")
            client.start("role-run " + SHA, {})
        self.assertEqual([call.args[0] for call in request.call_args_list], ["job-start-as sub-agent.7 role-run " + SHA, "job-start role-run " + SHA])
        for label in ("Sub", "a b", "", "a" * 41, "-x"):
            with self.subTest(label=label), patch.object(client, "request") as request, self.assertRaises(client.Refused):
                client.start("role-run " + SHA, {}, caller=label)
            request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
