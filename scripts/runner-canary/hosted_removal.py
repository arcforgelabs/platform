"""Private issuer and runner boundaries. No release or live transport by default."""
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
import time

import pilot_removal
import writer_release
from supervised_install import digest as installation_digest
from github_plan import metadata, oidc_url
from github_writer import AUDIENCE, database_identity, job_identity, pg_environment
from github_writer_dispatch import (
    DISPATCH_PATH, SOURCE, WORKFLOW_PATH, WriterInputs, bind_dispatch, platform_repository,
    protected_environment, verify_pending,
)
from pilot_removal import digest, require
from removal_permit import RemovalPermit
from staff_approval import CONFIG
from writer import PostgresPermit
from writer_release import PILOT


def prior_job(created, observed, installed, journal, *, source=None):
    """Only the independent issuer can read the append-only job journal."""
    from writer_release import current as release_for
    require(digest(observed) == release_for(source).REMOVAL_OBSERVATION_SHA256)
    run = observed["run"]
    require(re.fullmatch("[1-9][0-9]{0,19}", run) and observed["retired"] is True
            and observed["status"] == "completed" and observed["create_receipt"] == digest(created)
            and created["grant"] == observed["grant"] == PILOT)
    entries = [json.loads((journal / (prefix + run)).read_bytes())
               for prefix in ("reserved-", "watching-", "staged-", "retired-")]
    previous = entries[0]
    require(all(digest(entry) == digest(previous) for entry in entries)
            and previous["operation"] == "create" and previous["run"] == run
            and all(previous[k] == installed[k] for k in ("proof", "cluster", "store"))
            and all(flag + run not in {p.name for p in journal.iterdir()}
                    for flag in ("uncertain-", "reconcile-")))
    staff = observed["staff_request"]
    require(staff["github_run_id"] == run and staff["github_workflow_sha"] == previous["source"]
            and type(staff["github_run_attempt"]) is int and staff["github_run_attempt"] == 1
            and staff["github_workflow"] == WORKFLOW_PATH and staff["github_operation"] == "create"
            and staff["github_compute"] == "github")
    return previous


def current(plan, expires, *, dispatch=None):
    release = writer_release if dispatch is None else writer_release.current(dispatch.source, dispatch=dispatch)
    require(release is writer_release or getattr(release, "worker", False) is True
            or getattr(release, "issuer", False) is True)
    now = time.time()
    release.check(PILOT, plan, "remove", "github", now)
    require(type(expires) is int and now < expires <= min(now + 300, release.RELEASES[0][7]))
    return release


def dispatch_remove(api, source, *, created, observed, installed, journal, saved, state, inspect_saved):
    """Single attended dispatch only. An ambiguous response requires reconciliation."""
    require(SOURCE.fullmatch(source) and api.get("commits/main")["sha"] == source
            and installation_digest(installed) == observed["delegation"] == writer_release.DELEGATION_SHA256)
    prior_job(created, observed, installed, journal, source=source)
    terms = WriterInputs(PILOT, sha256(saved).hexdigest(), "remove", "github")
    require(terms.plan_sha256 != created["plan_sha256"])
    pilot_removal.footprint(created, observed, state, inspect_saved(saved))
    environment = protected_environment(api.get)
    from writer_release import current as release_for
    release_for(source, api=api).check(PILOT, terms.plan_sha256, "remove", "github", time.time())
    body = terms.dispatch_body()
    response = api.post(DISPATCH_PATH, body)
    return bind_dispatch(body, response, expected=terms, source=source, environment=environment)


def request(dispatch, get, *, created, observed, installed, journal, state, plan,
            saved, inspect_saved, expires):
    """Build the private request for a separate Staff decision, never approval."""
    current(dispatch.inputs.plan_sha256, expires, dispatch=dispatch)
    _, result = _inspected(dispatch, get, created, observed, installed, journal, state, plan,
                           saved, inspect_saved, expires)
    current(dispatch.inputs.plan_sha256, expires, dispatch=dispatch)
    return result


def previous_run(dispatch, get, run, source):
    require(re.fullmatch("[1-9][0-9]{0,19}", run) and run != str(dispatch.run))
    first = get("actions/runs/" + run)
    require(str(first["id"]) == run != str(dispatch.run)
            and first["head_sha"] == source and first["head_branch"] == "main"
            and first["path"] == WORKFLOW_PATH and first["event"] == "workflow_dispatch"
            and first["workflow_id"] == get("actions/runs/" + str(dispatch.run))["workflow_id"]
            and platform_repository(first["repository"]) and platform_repository(first["head_repository"])
            and type(first["run_attempt"]) is int and first["run_attempt"] == 1
            and first["status"] == "completed" and first["conclusion"] == "success")


def _inspected(dispatch, get, created, observed, installed, journal, state, plan, saved, inspect_saved, expires):
    """Evidence only. Both callers enforce a current reviewed release before and after."""
    delegation = installation_digest(installed)
    require(delegation == writer_release.DELEGATION_SHA256)
    terms = dispatch.inputs
    require(terms.operation == "remove" and terms.compute == "github" and terms.grant == PILOT
            and terms.plan_sha256 == sha256(saved).hexdigest() != created["plan_sha256"]
            and observed["delegation"] == delegation and re.fullmatch("[a-f0-9]{64}", delegation))
    previous = prior_job(created, observed, installed, journal, source=dispatch.source)
    require(get("commits/main")["sha"] == dispatch.source)
    verify_pending(dispatch, get)
    previous_run(dispatch, get, observed["run"], previous["source"])
    require(digest(inspect_saved(saved)) == digest(plan))
    footprint = pilot_removal.footprint(created, observed, state, plan)
    require(observed["staff_request"]["github_environment_id"] == dispatch.environment.id
            and observed["staff_request"]["github_environment_revision"] == dispatch.environment.updated_at)
    return previous, dict(operation="remove", grant=PILOT, run=str(dispatch.run), source=dispatch.source,
                environment=dispatch.environment.id, observed=digest(observed), delegation=delegation,
                plan_sha256=terms.plan_sha256, footprint=footprint, expires=expires)


def admit_once(dispatch, get, *, approved, verify_staff, **inputs):
    """Independent issuer only. Reconcile a lost SQL response, never retry or upsert."""
    approval = digest(approved)
    owner = writer_release.current(dispatch.source, dispatch=dispatch)
    require(owner is writer_release or (getattr(owner, "issuer", False) is True and owner.admission == approval))

    def recheck():
        require(verify_staff(approval) is True)
        require(digest(request(dispatch, get, **inputs)) == approval == digest(approved))
        current(approved["plan_sha256"], approved["expires"], dispatch=dispatch)

    recheck()
    observed = inputs["observed"]
    legacy = {
        "PATH": "/usr/bin:/bin", "PGSERVICE": "canary_admitter",
        "PGSERVICEFILE": str(CONFIG / "admitter-pg-service"),
        "PGPASSFILE": str(CONFIG / "admitter-pg-pass"),
    } if owner is writer_release else None
    query = """
        WITH inserted AS (
            INSERT INTO runner_canary.removal
                (grant_id, effect_id, provider_id, state_lineage, approval_sha256, expires_at)
            VALUES (:'grant'::uuid, :'effect'::uuid, :'provider'::bigint, :'lineage'::uuid,
                    :'approval', to_timestamp(:'expires'::bigint))
            RETURNING 1
        )
        SELECT EXISTS (SELECT FROM inserted);
    """
    from contextlib import nullcontext
    values = dict(grant=PILOT, effect=observed["effect"], provider=observed["provider_id"],
                  lineage=observed["state_lineage"], approval=approval, expires=approved["expires"])
    with (nullcontext(legacy) if owner is writer_release else owner.once(approval)) as env:
        client = PostgresPermit(Path("/usr/bin/psql"), env)
        require(client._request(query, **values) is True)
        recheck()
    return approval


def checked_bundle(record, run, source, plan, *, dispatch=None):
    """Reject a surplus credential or wrong recipient before issuing or consuming custody."""
    from github_plan import check_pointer
    from github_writer import LINODE_INPUT, TAILSCALE_INPUT, PROVIDER_ENV, PLAN_INPUTS, inputs, require_pilot_access
    require(set(record) == {"removal", "created", "observed", "database", "expires_at", "source", "run",
                            "operation", "plan_pointer", "plan_env", "read_env", "write_env"})
    removal = record["removal"]
    db = record["database"]
    require(set(removal) == {"operation", "grant", "run", "source", "environment", "observed",
                             "delegation", "plan_sha256", "footprint", "expires"}
            and removal["operation"] == record["operation"] == "remove"
            and removal["run"] == record["run"] == run and removal["source"] == record["source"] == source
            and removal["grant"] == record["created"]["grant"] == record["observed"]["grant"] == PILOT
            and removal["plan_sha256"] == plan and removal["delegation"] == writer_release.DELEGATION_SHA256
            and removal["delegation"] == record["observed"]["delegation"]
            and digest(record["created"]) == record["observed"]["create_receipt"]
            and digest(record["observed"]) == removal["observed"]
            and type(record["expires_at"]) is int and removal["expires"] <= record["expires_at"]
            and set(db) == {"host", "user", "password"} and re.fullmatch(r"[a-z0-9.-]+\.psdb\.cloud", db["host"])
            and re.fullmatch(r"[!-~]{1,1024}", db["password"]))
    if dispatch is not None:
        require(str(dispatch.run) == run and dispatch.source == source and dispatch.inputs.plan_sha256 == plan
                and removal["environment"] == dispatch.environment.id)
    release = current(plan, removal["expires"], dispatch=dispatch)
    require(not getattr(release, "issuer", False) and record["expires_at"] <= release.RELEASES[0][7])
    observed = record["observed"]
    require(digest(observed) == release.REMOVAL_OBSERVATION_SHA256
            and observed["retired"] is True and observed["status"] == "completed"
            and observed["run"] != run and SOURCE.fullmatch(observed["staff_request"]["source"]))
    pointer = record["plan_pointer"]
    require(set(pointer) == {"grant_id", "plan_sha256", "expires_at", "download_url"}
            and removal["expires"] <= pointer["expires_at"] <= record["expires_at"])
    check_pointer(pointer, PILOT, plan)
    keys = PROVIDER_ENV | {LINODE_INPUT, TAILSCALE_INPUT}
    read, write = (inputs(record[k], keys, keys) for k in ("read_env", "write_env"))
    require(all(read[k] != write[k] for k in keys))
    fields = inputs(record["plan_env"], PLAN_INPUTS - {"TF_VAR_customers_dir"},
                    {"TF_VAR_state_passphrase", "TF_VAR_runner_canary_access"})
    require_pilot_access(json.loads(fields["TF_VAR_runner_canary_access"]),
                         record["created"]["account"], record["created"]["slot"], PILOT)
    identity = database_identity(db["user"])
    require(identity and identity[1] and identity[0] == record["observed"]["admission"]["writer"]
            and digest([db["host"], identity[1], identity[0]]) == release.REMOVAL_DATABASE_SHA256)
    return removal


def publication_terms(dispatch, installed, receipt, record, approval):
    """Bind the independent admission to the exact private bundle without exposing it."""
    removal = checked_bundle(record, str(dispatch.run), dispatch.source, dispatch.inputs.plan_sha256,
                             dispatch=dispatch)
    require(dispatch.inputs.operation == "remove" and dispatch.inputs.grant == PILOT
            and digest(removal) == approval and dispatch.environment.id == removal["environment"]
            and installation_digest(installed) == removal["delegation"] and record["expires_at"] <= receipt["end"])
    return dict(operation="remove", run=str(dispatch.run), source=dispatch.source, approval=receipt["approval"],
                plan_sha256=removal["plan_sha256"], staff_sha256=approval, bundle_sha256=digest(record))


def publish(dispatch, get, installed, receipt, api, inspector, publisher, record, approval):
    """After independent SQL and Staff verification. No second write on an uncertain response."""
    from github_custody import create_once
    from job_delegation import verify_admission
    require(inspector and publisher and inspector != publisher)

    def check():
        return verify_admission(dispatch, get, installed, receipt, inspector, api, time.time())

    admission, target = check()
    expected = publication_terms(dispatch, installed, receipt, record, approval)
    observed = api("GET", admission, publisher)["data"]
    require(observed["metadata"]["version"] == 1 and not observed["metadata"]["destroyed"]
            and observed["data"] == expected)
    require((admission, target) == check()
            and publication_terms(dispatch, installed, receipt, record, approval) == expected)
    create_once(api, publisher, target, record)


def runner_identity(env):
    run, source = job_identity(env)
    require(env["GITHUB_WORKFLOW_REF"] == f"arcforgelabs/platform/{WORKFLOW_PATH}@refs/heads/main"
            and env["GITHUB_WORKFLOW_SHA"] == source and env["GITHUB_JOB"] == "writer"
            and env["OPERATION"] == "remove" and env["COMPUTE"] == "github"
            and env["RUNNER_ENVIRONMENT"] == "github-hosted" and env["GRANT"] == PILOT)
    release = writer_release.current(source)
    if release is not writer_release:
        require(getattr(release, "github", False) is True and str(release.job.run) == run)
    release.check(PILOT, env["PLAN_SHA256"], "remove", "github", time.time())
    return run, source


def runner_dispatch(source):
    release = writer_release.current(source)
    if release is writer_release:
        return None
    require(getattr(release, "github", False) is True)
    return release.job


def receive(env, opener):
    """Use the existing one-run path only. Never fall back to a gateway or owner login."""
    from job_delegation import custody
    run, source = runner_identity(env)
    identity = metadata(opener, oidc_url(env["ACTIONS_ID_TOKEN_REQUEST_URL"], AUDIENCE),
                        "removal identity", headers={
                            "Authorization": "Bearer " + env["ACTIONS_ID_TOKEN_REQUEST_TOKEN"],
                        })["value"]

    def recheck():
        require(runner_identity(env) == (run, source))

    record = custody(opener, identity, run, source, metadata, operation="remove", recheck=recheck)
    recheck()
    checked_bundle(record, run, source, env["PLAN_SHA256"], dispatch=runner_dispatch(source))
    return record


def execute(record, *, env, workspace, saved, read_env, write_env, tofu,
            authorize, observe, retired, confirm_absent):
    """Only the protected runner may call this with independently authenticated services."""
    run, source = runner_identity(env)
    dispatch = runner_dispatch(source)
    removal = checked_bundle(record, run, source, env["PLAN_SHA256"], dispatch=dispatch)

    def allowed(approval):
        current(removal["plan_sha256"], removal["expires"], dispatch=dispatch)
        require(authorize(approval) is True)
        current(removal["plan_sha256"], removal["expires"], dispatch=dispatch)
        return True

    current(removal["plan_sha256"], removal["expires"], dispatch=dispatch)
    with tempfile.TemporaryDirectory() as directory:
        credentials = Path(directory)
        pg_environment(record["database"], credentials, "writer")
        permit = RemovalPermit(credentials=credentials, created=record["created"], observed=record["observed"])
        return pilot_removal.run(record["created"], record["observed"], removal,
                                 workspace=workspace, tofu=tofu, saved=saved,
                                 read_env=read_env, write_env=write_env, authorize=allowed, reserve=permit,
                                 observe=observe, retired=retired, confirm_absent=confirm_absent)


def projected(dispatch, installed, key, receipt, data):
    """Fixed Staff fields only. Authenticate against the signed bootstrap before use."""
    from dataclasses import asdict
    import github_writer_dispatch as gh
    from supervised_install import canonical
    grant = dispatch.inputs
    authority = installation_digest(installed)
    require(type(data) is dict and set(data) == {"binding", "terms", "previous"}
            and data["binding"] == installation_digest([asdict(dispatch), installed, key, receipt])
            and grant.grant == PILOT and grant.compute == "github" and grant.operation in ("create", "remove")
            and authority == writer_release.DELEGATION_SHA256 and receipt["run"] == str(dispatch.run)
            and receipt["source"] == dispatch.source and receipt["operation"] == grant.operation
            and key["scope"] == installation_digest(dict(source=dispatch.source, delegation=authority,
                                                        inputs=asdict(grant))))
    terms, prior = data["terms"], data["previous"]
    entity = installed["entity"]
    deploy = receipt["window"]["deploy"]
    require(type(terms) is dict and gh.positive_int(deploy) and gh.positive_int(terms["deploy"])
            and terms["deploy"] == deploy and terms["staff_entity_id"] == entity == receipt["window"]["entity"]
            and type(terms["expires_at"]) is int and time.time() < terms["expires_at"] <= receipt["end"])
    if grant.operation == "create":
        scope = gh.checked_scope(terms, entity, hostname=gh.HOSTED_WRITER, now=int(time.time()))
        require(type(scope["runners"]) is dict and all(type(v) is dict and set(v) == {"uid", "db_user"}
                for v in scope["runners"].values()))
        require(prior is None and scope["plan_sha256"] == grant.plan_sha256 and scope["grant"] == PILOT
                and scope["state_endpoint"] == "https://" + gh.R2_HOST)
        expected = dict(scope, github_run_id=str(dispatch.run), github_run_attempt=1,
                        github_workflow=WORKFLOW_PATH, github_workflow_sha=dispatch.source,
                        github_environment_id=dispatch.environment.id,
                        github_environment_revision=dispatch.environment.updated_at,
                        github_compute="github", github_operation="create")
    else:
        require(type(prior) is dict and set(prior) == {"run", "source", "receipt"}
                and gh.matches(gh.RUN_ID, prior["run"]) and prior["run"] != str(dispatch.run)
                and gh.matches(gh.SOURCE, prior["source"]) and gh.matches(gh.SHA256, prior["receipt"]))
        removal = terms["removal"]
        require(type(removal) is dict and gh.matches(gh.SHA256, removal["observed"])
                and gh.matches(gh.SHA256, removal["footprint"]))
        expected = dict(operation="runner-canary-remove", staff_entity_id=entity, deploy=deploy,
                        expires_at=terms["expires_at"], removal=dict(operation="remove", grant=PILOT,
                        run=str(dispatch.run), source=dispatch.source, environment=dispatch.environment.id,
                        observed=removal["observed"], delegation=authority, plan_sha256=grant.plan_sha256,
                        footprint=removal["footprint"], expires=terms["expires_at"]))
    require(canonical(expected) == canonical(terms))
    return json.loads(canonical(data))
