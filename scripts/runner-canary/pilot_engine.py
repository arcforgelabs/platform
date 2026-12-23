"""Single create and subsequent removal on the independent dispatch host.

Private journal and exclusive service are installation inputs. There is no
workflow-controlled path, alternate compute, replay or CLI. Uncertain attempts
remain reserved, including transport loss before the run number is known.
"""
from contextlib import ExitStack
from dataclasses import asdict
import json
import time
from uuid import UUID

from github_writer_dispatch import DISPATCH_PATH, REPOSITORY, SOURCE, WriterInputs
from hosted_admission import dispatch_create
from hosted_removal import dispatch_remove
from install_service import record, require
from job_delegation import PILOT, SERVICES, stage
from supervised_install import canonical, digest
import writer_release


def read(journal, name):
    return json.loads((journal / name).read_bytes())


def dispatch(service, installed, source, operation, plan, inputs, approval):
    return _dispatch(service, installed, source, operation, plan, inputs, approval, False)


def dispatch_reviewed(service, installed, source, operation, plan, inputs, approval):
    """Reviewed transport entry. Live use still requires pinned installation and approval."""
    return _dispatch(service, installed, source, operation, plan, inputs, approval, True)


def _dispatch(service, installed, source, operation, plan, inputs, approval, reviewed):
    """One persistent namespace for this pilot, independent of source, plan or generation."""
    pin = digest(installed)
    require(operation in ("create", "remove") and pin == writer_release.DELEGATION_SHA256
            and installed["qualification"] == writer_release.ISSUER_QUALIFICATION and SOURCE.fullmatch(source))
    terms = WriterInputs(PILOT, plan, operation, "github")
    order = dict(source=source, delegation=pin, inputs=asdict(terms))
    scope = digest(order)
    journal = service.journal
    # Refuse known duplicates before acquiring a durable slot. The exclusive
    # create before POST still closes the concurrent submission race.
    if (journal / ("intent-" + operation)).exists():
        raise FileExistsError("dispatch already reserved")
    if operation == "remove":
        require((journal / "complete-create").is_file())
    require(service.approved(scope, approval) is True)
    if reviewed:
        if (journal / ("release-" + operation)).exists():
            raise FileExistsError("release already reserved")
        import release_snapshot
        with release_snapshot.owner(service, installed, source, terms, scope, inputs) as binding:
            return _execute(service, installed, order, terms, inputs, approval, binding)
    require(writer_release.current(source) is writer_release)
    return _execute(service, installed, order, terms, inputs, approval, writer_release)


def _execute(service, installed, order, terms, inputs, approval, release):
    source, pin, scope = order["source"], order["delegation"], digest(order)
    operation, plan, journal = terms.operation, terms.plan_sha256, service.journal
    release.check(PILOT, plan, operation, "github", time.time())
    with service.exclusive(pin, scope) as fence, ExitStack() as admission_stack:
        require(fence.check() is True and type(fence.generation) is int and fence.generation > 0
                and UUID(fence.pause_id).int and str(UUID(fence.pause_id)) == fence.pause_id)
        key = dict(scope=scope, generation=fence.generation, pause_id=fence.pause_id, fence=fence.identity)
        require(type(key["fence"]) is str and key["fence"])
        if operation == "remove":
            prior = read(journal, "complete-create")
            require(prior["order"]["delegation"] == pin and prior["run"] == inputs["observed"]["run"]
                    and prior["effect"] == inputs["observed"]["effect"]
                    and prior["provider_id"] == inputs["observed"]["provider_id"]
                    and prior["created"] == digest(inputs["created"])
                    and prior["generation"] < key["generation"] and prior["pause_id"] == key["pause_id"]
                    and prior["plan"] == inputs["created"]["plan_sha256"] != plan
                    and service.previous_verified(prior) is True)
        else:
            require(not (journal / "intent-remove").exists())
        sent = False
        admission = None

        def current():
            require(fence.identity == key["fence"] and fence.generation == key["generation"]
                    and fence.pause_id == key["pause_id"] and fence.check() is True and digest(installed) == pin)

        class Bound:
            get = staticmethod(service.api.get)

            @staticmethod
            def post(path, body):
                nonlocal sent, admission
                require(not sent and path == DISPATCH_PATH and canonical(body) == canonical(terms.dispatch_body()))
                sent = True
                require(service.api.get("commits/main")["sha"] == source)
                release.check(PILOT, plan, operation, "github", time.time())
                current()
                if release is not writer_release:
                    import cloud_listener
                    admission = admission_stack.enter_context(cloud_listener.preflight(service, key, operation))
                    current()
                    release.claim()
                    admission()
                    current()
                record(journal, "intent-" + operation, dict(order=order, key=key))
                require(service.consume(key, approval) is True)
                require(service.api.get("commits/main")["sha"] == source)
                current()
                release.check(PILOT, plan, operation, "github", time.time())
                if release is not writer_release:
                    admission()
                    current()
                return service.api.post(DISPATCH_PATH, terms.dispatch_body())

        if operation == "create":
            require(set(inputs) == {"manifest", "receipt", "settings"})
            job = dispatch_create(Bound(), source, **inputs)
        else:
            require(set(inputs) == {"created", "observed", "saved", "state", "inspect_saved"})
            api = Bound()
            if release is not writer_release:
                release.api = api
            job = dispatch_remove(api, source, installed=installed, journal=journal, **inputs)
        current()
        run = str(job.run)
        require(sent and job.inputs == terms and job.source == source)
        result = dict(key=key, run=run, order=order)
        if release is not writer_release:
            result.update(environment=asdict(job.environment), review=release.owner_review)
        record(journal, "dispatch-" + operation, result)
        if operation == "remove":
            require(run != prior["run"])
        if release is not writer_release:
            release.job = job
        service.await_pending(key, job)
        current()
        window, approved = service.window(key, job)
        require(service.window_verified(key, job, digest(window), approved) is True)
        current()

        try:
            with ExitStack() as stack:
                workers = service if release is writer_release else None

                def send(lane, claims, receipt):
                    nonlocal workers
                    current()
                    if workers is None:
                        # The reservation now exists. Bind the exact supervised dispatch
                        # before invoking the first worker, with no reviewed fallback.
                        import cloud_listener
                        require(lane == "cleanup")
                        workers = stack.enter_context(cloud_listener.lifecycle(service, key, job, receipt, admission))
                        current()
                    result = workers.exchange(key, lane, claims, receipt)
                    current()
                    return result

                removal = {k: inputs[k] for k in ("created", "observed")} if operation == "remove" else None
                receipt = stage(job, service.api.get, window, installed, approved, journal,
                                lambda claims, row: send("cleanup", claims, row), send, removal=removal)
                current()
                require(workers is not None)
                if release is not writer_release:
                    record(journal, "retirement-intent-" + run, dict(key=key, receipt=digest(receipt)))
                workers.await_retirement(key, job, digest(receipt))
            current()
            for prefix in ("reserved-", "watching-", "staged-", "retired-"):
                require(digest(read(journal, prefix + run)) == digest(receipt))
            require(not any((journal / (p + run)).exists() for p in ("uncertain-", "reconcile-")))
            if release is not writer_release:
                record(journal, "retirement-confirmed-" + run, dict(key=key, receipt=digest(receipt)))
        except BaseException:
            if release is not writer_release and not (journal / ("uncertain-" + run)).exists():
                record(journal, "reconcile-" + run, dict(key=key, run=run))
            raise
        proof = service.observation(key, job)
        require(type(proof["provider_id"]) is int and proof["provider_id"] > 0)
        credentials = service.credential_context(key)
        require(type(credentials) is str and len(credentials) == 64)
        if operation == "remove":
            require(proof["provider_id"] == prior["provider_id"] and credentials != prior["credentials"])
        created = digest(inputs["receipt"]) if operation == "create" else prior["created"]
        expected = dict(key=key, run=run, receipt=digest(receipt), order=order,
                        provider_id=proof["provider_id"], credentials=credentials, created=created,
                        channels=sorted(["github", "issuer", *SERVICES]), gateway_used=False,
                        independent_cleanup=True, all_signed_out=True, cumulative_audit=True,
                        provider_credentials_revoked=True, pending=[], uncertain=[],
                        provider_present=operation == "create", state_verified=True, success=True,
                        effect=inputs["manifest"]["effect"] if operation == "create" else prior["effect"])
        require(canonical(proof) == canonical(expected) and service.authenticated(digest(expected)) is True)
        current()
        complete = dict(key, run=run, order=order, effect=expected["effect"], plan=plan, proof=digest(expected),
                        provider_id=proof["provider_id"], credentials=credentials, created=created)
        record(journal, "observed-" + operation, complete)
        current()
        require(service.finish(key, digest(complete)) is True)
        record(journal, "complete-" + operation, complete)
        return f"https://github.com/{REPOSITORY}/actions/runs/{run}"
