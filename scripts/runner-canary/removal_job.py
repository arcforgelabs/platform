"""GitHub-hosted removal of one independently approved, retired pilot."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
from urllib.request import ProxyHandler, build_opener
from uuid import UUID

import github_writer as writer
import hosted_removal as hosted
from github_plan import MAX_PLAN_BYTES, check_pointer, fetch, metadata
from pilot_removal import digest, require
from recovery import LINODE_INSTANCES, NoRedirect, Recovery, managed_addresses
import writer_release as release


def live_lookup(opener, read, created):
    return metadata(opener, LINODE_INSTANCES, "pilot inventory", headers={
        "Authorization": "Bearer " + read[writer.LINODE_INPUT],
        "X-Filter": json.dumps({"label": created["linode_label"]}),
    })


def absent(opener, read, created, observed, recovery):
    # Missing access, stale state or an empty error response is never proof.
    state = json.loads(recovery.pull_state())
    require(state["version"] == 4 and state["lineage"] == observed["state_lineage"]
            and type(state["serial"]) is int and state["serial"] > observed["serial"]
            and isinstance(state["resources"], list)
            and all(item["mode"] in ("managed", "data") and isinstance(item["instances"], list)
                    for item in state["resources"]) and managed_addresses(state) == set())
    for key, value in (("id", observed["provider_id"]), ("label", created["linode_label"])):
        reply = metadata(opener, LINODE_INSTANCES, "pilot absence", headers={
            "Authorization": "Bearer " + read[writer.LINODE_INPUT],
            "X-Filter": json.dumps({key: value}),
        })
        require(reply["data"] == [] and type(reply["results"]) is int and reply["results"] == 0
                and type(reply["page"]) is int and reply["page"] == 1
                and type(reply["pages"]) is int and reply["pages"] in (0, 1))
    return json.loads(recovery.pull_state()) == state


def run(env, directory, opener):
    run_id, source = hosted.runner_identity(env)
    tofu = directory / "tofu"
    require(directory.is_absolute() and directory.resolve() == directory
            and directory.stat().st_uid == os.geteuid() and not directory.stat().st_mode & 0o077
            and tofu.is_file() and not tofu.is_symlink() and os.access(tofu, os.X_OK))
    record = hosted.receive(env, opener)
    plan = env["PLAN_SHA256"]
    bound = release.current(source)
    removal = hosted.checked_bundle(record, run_id, source, plan, dispatch=hosted.runner_dispatch(source))
    created, observed = record["created"], record["observed"]
    require(record["database"]["host"] == env["RUNNER_CANARY_JOBS_HOST"])
    pointer = record["plan_pointer"]
    payload = fetch(opener, check_pointer(pointer, release.PILOT, plan), "saved removal", limit=MAX_PLAN_BYTES)
    require(time.time() < pointer["expires_at"] and sha256(payload).hexdigest() == plan)
    saved = directory / "exact.tfplan"
    writer.put_private(saved, payload)
    workspace = writer.unpack_workspace(Path(env["GITHUB_WORKSPACE"]), directory,
                                        observed["staff_request"]["source"], source)
    common = dict(PATH="/usr/bin:/bin", HOME=str(workspace), TF_IN_AUTOMATION="1",
                  AWS_EC2_METADATA_DISABLED="true", TF_WORKSPACE="box-" + created["slot"]) | record["plan_env"]
    read, write = (common | record[key] for key in ("read_env", "write_env"))
    writer.prepare_workspace(workspace, tofu, read)
    recovery = Recovery(tofu=tofu, workspace=workspace, environment=read, slot=created["slot"],
                        lineage=UUID(created["state_lineage"]), label=created["linode_label"],
                        region=created["linode_region"], size=created["linode_size"],
                        read_token=read[writer.LINODE_INPUT], creates=created["creates"])
    approval = digest(removal)
    retirement = digest([observed["effect"], observed["run"], observed["delegation"],
                         observed["admission"], observed["state_digest"]])

    def authorize(proof):
        # The database independently consumes this exact Staff digest once.
        return (proof == approval and hosted.runner_identity(env) == (run_id, source)
                and digest(observed) == bound.REMOVAL_OBSERVATION_SHA256
                and digest(removal) == approval and digest(created) == observed["create_receipt"])

    def observe():
        lookup = live_lookup(opener, read, created)
        # Ignore volatile telemetry only. Match all provider identity fields
        # used by the approved footprint and retain the pinned observation.
        require(all(type(lookup[k]) is int and lookup[k] == 1 for k in ("results", "page", "pages"))
                and len(lookup["data"]) == 1)
        current, prior = lookup["data"][0], observed["lookup"]["data"][0]
        require(type(current["id"]) is int and all(current[k] == prior[k]
                for k in ("id", "label", "region", "type", "status")))
        return observed, json.loads(recovery.pull_state())

    return hosted.execute(record, env=env, workspace=workspace, saved=saved, tofu=tofu,
                          read_env=read, write_env=write, authorize=authorize, observe=observe,
                          retired=lambda proof: proof == retirement and observed["retired"] is True
                          and digest(observed) == bound.REMOVAL_OBSERVATION_SHA256,
                          confirm_absent=lambda proof: proof == approval
                          and absent(opener, read, created, observed, recovery))


if __name__ == "__main__":
    try:
        from github_release import bind, configure_job
        configure_job(os.environ)
        with bind(os.environ, "writer"):
            result = run(os.environ, Path(sys.argv[1]), build_opener(ProxyHandler({}), NoRedirect()))
    except Exception:
        result = "reconcile"
    if result != "removed":
        raise SystemExit("Removal unconfirmed. Reconcile privately. Do not retry.")
    print("Approved pilot removed. Provider and state absence verified.")
