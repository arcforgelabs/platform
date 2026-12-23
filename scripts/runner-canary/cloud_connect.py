"""Cloud worker adapter. No job-selected paths, callback names or release pins.

The dispatcher sends a JSON input with dispatch=asdict(Dispatch), receipt,
installed, key, node and only the selected worker's data. GitHub reads use
get(path). Other callbacks use argument arrays except current(pin). The
cleanup proof uses get with a distinct, typed request. Replies to writes must
be literal True. The worker never forwards its OpenBao session to the caller.
"""
from base64 import b64decode, b64encode
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from types import SimpleNamespace

import github_writer_dispatch as gh
from install_service import NODES, require
from job_delegation import CleanupChannel, PILOT, SERVICES
from supervised_install import canonical, digest

# Image-owned local capabilities only. No default journal or plan inspector.
# Removal requester only. Cleanup always uses the authenticated channel.
JOURNAL = None
CHECKOUT = None
CREATE_PLAN = None
INSPECT_SAVED = None


def fields(row, keys):
    require(type(row) is dict and set(row) == set(keys.split()))
    return row


def dispatch(row):
    fields(row, "run source inputs environment")
    inputs = gh.WriterInputs(**fields(row["inputs"], "grant plan_sha256 operation compute probe_sha256 probe_end"))
    env = gh.ProtectedEnvironment(**fields(row["environment"], "id updated_at"))
    job = gh.Dispatch(row["run"], row["source"], inputs, env)
    require(gh.positive_int(job.run) and gh.matches(gh.SOURCE, job.source)
            and gh.positive_int(env.id) and gh.matches(gh.REVISION, env.updated_at)
            and inputs.grant == PILOT and inputs.operation in ("create", "remove")
            and inputs.compute == "github" and canonical(asdict(job)) == canonical(row))
    return job


def _requester(job, data, allowed):
    if job.inputs.operation == "create":
        fields(data, "manifest plan_receipt")
        require(type(data["manifest"]) is type(data["plan_receipt"]) is dict
                and CHECKOUT is not None and CREATE_PLAN is not None)
        return dict(data, checkout=CHECKOUT, plan_path=CREATE_PLAN)
    fields(data, "created observed state plan saved expires")
    require(JOURNAL is not None and callable(INSPECT_SAVED)
            and all(type(data[x]) is dict for x in ("created", "observed", "state", "plan"))
            and type(data["expires"]) is int and type(data["saved"]) is str)
    saved = b64decode(data["saved"], validate=True)
    require(0 < len(saved) <= gh.MAX_PLAN_BYTES and b64encode(saved).decode() == data["saved"]
            and sha256(saved).hexdigest() == job.inputs.plan_sha256)
    prior = data["observed"]["run"]
    require(type(prior) is str and gh.RUN_ID.fullmatch(prior) and prior != str(job.run))
    allowed.add("actions/runs/" + prior)
    return dict(data, saved=saved, journal=JOURNAL, inspect_saved=INSPECT_SAVED)


@contextmanager
def connect(lane, data, call):
    """Decode only. No network calls or file operations before channel.bind."""
    require(lane in SERVICES and callable(call))
    extra = {"requester": "inputs", "publisher": "admission bundle settings",
             "verifier": "admission", "cleanup": "", "inspector": ""}[lane]
    fields(data, "dispatch node installed key receipt " + extra)
    require(type(data["node"]) is int and data["node"] in NODES)
    job = dispatch(data["dispatch"])
    installed = fields(data["installed"], "store cluster entity subject qualification proof accessors keys approval")
    fields(installed["keys"], " ".join(SERVICES))
    key = fields(data["key"], "scope fence generation pause_id")
    receipt = fields(data["receipt"], "run source approval start end cluster store proof window operation")
    window = fields(receipt["window"], "cluster subject entity inventory start end deploy")
    run = str(job.run)
    require(receipt["run"] == run and receipt["source"] == job.source
            and receipt["operation"] == job.inputs.operation and gh.positive_int(window["deploy"])
            and all(type(receipt[k]) is type(window[k]) is int and receipt[k] == window[k]
                    for k in ("start", "end"))
            and all(installed[k] == receipt[k] for k in ("cluster", "store", "proof"))
            and all(installed[k] == window[k] for k in ("cluster", "subject", "entity")))
    fingerprint = digest(receipt)
    path = "actions/runs/" + run
    allowed = {"commits/main", gh.ENVIRONMENT_PATH, gh.ENVIRONMENT_PATH + "/deployment-branch-policies?per_page=100",
               "actions/workflows/" + gh.WORKFLOW, path, path + "/pending_deployments"}
    active = True

    def invoke(action, args):
        nonlocal active
        require(active)
        active = False
        reply = call(action, args)
        if action != "get":
            require(reply is True)
        active = True
        return reply

    def get(resource):
        require(type(resource) is str and resource in allowed)
        return invoke("get", resource)

    def reserve(name, number, proof):
        require((name, number, proof) == (lane, run, fingerprint))
        return invoke("reserve", [name, number, proof])

    def record(name, number, event, details):
        require((name, number) == (lane, run) and event in ("starting", "joined", "consumed"))
        fields(details, "execution identity receipt device network voter")
        require(details["receipt"] == fingerprint and details["voter"] == data["node"])
        return invoke("record", [name, number, event, details])

    service = SimpleNamespace(node=data["node"], installed=installed, dispatch=job, key=key, receipt=receipt,
                              current=lambda pin: invoke("current", pin), get=get, reserve=reserve, record=record)
    if lane == "requester":
        service.inputs = _requester(job, data["inputs"], allowed)

        def authorize(proof, terms, accessor):
            require(proof == fingerprint and type(terms) is dict and type(accessor) is str and accessor)
            return invoke("authorize", [proof, terms, accessor])

        def retain(proof, raw):
            require(proof == fingerprint and type(raw) is bytes and raw)
            return invoke("retain", [proof, b64encode(raw).decode()])

        service.authorize, service.retain = authorize, retain
    elif lane in ("publisher", "verifier"):
        admission = fields(data["admission"], "operation run source approval plan_sha256 staff_sha256 bundle_sha256")
        require(all(admission[k] == receipt[k] for k in ("operation", "run", "source", "approval"))
                and admission["plan_sha256"] == job.inputs.plan_sha256)
        expected = digest(admission)

        def confirm(name, proof, pin):
            require((name, proof, pin) == (lane, fingerprint, expected))
            return invoke("confirm", [name, proof, pin])

        service.admission, service.confirm = admission, confirm
        if lane == "publisher":
            require(type(data["bundle"]) is dict and digest(data["bundle"]) == admission["bundle_sha256"])
            if job.inputs.operation == "create":
                require(type(data["settings"]) is dict)
            else:
                require(data["settings"] is None)
            service.bundle, service.settings = data["bundle"], data["settings"]
    elif lane == "cleanup":
        service.journal = CleanupChannel(invoke, fingerprint)

        def ready(ack):
            require(ack == fingerprint)
            return invoke("ready", [ack])

        def evidence(context):
            require(digest(context) == fingerprint)
            reply = invoke("get", {"cleanup_evidence": fingerprint})
            require(type(reply) is dict and reply["receipt"] == fingerprint)
            return reply

        service.ready, service.evidence = ready, evidence
    try:
        yield service
    finally:
        active = False
