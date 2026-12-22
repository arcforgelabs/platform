"""Disabled independent release reader for each GitHub process.

READ(run_id, source) must authenticate the matching owner review and original
dispatch receipt independently. GET must authenticate repo readback. Neither
capability comes from the event, job output, checkout data or custody.
Only public installation digests are needed here.
"""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import time

import github_writer_dispatch as gh
from install_service import require
import release_snapshot as rs
from supervised_install import digest
import writer_release as pins

READ = GET = None


@dataclass(frozen=True)
class Approval:
    dispatch: gh.Dispatch
    review: rs.Review


def configure_job(env):
    """Called once at process startup. Only trusted installation code can select READ."""
    global GET, READ
    token = env.pop("WRITER_EVIDENCE_TOKEN", None)
    import dispatch_channel
    approved = READ
    if dispatch_channel.INSTALLATION is not None:
        require(READ is GET is None and not pins.RELEASES and not pins.VERIFY_LOGINS)
        identity(env, env["GITHUB_JOB"])
        approved = dispatch_channel.installed_reader(env)
    if approved is None:
        require(GET is None)
        return
    require(callable(approved) and GET is None and env.get("OPERATION") in ("create", "remove"))
    from github_evidence import reader
    github = reader(token)
    require(callable(github))
    READ, GET = approved, github


def static_mode():
    """Select by installed capabilities only. Never recover from a reader error."""
    if READ is None and GET is None:
        return True
    require(callable(READ) and callable(GET) and not pins.RELEASES and not pins.VERIFY_LOGINS
            and pins.REMOVAL_DATABASE_SHA256 is pins.REMOVAL_OBSERVATION_SHA256 is None)
    return False


def static_check(env):
    require(static_mode() and pins._active.get() is None and env["OPERATION"] in ("create", "remove"))
    return pins.check(env["GRANT"], env["PLAN_SHA256"], env["OPERATION"], env["COMPUTE"], time.time(),
                      probe=env.get("PROBE_SHA256", ""), probe_end=env.get("PROBE_END", ""))


def identity(env, job):
    require(job in ("release", "writer") and env["GITHUB_JOB"] == job
            and env["GITHUB_REPOSITORY"] == gh.REPOSITORY
            and env["GITHUB_WORKFLOW_REF"] == f"{gh.REPOSITORY}/{gh.WORKFLOW_PATH}@refs/heads/main"
            and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
            and env["GITHUB_RUN_ATTEMPT"] == "1" and env["RUNNER_ENVIRONMENT"] == "github-hosted"
            and gh.matches(gh.RUN_ID, env["GITHUB_RUN_ID"]) and gh.matches(gh.SOURCE, env["GITHUB_SHA"])
            and env["GITHUB_SHA"] == env["GITHUB_WORKFLOW_SHA"]
            and env["OPERATION"] in ("create", "remove") and env["COMPUTE"] == "github"
            and env["GRANT"] == pins.PILOT)
    terms = gh.WriterInputs(env["GRANT"], env["PLAN_SHA256"], env["OPERATION"], env["COMPUTE"],
                            env.get("PROBE_SHA256", ""), env.get("PROBE_END", ""))
    return int(env["GITHUB_RUN_ID"]), env["GITHUB_SHA"], terms


def active(dispatch):
    workflow = GET("actions/workflows/" + gh.WORKFLOW)
    run = GET(f"actions/runs/{dispatch.run}")
    require(gh.positive_int(workflow["id"]) and workflow["state"] == "active"
            and run["workflow_id"] == workflow["id"] and run["path"] == workflow["path"] == gh.WORKFLOW_PATH
            and gh.platform_repository(run["repository"]) and gh.platform_repository(run["head_repository"])
            and run["head_branch"] == "main" and run["head_sha"] == dispatch.source
            and run["event"] == "workflow_dispatch" and run["id"] == dispatch.run
            and type(run["run_attempt"]) is int and run["run_attempt"] == 1
            and run["status"] == "in_progress" and run["conclusion"] is None
            and gh.protected_environment(GET) == dispatch.environment)


@contextmanager
def bind(env, job):
    require(pins._active.get() is None)
    if static_mode():
        static_check(env)
        yield None
        return
    run, source, terms = identity(env, job)
    approved = READ(run, source)
    require(type(approved) is Approval and type(approved.dispatch) is gh.Dispatch
            and type(approved.review) is rs.Review)
    dispatch, review = approved.dispatch, approved.review
    proof = digest(asdict(approved))
    scope = digest(dict(source=source, delegation=pins.DELEGATION_SHA256, inputs=asdict(terms)))
    require(gh.positive_int(dispatch.run) and dispatch.run == run and dispatch.source == source
            and dispatch.inputs == terms and review.scope == scope)
    active(dispatch)
    snapshot = rs.reviewed(GET, source, rs.PUBLIC_PINS, terms, review.deploy, review.pull,
                           review.ci_run, review.reviewed_sha256)
    require(snapshot.database == review.database)

    class Worker:
        open = github = worker = True
        api = None
        release = snapshot
        RELEASES = ((pins.PILOT, snapshot.plan, snapshot.operation, "github", snapshot.deploy,
                     snapshot.qualification, snapshot.start, snapshot.end),)
        REMOVAL_DATABASE_SHA256 = snapshot.database
        REMOVAL_OBSERVATION_SHA256 = snapshot.observation

        def check(self, grant, plan, operation, compute, now):
            require(not static_mode() and pins.current(source, dispatch=dispatch) is self
                    and identity(env, job) == (run, source, terms)
                    and gh.WriterInputs(grant, plan, operation, compute) == terms)
            fresh = READ(run, source)
            require(type(fresh) is Approval and digest(asdict(fresh)) == proof
                    and digest(asdict(snapshot)) == review.reviewed_sha256)
            active(dispatch)
            rs._main(GET, source)
            return snapshot.check(source, rs.PUBLIC_PINS, terms, review.deploy, time.time())

    worker = Worker()
    worker.job = dispatch
    token = pins._active.set(worker)
    try:
        worker.check(terms.grant, terms.plan_sha256, terms.operation, terms.compute, time.time())
        yield worker
    finally:
        worker.open = False
        pins._active.reset(token)


def preflight(env):
    if static_mode():
        return static_check(env)
    with bind(env, env["GITHUB_JOB"]) as worker:
        return worker.release.qualification
