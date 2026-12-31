#!/usr/bin/env python3
"""Offline tests for platform-box-users-sync. No credentials.

Gate: a console change to a box's Keycloak lists runs that box's users job
once; no change runs nothing; a failure is not retried on every tick; a
refused list writes nothing; the state holds no address.
"""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from types import SimpleNamespace

import yaml

FILES = Path(__file__).resolve().parent.parent / "files"
ROLE = FILES.parent
REPO = Path(__file__).resolve().parents[4]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


s = load("box_users_sync", FILES / "platform-box-users-sync")

V2 = """# runner note
id: c7k2mq
login: arcforge
boxes:
  c7k2mq:
    agent_name: "Acme"
  b4x9tz:
    agent_name: "Sales"
region: au-mel
"""
ANN = {"users": ["ann@quarry.example"], "administrators": ["bob@quarry.example"]}


class Boxes(unittest.TestCase):
    def test_inventory_is_limited_and_uses_only_the_current_box_map(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "box_inventory.prom")
            s.publish_expected([("c7k2mq", "id: c7k2mq\nbox_status: false\nboxes:\n"
                               "  b4x9tz:\n    box_status: true\nremoved:\n  c7k2mq: {}\n")], directory)
            previous = path.read_text()
            self.assertNotIn("c7k2mq", previous)
            self.assertIn("b4x9tz", previous)
            with self.assertRaises(ValueError):
                s.publish_expected([(f"c{i:05}", f"id: c{i:05}\n") for i in range(101)], directory)
            self.assertEqual(path.read_text(), previous)

    def test_inventory_lifecycle_and_privacy(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "box_inventory.prom")
            def emit(text):
                s.publish_expected([("c7k2mq", text)], directory)
                return path.read_text()
            initial = emit(V2)
            self.assertEqual(initial.count("arcforge_box_expected"), 2)
            self.assertNotIn("Sales", initial)
            self.assertIn("arcforge_box_inventory_timestamp_seconds", initial)
            for extra in ("archive: request", "box_status: false"):
                current = emit(V2.replace("  b4x9tz:", "  b4x9tz:\n    " + extra))
                self.assertIn('box="c7k2mq"', current)
                self.assertNotIn('box="b4x9tz"', current)
            self.assertIn('box="b4x9tz"', emit(V2))
            self.assertNotIn("arcforge_box_expected", emit("id: c7k2mq\nboxes: {}\n"))
            self.assertNotIn("arcforge_box_expected", emit("id: c7k2mq\nbox_status: false\n"))
            self.assertIn('box="c7k2mq"', emit("id: c7k2mq\n"))
            saved = path.read_text()
            with self.assertRaises(ValueError):
                emit("id: c7k2mq\nboxes:\n  bad-id: {}\n")
            self.assertEqual(path.read_text(), saved)
            s.publish_expected([], directory)
            self.assertNotIn("arcforge_box_expected", path.read_text())

    def test_incomplete_listing_never_replaces_inventory(self):
        for listing in (None, [], [{"name": "README.md"}] * 1000, [{"type": "file", "name": "bad.yaml"}]):
            result = []
            s.boxes_on_main(lambda *_: listing, "repo", "fake", "sha", inventory=result)
            self.assertEqual(result, [])

    def test_only_arcforge_files_give_boxes(self):
        self.assertEqual(s.arcforge_boxes("c7k2mq", V2), ["c7k2mq", "b4x9tz"])
        self.assertEqual(s.arcforge_boxes("c7k2mq", "id: c7k2mq\nlogin: arcforge\n"), ["c7k2mq"])
        self.assertEqual(s.arcforge_boxes("c7k2mq", V2.replace("login: arcforge", "login: email_code")), [])
        # Deleted boxes (platform#819) are not boxes.
        gone = 'id: c7k2mq\nlogin: arcforge\nboxes: {}\nremoved:\n  c7k2mq:\n    order: "x"\n    removal: "y"\n'
        self.assertEqual(s.arcforge_boxes("c7k2mq", gone), [])
        one = 'id: c7k2mq\nlogin: arcforge\nboxes:\n  b4x9tz:\n    agent_name: "S"\nremoved:\n  c7k2mq:\n    order: "x"\n'
        self.assertEqual(s.arcforge_boxes("c7k2mq", one), ["b4x9tz"])
        self.assertEqual(s.arcforge_boxes("c7k2mq", V2.replace("login: arcforge\n", "")), [])

    def test_public_example_selects_its_single_box(self):
        example = REPO / "scripts/public-repo/examples/customer.yaml"
        text = example.read_text(encoding="utf-8")
        client = yaml.safe_load(text)["id"]
        self.assertIsNotNone(s.BOX_ID.fullmatch(client))
        self.assertEqual(s.arcforge_boxes(client, text), [client])


class Sync(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.state = self.dir.name
        self.runs = []
        self.result = 0
        self.lists = {"b4x9tz": ANN}

    def tearDown(self):
        self.dir.cleanup()

    def read(self, account, box):
        if box not in self.lists:
            raise ValueError(f"the box user list of {box} is empty; nothing deployed")
        return self.lists[box]

    def job(self, box):
        self.runs.append(box)
        return self.result

    def tick(self, now):
        return s.sync([("c7k2mq", "c7k2mq"), ("c7k2mq", "b4x9tz")], self.read, self.job, now, self.state)

    def test_a_change_runs_the_box_once(self):
        self.assertEqual(self.tick(0), 0)
        self.assertEqual(self.runs, ["b4x9tz"])
        self.tick(120)
        self.assertEqual(self.runs, ["b4x9tz"])
        self.lists["b4x9tz"] = {**ANN, "users": ["ann@quarry.example", "lee@quarry.example"]}
        self.tick(240)
        self.assertEqual(self.runs, ["b4x9tz", "b4x9tz"])

    def test_removing_the_last_user_runs_the_box(self):
        self.tick(0)
        self.lists["b4x9tz"] = {"users": [], "administrators": []}
        self.tick(120)
        self.assertEqual(self.runs, ["b4x9tz", "b4x9tz"])

    def test_a_refused_list_runs_nothing(self):
        self.lists = {}
        self.tick(0)
        self.assertEqual(self.runs, [])

    def test_a_failure_waits_for_the_retry_or_a_new_list(self):
        self.result = 1
        self.assertEqual(self.tick(0), 1)
        self.tick(120)
        self.assertEqual(self.runs, ["b4x9tz"])
        self.tick(s.RETRY + 1)
        self.assertEqual(self.runs, ["b4x9tz", "b4x9tz"])
        self.lists["b4x9tz"] = {**ANN, "administrators": []}
        self.tick(s.RETRY + 2)
        self.assertEqual(len(self.runs), 3)
        self.result = 0
        self.tick(2 * s.RETRY + 5)
        self.tick(2 * s.RETRY + 200)
        self.assertEqual(len(self.runs), 4)

    def test_the_state_holds_no_address(self):
        self.tick(0)
        for path in Path(self.state).iterdir():
            text = path.read_text()
            self.assertNotIn("@", text)
            self.assertEqual(path.stat().st_mode & 0o077, 0)


class Internal(unittest.TestCase):
    """Arc Forge's own boxes are synced only while their stack says account_access is on."""

    def test_only_a_plain_default_true_is_on(self):
        on = 'variable "account_access" {\n  type    = bool\n  default = true\n}\n'
        self.assertTrue(s.account_access_on('variable "staff" {\n  default = false\n}\n' + on))
        for off in ("", on.replace("true", "false"), on.replace("true", "var.x"), on + on,
                    on.replace("account_access", "other"), "# " + on):
            self.assertFalse(s.account_access_on(off), off)

    def test_the_real_stacks_are_off_and_name_the_job_boxes(self):
        pcg = load("pcg", FILES / "platform-customer-gateway")
        for stack, name, job in s.INTERNAL:
            text = (REPO / stack / "variables.tf").read_text()
            self.assertIn('variable "account_access" {', text)
            self.assertFalse(s.account_access_on(text), "turning a stack on is its own reviewed change")
            self.assertIn(f'id = "{getattr(pcg, name)}"', text)
            self.assertIn(f'account = "{pcg.STAFF_ACCOUNT}"', text)
            self.assertTrue((FILES / Path(job).name).is_file())

    def test_lists_a_box_only_when_its_stack_is_on(self):
        import base64, types
        pcg = types.SimpleNamespace(STAFF_ACCOUNT="c2t2pv", TEAM_BOX="bvmb6e", MAINTENANCE_BOX="bhkbde")
        on = 'variable "account_access" {\n  default = true\n}\n'

        def github(method, path, token):
            self.assertEqual(path, "/repos/o/r/contents/tofu/work-gateway/variables.tf?ref=" + "a" * 40)
            return {"content": base64.b64encode(on.encode()).decode()}

        def no_answer(method, path, token):
            raise OSError("no answer")

        # Only the team box: the maintenance host is not in the console.
        self.assertEqual(s.internal_boxes(github, "o/r", "t", "a" * 40, pcg),
                         {"bvmb6e": ("c2t2pv", "/usr/local/sbin/platform-team-gateway")})
        self.assertEqual(s.internal_boxes(no_answer, "o/r", "t", "a" * 40, pcg), {})
        self.assertEqual(s.internal_boxes(github, "o/r", "t", "a" * 40, types.SimpleNamespace()), {})


class EntryPoint(unittest.TestCase):
    def test_timer_dispatches_customer_and_team_users_never_team_apply(self):
        sha = 'a' * 40
        token = SimpleNamespace(installation_token=mock.Mock(return_value='fixture'), github=mock.Mock())
        rs = SimpleNamespace(host_lock=mock.Mock(), CONFIG='/fixture/config', PATH='/fixture/bin',
                             LIBEXEC='/fixture/libexec', load=mock.Mock(return_value=token),
                             resolve=mock.Mock(return_value=sha), installed_source=mock.Mock(return_value=mock.Mock()))
        pcg = SimpleNamespace(keycloak_box_users=mock.Mock(return_value=ANN))
        commands = []
        def sync(boxes, read_lists, run_job, now):
            self.assertEqual(boxes, [('c7k2mq', 'b4x9tz'), ('c2t2pv', 'bvmb6e')])
            for account, box in boxes:
                self.assertEqual(read_lists(account, box)['users'], ANN['users'])
                self.assertEqual(run_job(box), 0)
            return 0
        with mock.patch.object(s.os, 'geteuid', return_value=0), \
                mock.patch.object(s, 'load', side_effect=[rs, pcg]), \
                mock.patch('builtins.open', mock.mock_open(read_data='{"repo":"o/r"}')), \
                mock.patch.object(s, 'role_commit', return_value=sha), \
                mock.patch.object(s, 'boxes_on_main', return_value=[('c7k2mq', 'b4x9tz')]), \
                mock.patch.object(s, 'internal_boxes', return_value={'bvmb6e': ('c2t2pv', '/fixture/team')}), \
                mock.patch.object(s, 'built_boxes', return_value={}), \
                mock.patch.object(s, 'later_boxes', return_value={}), \
                mock.patch.object(s, 'sync', side_effect=sync), \
                mock.patch.object(s.subprocess, 'run', side_effect=lambda cmd, **kw: (commands.append(cmd) or SimpleNamespace(returncode=0))):
            self.assertEqual(s.main(['platform-box-users-sync']), 0)
        self.assertEqual(commands, [[s.GATEWAY_JOB, 'users', 'b4x9tz', sha, '--data', sha], ['/fixture/team', 'users', sha]])
        rs.host_lock.assert_called_once_with(s.LOCK, wait=0)
        token.installation_token.assert_called_once_with({'contents': 'read'})



class Built(unittest.TestCase):
    """A box the order runner built after the last role run gets its people
    at the commit its own build ran, with no role run."""

    A, B = "a" * 40, "b" * 40

    def write(self, d, name, state):
        Path(d, name).write_text(state if isinstance(state, str) else json.dumps(state))

    def test_reads_only_finished_orders(self):
        with tempfile.TemporaryDirectory() as d:
            done = {"done": [4, 5, 6, 7, 8, 9], "box": "b4x9tz", "order": {"account_id": "c7k2mq"}, "gateway_sha": self.A}
            self.write(d, "o1.json", done)
            self.write(d, "o2.json", {**done, "box": "bzzzz2", "done": [4, 5, 6, 7]})
            self.write(d, "o3.json", {**done, "box": "bzzzz3", "gateway_sha": "main"})
            self.write(d, "o4.json", {**done, "box": "../etc"})
            self.write(d, "o5.json", "not json")
            self.write(d, "o6.json.tmp", {**done, "box": "bzzzz6"})
            self.write(d, "HALT", "")
            self.assertEqual(s.built_boxes(d), {"b4x9tz": ("c7k2mq", self.A)})
        self.assertEqual(s.built_boxes("/nonexistent/orders"), {})

    def test_reads_the_runners_built_notes(self):
        # The rebuildable gateway: the runner keeps order progress in the
        # console and writes only a note of each built box here.
        with tempfile.TemporaryDirectory() as d:
            Path(d, "built").mkdir()
            note = {"box": "b4x9tz", "done": [9], "order": {"account_id": "c7k2mq"}, "gateway_sha": self.A}
            self.write(d, "built/b4x9tz.json", note)
            self.write(d, "built/bzzzz2.json", {**note, "box": "bzzzz2", "done": [8]})
            self.assertEqual(s.built_boxes(d), {"b4x9tz": ("c7k2mq", self.A)})

    def test_a_box_new_since_the_role_run_runs_at_its_build_commit(self):
        import base64
        files = {self.A: V2, self.B: V2.replace("login: arcforge", "login: email_code")}

        def github(method, path, token):
            sha = path.rsplit("ref=", 1)[1]
            if path.startswith("/repos/o/r/contents/customers?"):
                return [{"type": "file", "name": "c7k2mq.yaml"}]
            return {"content": base64.b64encode(files[sha].encode()).decode()}

        built = {"b4x9tz": ("c7k2mq", self.A), "c7k2mq": ("c7k2mq", self.A), "bzzzz2": ("c7k2mq", self.A)}
        # c7k2mq is at the role run commit already; bzzzz2 is not in its build commit's file.
        self.assertEqual(s.later_boxes(github, "o/r", "t", {"c7k2mq"}, built), {("c7k2mq", "b4x9tz"): self.A})
        # Not login: arcforge at its build commit: no run.
        self.assertEqual(s.later_boxes(github, "o/r", "t", set(), {"b4x9tz": ("c7k2mq", self.B)}), {})

        def no_answer(method, path, token):
            raise OSError("no answer")

        self.assertEqual(s.later_boxes(no_answer, "o/r", "t", set(), built), {})


class Commit(unittest.TestCase):
    def test_runs_only_the_role_run_commit(self):
        with tempfile.TemporaryDirectory() as d:
            ref = Path(d, "ref")
            with self.assertRaises(ValueError):
                s.role_commit(str(ref))
            for bad in ("", "main\n", "a" * 39 + "\n"):
                ref.write_text(bad)
                with self.assertRaises(ValueError):
                    s.role_commit(str(ref))
            ref.write_text("a" * 40 + "\n")
            self.assertEqual(s.role_commit(str(ref)), "a" * 40)


class Install(unittest.TestCase):
    def test_a_new_users_form_runs_each_customer_box_once_but_not_our_own(self):
        lists = {"users": ["a@example.com"], "administrators": []}
        self.assertNotEqual(s.digest(s.with_form(lists, False)), s.digest(lists),
                            "a box last applied before the form gets one users run")
        self.assertEqual(s.with_form(lists, True), lists, "the internal box retains its independent digest")

    def test_takes_no_argument(self):
        with self.assertRaises(SystemExit):
            s.main(["platform-box-users-sync", "b4x9tz"])

    def test_the_timer_runs_it_and_no_operator_can(self):
        tasks = (ROLE / "tasks" / "box-users-sync.yml").read_text()
        self.assertIn("platform-box-users-sync.timer", tasks)
        self.assertIn("box-users-sync.yml", (ROLE / "tasks" / "main.yml").read_text())
        defaults = yaml.safe_load((ROLE / "defaults" / "main.yml").read_text())
        # On the tool shelf, root only, and not a mint script (no sudo rule).
        shelf = [t for t in defaults["platform_shelf_tools"] if t["dest"] == "platform-box-users-sync"]
        self.assertEqual([(t["dir"], t["mode"]) for t in shelf], [("libexec", "0700")])
        self.assertNotIn("platform-box-users-sync", [t["dest"] for t in defaults["platform_mint_scripts"]])
        self.assertNotIn("platform-box-users-sync", (ROLE / "templates" / "openclaw-operator-sudoers.j2").read_text())
        unit = (FILES / "platform-box-users-sync.service").read_text()
        self.assertIn("ExecStart=/usr/local/libexec/platform-runner/platform-box-users-sync\n", unit)


if __name__ == "__main__":
    unittest.main()
