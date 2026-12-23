"""Independent issuer fixtures. No database, repository, secret or issuer connections."""
from dataclasses import replace
from hashlib import sha256
from importlib import import_module, reload
import os
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from github_plan import R2_HOST
import github_writer_dispatch as gh
import issuer_journal as journal
import issuer_release as issuer
import job_delegation as jobs
import release_snapshot as rs
from supervised_install import canonical, digest
import writer_release as pins


class Issuer(unittest.TestCase):
    def setUp(self):
        f = self.fixture = import_module("test-release-snapshot").Sequence()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.private = f.journal / "issuer"
        self.private.mkdir(mode=0o700)
        self.enterContext(patch.multiple(journal, ROOT=self.private, _uid=os.geteuid))
        self.identity = {k: str(uuid4()) for k in ("cluster", "entity", "subject")}
        f.installed.update(self.identity, proof="c"*64, store=str(uuid4()),
                           accessors={name: f"auth_jwt_{i}" for i, name in enumerate(jobs.LANES)})
        self.enterContext(patch.multiple(pins, DELEGATION_SHA256=digest(f.installed),
                                        ISSUER_QUALIFICATION=f.installed["qualification"]))
        self.enterContext(patch.multiple(issuer, READ=lambda run, source: self.approval, GET=f.api.get))
        runtime = f.journal / "runtime"
        runtime.mkdir(mode=0o700)
        self.db = dict(host="pilot.psdb.cloud", user="pscale_api_pilot.abcdefghijkl", password="fixture")
        self.login = issuer.AdmissionLogin(self.db["host"], "abcdefghijkl", "pscale_api_pilot",
                                           lambda *_: dict(database=self.db), lambda *_: True)
        self.enterContext(patch.multiple(issuer, LOGIN=self.login, RUNTIME=runtime))
        self.create = self.enterContext(patch.object(issuer, "admit", return_value=True))
        self.remove = self.enterContext(patch.object(issuer.remove.PostgresPermit, "_request", return_value=True))
        self.enterContext(patch.object(gh.subprocess, "run")).return_value.returncode = 0

    def begin(self, op):
        f = self.fixture
        f.begin(op)
        source, installed, terms, deploy, *_ = f.args
        path = f.journal / op
        path.write_bytes(b"saved")
        path.chmod(0o600)
        plan = f.data["plan"] = sha256(path.read_bytes()).hexdigest()
        f.encode()
        terms = replace(terms, plan_sha256=plan)
        scope = digest(dict(source=source, delegation=digest(installed), inputs=vars(terms)))
        review = rs.Review(scope, deploy, 1, 2, digest(dict(f.data, source=source)), f.data["database"])
        fixture = import_module("test-github-writer-dispatch")
        pages = fixture.Fixture().pages
        number = fixture.RUN + int(op == "remove")
        target = f"actions/runs/{number}"
        pages[target] = pages.pop(fixture.RUN_PATH)
        pages[target].update(head_sha=source, id=number)
        pages[target + "/pending_deployments"] = pages.pop(fixture.RUN_PATH + "/pending_deployments")
        f.responses.update(pages)
        dispatch = gh.Dispatch(number, source, terms, gh.protected_environment(f.api.get))
        start = f.data["start"]
        window = dict(self.identity, start=start, end=start + 300, inventory="d"*64, deploy=deploy)
        approval = digest([jobs.proposal_for(dispatch, f.api.get, installed), window, installed])
        receipt = dict(run=str(number), source=source, operation=op, window=window, start=start, end=start+300,
                       cluster=installed["cluster"], store=installed["store"], proof=installed["proof"],
                       approval=approval)
        entity = installed["entity"]
        expiry = start + 120
        if op == "create":
            manifest = dict(account="cggeyr", slot="bgav8q", grant=pins.PILOT, effect=pins.PILOT,
                            plan_sha256=plan, monthly_quote_cents=2900, monthly_cap_cents=2900,
                            state_endpoint=f"https://{R2_HOST}", state_lineage=pins.PILOT, expires_at=expiry,
                            linode_label="prod-gw-bgav8q-01", linode_region="ap-southeast", linode_size="g6-standard-2",
                            writer=gh.HOSTED_WRITER, source="a"*40, deploy=deploy, resource_changes_sha256="a"*64,
                            backend_sha256="b"*64, configuration_sha256="c"*64,
                            creates=['module.gateway["bgav8q"].fixture'],
                            runners=dict(a=dict(uid=101, db_user="pscale_api_runnera"),
                                         b=dict(uid=102, db_user="pscale_api_runnerb")))
            settings = dict(staff_entity_id=entity, db_writer="pscale_api_writer", openbao_address=issuer.create.BAO,
                            deploy=deploy, plan_sha256=plan, quote=2900, cap=2900, runtime_sha=source)
            proof = canonical(gh.hosted_create_request(dispatch, f.api.get, manifest, manifest,
                                                       path, entity, checkout="fixture", nonce="e"*64))
            fields = issuer.reviewed_inputs(manifest, proof, settings, hostname=gh.HOSTED_WRITER, now=int(time.time()))
            self.inputs = dict(manifest=manifest, plan_receipt=dict(manifest), plan_path=path,
                               checkout="fixture", settings=settings)
            self.action = issuer.admit_create
        else:
            fields = dict(expires=expiry, plan_sha256=plan)
            proof = canonical(dict(operation="runner-canary-remove", removal=fields, staff_entity_id=entity,
                                   deploy=deploy, expires_at=expiry, request_sha256="e"*64))
            self.inputs = dict(observed=dict(effect=pins.PILOT, provider_id=1, state_lineage=pins.PILOT))
            self.action = issuer.admit_removal
            # Existing removal tests exercise footprint and prior-job validation.
            self.enterContext(patch.object(issuer.remove, "request", return_value=fields))
        key = dict(scope=scope, generation=1, pause_id=str(uuid4()), fence="e"*64)
        self.approval = issuer.Approval(dispatch, review, digest(receipt), sha256(proof).hexdigest(), digest(fields), key)
        self.args = dispatch, installed, receipt, proof

    def test_wrong_admission_user(self):
        self.begin("create")
        self.db["user"] = "pscale_api_other.abcdefghijkl"
        with self.assertRaises(RuntimeError):
            self.action(*self.args, **self.inputs)
        self.create.assert_not_called()
        self.assertFalse(any(issuer.RUNTIME.iterdir()))

    def test_removed_admission_access(self):
        self.begin("remove")
        with patch.object(issuer, "LOGIN", replace(self.login, current=lambda *_: False)):
            with self.assertRaises(RuntimeError):
                self.action(*self.args, **self.inputs)
        self.remove.assert_not_called()
        self.assertFalse(any(issuer.RUNTIME.iterdir()))

    def test_pair(self):
        for op in ("create", "remove"):
            self.begin(op)
            self.assertEqual(self.action(*self.args, **self.inputs), self.approval.admission_sha256)
            self.assertIsNone(pins._active.get())
            self.assertTrue((self.private / ("confirmed-" + op)).is_file())
            with self.assertRaises(FileExistsError):
                self.action(*self.args, **self.inputs)
        self.create.assert_called_once()
        self.remove.assert_called_once()

    def test_denied_before_sql(self):
        self.begin("remove")
        for invalid in (None, replace(self.approval, receipt_sha256="f"*64),
                        replace(self.approval, staff_sha256="1"*64),
                        replace(self.approval, admission_sha256="0"*64)):
            with patch.object(issuer, "READ", return_value=invalid), self.assertRaises(RuntimeError):
                self.action(*self.args, **self.inputs)
        with patch.object(issuer, "GET", None), self.assertRaises(RuntimeError):
            self.action(*self.args, **self.inputs)
        with patch.object(pins, "RELEASES", ((),)), self.assertRaises(RuntimeError):
            self.action(*self.args, **self.inputs)
        self.assertIsNone(pins._active.get())
        self.remove.assert_not_called()

    def test_wrong_sql_and_stale_review(self):
        self.begin("create")
        self.inputs["settings"]["db_writer"] = "pscale_api_other"
        with self.assertRaises(RuntimeError):
            self.action(*self.args, **self.inputs)
        self.create.assert_not_called()

    def test_lost_reply_stays_reserved_on_restart(self):
        self.begin("create")
        self.create.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.action(*self.args, **self.inputs)
        self.assertFalse((self.private / "confirmed-create").exists())
        reload(journal)
        with patch.multiple(journal, ROOT=self.private, _uid=os.geteuid), self.assertRaises(FileExistsError):
            self.action(*self.args, **self.inputs)
        self.create.assert_called_once()

    def test_stale_authority_after_reservation(self):
        self.begin("remove")
        def lose(*args):
            if (self.private / ("run-" + str(self.args[0].run))).exists():
                return replace(self.approval, key=dict(self.approval.key, generation=2))
            return self.approval
        with patch.object(issuer, "READ", side_effect=lose), self.assertRaises(RuntimeError):
            self.action(*self.args, **self.inputs)
        with self.assertRaises(FileExistsError):
            self.action(*self.args, **self.inputs)
        self.remove.assert_not_called()

    def test_operation_and_run_independently_exclusive(self):
        with journal.once("create", 123, {}, lambda: True):
            with self.assertRaises(FileExistsError), journal.once("create", 456, {}, lambda: True):
                self.fail("same operation, new run")
        with self.assertRaises(FileExistsError), journal.once("remove", 123, {}, lambda: True):
            self.fail("same run, new operation")

    def test_directory_replaced_before_statement(self):
        def replace_directory():
            self.private.rename(self.private.with_name("old"))
            self.private.mkdir(mode=0o700)
            return True
        with self.assertRaises(RuntimeError), journal.once("create", 123, {}, replace_directory):
            self.fail("directory swapped")

    def test_unsafe_or_partial_storage(self):
        self.begin("create")
        self.private.chmod(0o750)
        with self.assertRaises(RuntimeError):
            self.action(*self.args, **self.inputs)
        self.private.chmod(0o700)
        with patch.object(os, "fsync", side_effect=OSError), self.assertRaises(OSError):
            self.action(*self.args, **self.inputs)
        with self.assertRaises(FileExistsError):
            self.action(*self.args, **self.inputs)
        self.create.assert_not_called()

    def test_after_insert_uncertain_no_retry(self):
        self.begin("remove")
        def lost(*args, **kwargs):
            self.approval = None
            return True
        self.remove.side_effect = lost
        with self.assertRaises(RuntimeError):
            self.action(*self.args, **self.inputs)
        self.remove.assert_called_once()
        self.assertFalse((self.private / "confirmed-remove").exists())
        self.assertIsNone(pins._active.get())


if __name__ == "__main__":
    unittest.main()
