"""Network-free Runner B, actual supervisor release and durable readback."""
from dataclasses import asdict, replace
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
import json
import cloud_assignment as cloud
from unittest.mock import patch

import dispatch_fence as lock
import pilot_completion as pc
import runner_completion as runner
from pilot_completion import record, digest, canonical


class Pair(unittest.TestCase):
    def test_retained_completion(self):
        f = import_module("test-runner-completion").Completion()
        self.addCleanup(f.doCleanups)
        f.setUp()
        fence = import_module("test-dispatch-fence").Fence()
        self.addCleanup(fence.doCleanups)
        fence.setUp()
        # Provision a fresh fixture authority for the installed delegation.
        installed = dict(qualification="3"*64)
        pin = f.data["delegation"] = digest(installed)
        self.enterContext(patch.object(pc.writer_release, "DELEGATION_SHA256", pin))
        trust = cloud.cloud_jobs.Identity("a"*64,"b"*64,"c"*64,b"d"*32,b"e"*32,pin)
        self.enterContext(patch.object(cloud.cloud_jobs, "IDENTITY", trust))
        pins = {lane:"sha256:"+str(i)*64 for i,lane in enumerate(cloud.cloud_jobs.LANES,1)}
        jobs = {lane:lane+"-uid" for lane in pins}
        self.enterContext(patch.object(cloud.cloud_responder, "REGISTRY", digest([trust.inventory,pins])))
        registry = digest([trust.inventory,pins,jobs,pin])
        self.enterContext(patch.object(cloud.cloud_invoke, "REGISTRY", registry))
        def audit(challenge):
            if "prior_completion" in challenge:
                challenge.update(no_intervening_admin=True, no_intervening_pilot=True)
            return fence.sign(challenge)
        args = (Path(self.enterContext(TemporaryDirectory())), fence.control, pin, fence.args[-1])
        lock.provision(*args, targets=("pilot","separate"))
        authority = lock.Authority(*args)
        journal = Path(self.enterContext(TemporaryDirectory()))
        archive = {}
        supervisor = pc.Supervisor(authority, archive.__getitem__, audit)
        previous = None
        for op in ("create", "remove"):
            create = op == "create"
            job = f.job if create else replace(f.job, run=22, source="c"*40,
                inputs=replace(f.job.inputs, operation=op, plan_sha256="8"*64))
            order = dict(source=job.source, delegation=pin, inputs=asdict(job.inputs))
            run = str(job.run)
            receipt = dict(f.data["receipt"], run=run, operation=op, source=job.source)
            service = SimpleNamespace(journal=journal, observation=lambda key, job: proof,
                installed=installed, pins=pins, jobs=jobs, directory=journal, retired=lambda *a: True)
            owner = pc.Owner(service, runner.bound, supervisor.committed)
            if previous:
                self.assertTrue(owner.previous_verified(previous))
            if not create:
                with authority.exclusive(pin, "a"*64, target="separate") as other:
                    self.assertTrue(other.check())
                self.assertTrue(authority.release(other.attempt, "d"*64, fence.sign))
            with authority.exclusive(pin, digest(order)) as lease:
                attempt = lease.attempt
                key = pc._key(attempt)
                record(journal, "dispatch-" + op, dict(key=key, run=run, order=order,
                                                     review="d"*64, environment=asdict(job.environment)))
                record(journal,"intent-"+op,dict(order=order,key=key))
                record(journal,"release-"+op,dict(order=order,release="a"*64))
                context = cloud._context(service, job)
                if create:
                    for lane in pins:
                        prefix = "cloud-create-" + lane + "-"
                        parent = cloud.cloud_jobs.PARENT
                        accepted = dict(registry=registry, scope=digest(asdict(job)), lane=lane,
                            operation=op, run=job.run, uid=lane+"-uid", provider_operation=parent+"/operations/op",
                            name=parent+"/jobs/writer-"+lane+"/executions/writer-"+lane+"-create")
                        record(journal,prefix+"intent",cloud._check(accepted,job,lane))
                        record(journal,prefix+"received",accepted)
                        record(journal,prefix+"accepted",accepted)
                        record(journal,prefix+"assignment",context)
                else:
                    cloud._previous(owner, job, context)
                proof = dict(key=key, run=run, receipt=digest(receipt), order=order,
                    provider_id=92, credentials=digest(run), created=digest(f.data["plan_receipt"]),
                    channels=sorted(["github","issuer",*pc.SERVICES]), gateway_used=False,
                    independent_cleanup=True, all_signed_out=True, cumulative_audit=True,
                    provider_credentials_revoked=True, pending=[], uncertain=[], provider_present=create,
                    state_verified=True, success=True, effect=f.data["admission"]["effect_id"])
                for prefix in ("reserved-", "watching-", "staged-", "retired-"):
                    record(journal, prefix + run, receipt)
                if create:
                    f.data["key"] = key
                    f.order = runner._bind(f.cfg)[1]
                    with self.assertRaises(RuntimeError):
                        runner.bound(b"{}")
                    f.acquire.assert_not_called()
                self.assertEqual(owner.observation(key, job), proof)
                observed = dict(key, run=run, order=order, effect=f.data["admission"]["effect_id"],
                    plan=job.inputs.plan_sha256, proof=digest(proof), provider_id=92,
                    credentials=digest(run), created=digest(f.data["plan_receipt"]))
                record(journal, "observed-" + op, observed)
                self.assertTrue(owner.finish(key, digest(observed)))
                with self.assertRaises(FileNotFoundError):
                    owner.evidence(op)
                record(journal, "complete-" + op, observed)
                archive[op] = canonical(owner.evidence(op))
            with self.assertRaises(RuntimeError):
                supervisor.committed(archive[op])
            with self.assertRaises(RuntimeError), authority.exclusive(pin, digest(order)):
                self.fail("unresolved attempt reopened")
            with patch.object(supervisor, "observer", return_value=(b"wrong",b"denied")):
                with self.assertRaises(RuntimeError):
                    supervisor.release(attempt, op)
            damaged = json.loads(archive[op])
            damaged["observed"]["proof"] = "f"*64
            with self.assertRaises(RuntimeError):
                pc._validate(damaged, op, pin)
            if create:
                damaged = json.loads(archive[op])
                damaged["runner"]["confirmed"] = "0"*64
                with self.assertRaises(RuntimeError):
                    pc._validate(damaged, op, pin)
            else:
                with self.assertRaises(RuntimeError):
                    lock.Authority(*args).release(attempt,digest(json.loads(archive[op])),fence.sign)
                with patch.object(supervisor, "observer", fence.sign), self.assertRaises(RuntimeError):
                    supervisor.release(attempt, op)
            self.assertTrue(supervisor.release(attempt, op))
            supervisor = pc.Supervisor(lock.Authority(*args), archive.__getitem__, audit)
            self.assertTrue(supervisor.committed(archive[op]))
            previous = observed
        f.claim.assert_called_once()
        self._rejected_pair(args, fence.sign, 2)

    def _rejected_pair(self, args, sign, expected):
        authority = lock.Authority(*args)
        with self.assertRaises(RuntimeError), authority.exclusive(args[2], "e"*64):
            self.fail("invalid pilot lease admitted")
        with authority.transaction() as (db, _):
            self.assertEqual(db.execute("SELECT count(*) FROM attempts WHERE target='pilot'").fetchone(),
                             (expected,))
            self.assertEqual(db.execute("SELECT count(*) FROM attempts WHERE released IS NULL").fetchone(),
                             (0,))
        with authority.exclusive(args[2], "1"*64, target="separate") as other:
            self.assertTrue(other.check())
        self.assertTrue(authority.release(other.attempt, "2"*64, sign))
        with authority.exclusive(args[1]) as recovery:
            self.assertTrue(recovery.check())
        self.assertTrue(authority.release(recovery.attempt, "3"*64, sign))

    def test_pause_changed_before_second(self):
        f = import_module("test-dispatch-fence").Fence()
        self.addCleanup(f.doCleanups)
        f.setUp()
        with f.authority.exclusive(f.pin, "a"*64) as lease:
            self.assertTrue(lease.check())
        self.assertTrue(f.authority.release(lease.attempt, "9"*64, f.sign))
        with f.authority.exclusive(f.control) as recovery:
            self.assertNotEqual(recovery.pause_id, lease.pause_id)
        self.assertTrue(f.authority.release(recovery.attempt, "3"*64, f.sign))
        self._rejected_pair(f.args, f.sign, 1)
