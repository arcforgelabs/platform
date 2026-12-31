"""Exercise the private orchestration with no provider or shared service."""
from contextlib import contextmanager, nullcontext
from dataclasses import replace
import json
from pathlib import Path
import runpy
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "runner-canary")]
import console_executor as runner
import console_journal as journal
import console_route as route
import dispatch_fence as fence

fixtures = runpy.run_path(str(HERE / "test-console-journal.py"))


class Executor(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        home = Path(self.temp)
        root = home / "tofu/console"
        root.mkdir(parents=True)
        self.root = root
        (home / "customers").mkdir()
        (home / "catalogue").mkdir()
        self.enterContext(patch.object(runner, "inputs", return_value={}))
        binary = home / "tofu-bin/tofu"
        binary.parent.mkdir()
        binary.touch()
        signing = fixtures["Delivery"]()
        signing.key = fixtures["Ed25519PrivateKey"].generate()
        args = (home / "db", "a"*64, "b"*64, signing.key.public_key().public_bytes(
            fixtures["Encoding"].Raw, fixtures["PublicFormat"].Raw))
        args[0].mkdir(mode=0o700)
        fence.provision(*args, targets=(route.TARGET,))
        self.authority = fence.Authority(*args)
        journal.install(self.authority)
        sample = fixtures["fixture"]["ConsoleTests"]()
        sample.setUp()
        self.sample = sample
        self.request = SimpleNamespace(deploy="fixture", source=sample.order.desired.source,
            baseline_version=sample.order.baseline_version, prior=sample.order.prior, run=42,
            workflow="c"*40, recovery_of=None)
        self.events = []
        self.env = dict.fromkeys(runner._REQUIRED, "fixture")
        self.owner = o = Mock()
        (home / "customers/c0fake.yaml").write_bytes(b"fixture")
        o.staged_inputs.return_value = {"customers/c0fake.yaml": route.digest(b"fixture")}
        o.current.return_value = True
        o.archive.return_value = sample.engine.archive.return_value
        o.session.side_effect = self.session
        o.workspace.return_value = (root, binary, home)
        o.credentials.side_effect = lambda kind: nullcontext(self.env)
        o.preflight.return_value = o.verify.return_value = True
        o.configuration.return_value = "e"*64
        o.generation.return_value = 7
        o.delivery.side_effect = lambda order: fixtures["Delivery"].delivery(SimpleNamespace(order=order))
        self.observer = reader = Mock()
        reader.identity.return_value = "e"*64
        reader.backend.return_value = route.BACKEND
        reader.exclusive.side_effect = lambda _: nullcontext()
        reader.review.return_value = reader.proof_verified.return_value = True
        reader.independent_readback.side_effect = self.observe
        reader.audit.side_effect = signing.sign
        self.approval = a = Mock()
        a.service.binding.return_value = "c"*64
        a.console.Console.side_effect = lambda order, attempt, delivery, issue, number: delivery
        a.console.verify_start.side_effect = lambda pub, delivery, consume: (
            lambda order, attempt: journal.Admission(order.scope, attempt.identity, order.state,
                "f"*64, int(time.time()), delivery.expires, delivery))
        a.service.read_lookup.return_value = dict(state="verified", receipt="f"*64)
        self.enterContext(patch.object(runner, "_read", return_value=sample.engine.confirmation.return_value))
        self.enterContext(patch.object(runner.subprocess, "run", side_effect=self.tofu))

    @contextmanager
    def session(self, request):
        try:
            yield
        finally:
            self.events.append("retire")

    def observe(self, order, key):
        self.events.append("observe")
        return replace(self.sample.engine.independent_readback.return_value,
                       key=key, state_before=order.state, artifacts=order.desired)

    def tofu(self, argv, **kw):
        op = argv[1]
        self.events.append(op)
        data = None
        if op == "state":
            data = dict(serial=3, lineage="fixture")
        elif op == "version":
            data = dict(terraform_version="1.13.1")
        else:
            fd, = kw["pass_fds"]
            path = Path(f"/proc/self/fd/{fd}")
            if op == "plan":
                self.assertEqual(argv[2:], ["-input=false", "-refresh=true", "-lock=true", "-out="+str(path)])
                path.write_bytes(b"private")
            else:
                self.assertEqual(path.read_bytes(), b"private")
                with self.assertRaises(PermissionError):
                    path.write_bytes(b"change")
                if op == "show":
                    data = self.sample.plan
                else:
                    self.assertEqual(argv[1:], ["apply", "-input=false", str(path)])
        return SimpleNamespace(returncode=0, stdout=json.dumps(data).encode())

    def execute(self):
        return runner.execute(self.owner, self.observer, self.approval,
                              self.authority, "b"*64, self.request)

    def remote(self, local, direct=False):
        import console_compute as compute
        ticket, env, job = runpy.run_path(str(HERE / "test-console-compute.py"))["assignment"](local)
        runtime = Mock()
        session = Mock(ticket=ticket, job=job, owner=self.owner, observer=self.observer,
                       approval=self.approval, authority=self.authority, pin="b"*64, request=self.request)
        runtime.admit.return_value = nullcontext(session)
        session.verify_dispatch.return_value = session.verify_isolation.return_value = True
        session.current.return_value = session.claim_once.return_value = True
        session.durable_external_fence.return_value = True
        session.request_digest.return_value = ticket.request
        endpoint = session.journal.return_value
        endpoint.prepare_once.return_value = endpoint.started.return_value = True
        endpoint.observe.return_value = endpoint.record_exit.return_value = True
        endpoint.approval_binding.return_value = "c"*64
        endpoint.approval_receipt.return_value = "f"*64

        def verifier(pub, action, consume):
            def verify(order, attempt):
                consume(action, "d"*64)
                return journal.Admission(order.scope, attempt.identity, order.state,
                    "f"*64, int(time.time()), action.delivery.expires, action.delivery)
            return verify

        self.approval.console.Console.side_effect = lambda o, a, d, i, n: SimpleNamespace(
            order=o, fence=a, delivery=d)
        self.approval.console.verify_start.side_effect = verifier
        if direct:
            return session, endpoint, lambda: compute.execute(runtime, env)
        return session, endpoint, lambda: compute._execute(runtime, env, None)

    def direct(self, local=False):
        import console_direct as direct
        session, endpoint, execute = self.remote(local, direct=True)
        sample = self.sample.order
        from console_inventory import REQUIRED, _oid
        records = {key: b"fixture" for key in REQUIRED}
        records["c0fake.yaml"] = (HERE.parent / "public-repo/examples/customer.yaml").read_bytes()
        tree = _oid(b"tree", b"".join(b"100644 " + k.encode() + b"\0" + _oid(b"blob", v)
                                      for k, v in sorted(records.items()))).hex()
        session.inventory = Mock()
        session.inventory.current.return_value = True
        session.inventory.open_verified.return_value = nullcontext(records)
        session.confirmed_cut = direct.Cut(42, self.request.workflow, sample.confirmation,
            route.Artifacts(**vars(sample.desired)), direct.Snapshot("1"*40, tree))
        parent = Path(self.temp) / "private"
        parent.mkdir(mode=0o700)
        self.owner.private_parent.return_value = parent
        self.owner.retired.return_value = True
        bundle = self.owner.archive.return_value
        content = runner.io.BytesIO(bundle)
        with runner.tarfile.open(fileobj=content, mode="a") as tree:
            for file in ("catalogue/example",):
                tree.addfile(runner.tarfile.TarInfo(file))
        data = content.getvalue()
        self.enterContext(patch.object(direct, "archive", side_effect=[bundle, data]))
        runner.inputs.return_value = runner._manifest(data)
        _, binary, home = self.owner.workspace.return_value

        def mount(root):
            self.owner.workspace.return_value = (root, binary, home)
            return nullcontext()

        self.owner.mount_readonly.side_effect = mount
        session.broker.committed_start.return_value = "f"*64
        session.broker.issue.side_effect = lambda scope: nullcontext(SimpleNamespace(
            scope=scope, expires=int(time.time()) + 45, values=self.env))
        session.broker.verify_scope.return_value = session.broker.denied.return_value = True
        return session, endpoint, execute

    def test_direct_hosted(self):
        session, endpoint, execute = self.direct()
        self.assertEqual(execute(), "verified")
        endpoint.consume_and_commit.assert_called_once()
        scopes = [call.args[0] for call in session.broker.issue.call_args_list]
        self.assertEqual([s.purpose for s in scopes].count("apply"), 1)
        self.assertEqual(scopes[-1].start, "f"*64)
        self.assertEqual(len(scopes), session.broker.denied.call_count)
        self.assertFalse(self.owner.workspace.return_value[0].exists())
        self.owner.credentials.assert_not_called()

    def test_direct_local(self):
        session, endpoint, execute = self.direct(True)
        self.assertEqual(execute(), "verified")
        self.assertEqual(self.events[-3:], ["apply", "retire", "observe"])

    def test_direct_reject_changed_cut(self):
        session, endpoint, execute = self.direct()
        session.confirmed_cut = replace(session.confirmed_cut, confirmation="0"*64)
        with self.assertRaises(route.Refused):
            execute()
        session.broker.issue.assert_not_called()

    def test_direct_reject_changed_artifact(self):
        session, endpoint, execute = self.direct()
        import console_direct as direct
        direct.archive.side_effect = [b"other"]
        with self.assertRaises(route.Refused):
            execute()
        session.broker.issue.assert_not_called()

    def test_missing_inventory(self):
        session, _, execute = self.direct()
        session.inventory.open_verified.return_value = nullcontext({"README.md": b"only"})
        with self.assertRaises(route.Refused):
            execute()
        session.broker.issue.assert_not_called()

    def test_wrong_inventory_tree(self):
        session, _, execute = self.direct()
        snapshot = replace(session.confirmed_cut.snapshot, tree="3"*40)
        session.confirmed_cut = replace(session.confirmed_cut, snapshot=snapshot)
        with self.assertRaises(route.Refused):
            execute()
        session.broker.issue.assert_not_called()

    def test_inventory_changed_after_plan(self):
        session, _, execute = self.direct()
        session.inventory.current.side_effect = lambda _: "plan" not in self.events
        with self.assertRaises(route.Refused):
            execute()
        self.assertNotIn("apply", self.events)

    def test_change_during_issue_or_final_check(self):
        session, _, execute = self.direct()
        issue = session.broker.issue.side_effect

        def change(scope):
            if scope.purpose == "apply":
                session.inventory.current.return_value = False
            return issue(scope)

        session.broker.issue.side_effect = change
        with self.assertRaises(route.Refused):
            execute()
        self.assertNotIn("apply", self.events)
        self.assertEqual(session.broker.issue.call_count, session.broker.denied.call_count)

    def test_change_at_last_guard(self):
        session, _, execute = self.direct()
        issue = session.broker.issue.side_effect

        def change(scope):
            if scope.purpose == "apply":
                session.inventory.current.side_effect = [True, False]
            return issue(scope)

        session.broker.issue.side_effect = change
        with self.assertRaises(route.Refused):
            execute()
        self.assertNotIn("apply", self.events)

    def test_direct_expired(self):
        session, endpoint, execute = self.direct()
        session.broker.issue.side_effect = lambda scope: nullcontext(SimpleNamespace(
            scope=scope, expires=int(time.time()) - 1, values=self.env))
        with self.assertRaises(route.Refused):
            execute()
        self.assertNotIn("plan", self.events)

    def test_direct_wrong_start(self):
        session, endpoint, execute = self.direct()
        session.broker.committed_start.return_value = "0"*64
        with self.assertRaises(route.Refused):
            execute()
        self.assertNotIn("apply", self.events)
        self.assertTrue(all(c.args[0].purpose == "plan" for c in session.broker.issue.call_args_list))

    def test_direct_failed_apply(self):
        session, endpoint, execute = self.direct()

        def fail(argv, **kwargs):
            result = self.tofu(argv, **kwargs)
            if argv[1] == "apply":
                result.returncode = 1
            return result

        runner.subprocess.run.side_effect = fail
        with self.assertRaises(route.Refused):
            execute()
        self.assertEqual(self.events.count("apply"), 1)
        self.assertEqual(session.broker.denied.call_args.args[0].purpose, "apply")
        self.owner.retired.assert_called_once_with(session.ticket)
        self.assertNotIn("observe", self.events)

    def test_direct_failed_denial(self):
        session, endpoint, execute = self.direct()
        session.broker.denied.side_effect = lambda scope, grant: scope.purpose != "apply"
        with self.assertRaises(route.Refused):
            execute()
        self.assertEqual(self.events.count("apply"), 1)
        self.assertNotIn("observe", self.events)

    def test_direct_missing_retirement(self):
        session, endpoint, execute = self.direct()
        self.owner.retired.return_value = False
        with self.assertRaises(route.Refused):
            execute()
        self.assertEqual(self.events.count("apply"), 1)
        self.assertNotIn("observe", self.events)

    def test_hosted_one_commit(self):
        session, endpoint, execute = self.remote(False)
        self.assertEqual(execute(), "verified")
        endpoint.consume_and_commit.assert_called_once()
        self.approval.client.consume.assert_not_called()
        self.assertEqual(self.events[-3:], ["apply", "retire", "observe"])

    def test_blacksmith_fresh_identity(self):
        session, endpoint, execute = self.remote("blacksmith")
        session.verify_blacksmith.return_value = True
        self.assertEqual(execute(), "verified")
        self.assertGreaterEqual(session.verify_blacksmith.call_count, 4)
        endpoint.consume_and_commit.assert_called_once()

    def test_blacksmith_identity_lost(self):
        session, endpoint, execute = self.remote("blacksmith")
        session.verify_blacksmith.side_effect = [True, True, True, False]
        with self.assertRaises(route.Refused):
            execute()
        endpoint.consume_and_commit.assert_not_called()
        self.assertNotIn("apply", self.events)

    def test_blacksmith_ci_alone_insufficient(self):
        session, endpoint, execute = self.remote("blacksmith")
        session.verify_blacksmith.return_value = False
        with self.assertRaises(ValueError):
            execute()
        session.claim_once.assert_not_called()
        self.owner.session.assert_not_called()

    def test_local_one_commit(self):
        session, endpoint, execute = self.remote(True)
        self.assertEqual(execute(), "verified")
        endpoint.consume_and_commit.assert_called_once()
        self.assertEqual(self.events.count("apply"), 1)

    def test_ordinary_ci_is_not_admitted(self):
        session, endpoint, execute = self.remote(True)
        session.verify_isolation.return_value = False
        with self.assertRaises(ValueError):
            execute()
        session.claim_once.assert_not_called()
        self.owner.session.assert_not_called()

    def test_mismatched_committed_receipt(self):
        session, endpoint, execute = self.remote(False)
        endpoint.approval_receipt.return_value = "0"*64
        with self.assertRaises(route.Refused):
            execute()
        endpoint.consume_and_commit.assert_called_once()
        self.assertNotIn("apply", self.events)

    def test_lost_commit_reply(self):
        session, endpoint, execute = self.remote(True)
        endpoint.consume_and_commit.side_effect = TimeoutError
        with self.assertRaises(route.Refused):
            execute()
        endpoint.consume_and_commit.assert_called_once()
        self.assertNotIn("apply", self.events)

    def test_one_plan_one_apply_retire_before_observe(self):
        self.assertEqual(self.execute(), "verified")
        self.assertEqual(self.events.count("plan"), 1)
        self.assertEqual(self.events[-3:], ["apply", "retire", "observe"])
        self.approval.review.assert_called_once()
        self.observer.audit.assert_called_once()

    def test_missing_receipt_holds_after_write(self):
        self.approval.service.read_lookup.return_value = dict(state="spent-unresolved", receipt="f"*64)
        self.assertEqual(self.execute(), "held")
        self.observer.audit.assert_not_called()
        with self.assertRaises(route.Refused):
            self.execute()
        self.assertEqual(self.events.count("apply"), 1)

    def test_workspace_change_after_review_blocks_start(self):
        self.approval.review.side_effect = lambda job: (self.root / "override.tf").touch()
        with self.assertRaises(route.Refused):
            self.execute()
        self.approval.client.consume.assert_not_called()
        self.assertNotIn("apply", self.events)

    def test_signed_failure_and_success_are_not_interchangeable(self):
        store = Mock()
        store.approval_receipt.return_value = "f"*64
        reader = runner.Reader(self.observer, store, self.approval)
        for state in ("verified", "reconciled"):
            self.approval.service.read_lookup.return_value = dict(state=state, receipt="f"*64)
            for expected in ("verified", "reconciled"):
                self.assertEqual(reader.verify_completion("key", expected), state == expected)
            self.approval.service.read_lookup.return_value = dict(state=state, receipt="0"*64)
            self.assertFalse(reader.verify_completion("key", state))

    def test_no_untrusted_options(self):
        self.env["TF_CLI_ARGS"] = "forbidden"
        with self.assertRaises(route.Refused):
            self.execute()
        self.assertEqual(self.events, ["retire"])

    def test_lost_review_preserves_lookup_and_blocks_restart(self):
        self.approval.review.side_effect = TimeoutError("private-fixture")
        with self.assertRaisesRegex(route.Refused, "^Console execution incomplete"):
            self.execute()
        with self.authority.transaction() as (db, _):
            self.assertEqual(db.execute("SELECT approval,started FROM console_orders").fetchone(),
                             ("c"*64, None))
        self.assertNotIn("apply", self.events)
        self.assertEqual(self.events[-1], "retire")

    def test_denied_staff_never_consumes(self):
        self.owner.verify.side_effect = lambda gate, order: gate != "native-staff"
        with self.assertRaises(route.Refused):
            self.execute()
        self.approval.client.consume.assert_not_called()
        self.assertNotIn("apply", self.events)


if __name__ == "__main__":
    unittest.main()
