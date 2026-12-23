"""Disabled per-operation source data. No CLI, transport, mutable globals or dispatch.

Only the existing independent dispatch service supplies authenticated repo
reads, installation, private journal and exact locally approved terms. It must
keep its existing fence, approval consumption and intent-before-POST protocol.
This additional reservation is never a substitute for any of those gates.
"""
import base64
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
import time

import github_writer_dispatch as gh
import writer_release
from install_service import record, require
from supervised_install import canonical, digest
from writer_release import PILOT, _active, _check, current

PATH = "scripts/runner-canary/pilot-release.json"
CI = ".github/workflows/ci.yml"
PUBLIC_PINS = object()


@dataclass(frozen=True)
class Release:
    source: str
    delegation: str
    operation: str
    plan: str
    deploy: int
    qualification: str
    start: int
    end: int
    database: str | None
    observation: str | None

    def check(self, source, installed, terms, deploy, now):
        if installed is PUBLIC_PINS:
            require(not writer_release.RELEASES and not writer_release.VERIFY_LOGINS
                    and writer_release.REMOVAL_DATABASE_SHA256 is writer_release.REMOVAL_OBSERVATION_SHA256 is None
                    and gh.matches(gh.SHA256, self.delegation) and self.delegation == writer_release.DELEGATION_SHA256
                    and self.qualification == writer_release.ISSUER_QUALIFICATION)
        else:
            require(self.delegation == digest(installed) and self.qualification == installed["qualification"])
        require(gh.matches(gh.SOURCE, source) and source == self.source
                and type(terms) is gh.WriterInputs and terms.operation in ("create", "remove")
                and terms.compute == "github" and terms.grant == PILOT
                and gh.positive_int(deploy) and gh.positive_int(self.deploy) and deploy == self.deploy
                and gh.matches(gh.SHA256, self.plan))
        if terms.operation == "create":
            require(self.database is None and self.observation is None)
        row = (PILOT, self.plan, self.operation, "github", self.deploy, self.qualification, self.start, self.end)
        return _check(terms.grant, terms.plan_sha256, terms.operation, terms.compute, now, "", "",
                      (row,), (), self.qualification, self.delegation, self.database, self.observation)


def _main(get, source):
    branch = get("branches/main")
    require(branch["name"] == "main" and branch["protected"] is True
            and branch["commit"]["sha"] == source == get("commits/main")["sha"])


def reviewed(get, source, installed, terms, deploy, pull, ci_run, reviewed_sha256):
    """Read a dedicated merged single-file PR at the exact current main.

    The PR and CI run IDs and digest of the reviewed full snapshot (including
    the merge SHA) come from the trusted independent review receipt. Never
    derive those arguments from the worker or the fetched document. No untrusted source code is imported.
    """
    require(gh.matches(gh.SOURCE, source) and gh.positive_int(pull) and gh.positive_int(ci_run))
    _main(get, source)
    pr = get(f"pulls/{pull}")
    require(pr["number"] == pull and pr["merged"] is True and pr["merge_commit_sha"] == source
            and pr["base"]["ref"] == "main" and pr["changed_files"] == 1
            and all(gh.platform_repository(pr[k]["repo"]) for k in ("head", "base")))
    ci = get(f"actions/runs/{ci_run}")
    require(ci["id"] == ci_run and ci["head_sha"] == source and ci["head_branch"] == "main"
            and ci["event"] == "push" and ci["path"] == CI and ci["name"] == "CI"
            and ci["status"] == "completed" and ci["conclusion"] == "success"
            and gh.platform_repository(ci["repository"]) and gh.platform_repository(ci["head_repository"]))
    change, = get(f"pulls/{pull}/files")
    file = get(f"contents/{PATH}?ref={source}")
    require(file["path"] == PATH == change["filename"] and file["type"] == "file"
            and change["status"] in ("added", "modified") and gh.matches(gh.SOURCE, file["sha"])
            and file["sha"] == change["sha"] and file["encoding"] == "base64"
            and 0 < file["size"] <= 2048 and len(file["content"]) <= 3000)
    raw = base64.b64decode(file["content"].replace("\n", ""), validate=True)
    data = json.loads(raw)
    require(len(raw) == file["size"] and raw == canonical(data) + b"\n" and "source" not in data)
    release = Release(source=source, **data)
    require(gh.matches(gh.SHA256, reviewed_sha256) and digest(asdict(release)) == reviewed_sha256)
    _main(get, source)
    release.check(source, installed, terms, deploy, time.time())
    return release


def reserve(service, source, installed, terms, deploy, pull, ci_run, reviewed_sha256, *, observed=None, database=None):
    """One irreversible reservation per operation, within the existing lease.

    Call only from the dispatch owner after its local approval checks. A crash
    leaves a hold. Never use this operation to reissue an unresolved job.
    """
    get = service.api.get
    release = reviewed(get, source, installed, terms, deploy, pull, ci_run, reviewed_sha256)
    journal = service.journal
    op = terms.operation
    require(not (journal / ("intent-" + op)).exists())
    if op == "create":
        require(observed is database is None and not (journal / "intent-remove").exists())
    else:
        first = json.loads((journal / "release-create").read_bytes())
        prior = json.loads((journal / "complete-create").read_bytes())
        require(service.previous_verified(prior) is True and prior["order"] == first["order"]
                and first["order"]["source"] != source and first["order"]["delegation"] == release.delegation
                and first["order"]["inputs"]["operation"] == "create" and prior["plan"] != release.plan
                and prior["run"] == observed["run"] and prior["provider_id"] == observed["provider_id"]
                and prior["effect"] == observed["effect"] and observed["retired"] is True
                and digest(observed) == release.observation and database == release.database)
    order = dict(source=source, delegation=release.delegation, inputs=asdict(terms))
    require(gh.matches(gh.SHA256, reviewed_sha256) and digest(asdict(release)) == reviewed_sha256)
    _main(get, source)
    release.check(source, installed, terms, deploy, time.time())
    record(journal, "release-" + op, dict(order=order, release=digest(asdict(release))))
    return release


@dataclass(frozen=True)
class Review:
    """Private, authenticated owner record selected by order digest only."""
    scope: str
    deploy: int
    pull: int
    ci_run: int
    reviewed_sha256: str
    database: str | None


@contextmanager
def owner(service, installed, source, terms, scope, inputs):
    """Private engine adapter. The service is trusted installation code."""
    require(_active.get() is None and digest(installed) == writer_release.DELEGATION_SHA256
            and installed["qualification"] == writer_release.ISSUER_QUALIFICATION
            and not writer_release.RELEASES and not writer_release.VERIFY_LOGINS
            and writer_release.REMOVAL_DATABASE_SHA256 is writer_release.REMOVAL_OBSERVATION_SHA256 is None)
    order = dict(source=source, delegation=digest(installed), inputs=asdict(terms))
    require(scope == digest(order))
    receipt = service.reviewed_release(scope)
    require(type(receipt) is Review and gh.matches(gh.SHA256, receipt.scope) and receipt.scope == scope)
    args = (source, installed, terms, receipt.deploy, receipt.pull, receipt.ci_run, receipt.reviewed_sha256)
    snapshot = reviewed(service.api.get, *args)
    require(snapshot.database == receipt.database)
    if terms.operation == "create":
        require(gh.positive_int(inputs["manifest"]["deploy"]) and gh.positive_int(inputs["settings"]["deploy"])
                and inputs["manifest"]["deploy"] == inputs["settings"]["deploy"] == receipt.deploy
                and inputs["settings"]["runtime_sha"] == source)
    else:
        require(digest(inputs["observed"]) == snapshot.observation)

    class Binding:
        owner_review = digest(asdict(receipt))
        open = True
        api = job = None
        release = snapshot
        RELEASES = ((PILOT, snapshot.plan, snapshot.operation, "github", snapshot.deploy,
                     snapshot.qualification, snapshot.start, snapshot.end),)
        REMOVAL_OBSERVATION_SHA256 = snapshot.observation

        def check(self, grant, plan, operation, compute, now, *, probe="", probe_end=""):
            require(current(source) is self and service.reviewed_release(scope) == receipt
                    and terms == gh.WriterInputs(grant, plan, operation, compute, probe, probe_end)
                    and digest(asdict(snapshot)) == receipt.reviewed_sha256)
            return snapshot.check(source, installed, terms, receipt.deploy, now)

        def claim(self):
            require(current(source) is self and service.reviewed_release(scope) == receipt)
            require(reserve(service, *args, observed=inputs.get("observed"), database=receipt.database) == snapshot)

    binding = Binding()
    token = _active.set(binding)
    try:
        yield binding
    finally:
        binding.open = False
        _active.reset(token)
