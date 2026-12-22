"""Render a non-secret permission preview. No OpenBao writes or credentials."""
from github_plan_role import configurations
from github_plan import AUTH_MOUNT
from github_custody import policies


def preview(dispatch, get):
    from github_writer_dispatch import verify_pending, require
    from writer import require_pilot_access

    # Only use the bound response from the attended dispatch. No pasted run IDs.
    terms = dispatch.inputs
    require_pilot_access(
        {"account": "cggeyr", "slot": "bgav8q", "grant": terms.grant},
        "cggeyr", "bgav8q", terms.grant,
    )
    require(terms.compute == "github" and terms.operation == "create",
            "expected this pilot's first GitHub create")
    require(get("commits/main")["sha"] == dispatch.source, "main changed after dispatch")
    verify_pending(dispatch, get)
    run = str(dispatch.run)
    role, policy = configurations(run, dispatch.source, terms.compute, operation=terms.operation)
    verifier, publisher = policies(run)
    return {
        "status": "Preview only. Requires independent role installation and verification.",
        "grant": terms.grant, "plan_sha256": terms.plan_sha256,
        "run": run, "source": dispatch.source,
        "job_role": {f"auth/{AUTH_MOUNT}/role/writer-create-{run}": role},
        "policies": {
            role["token_policies"][0]: policy,
            f"runner-canary-verifier-{run}": verifier,
            f"runner-canary-publisher-{run}": publisher,
        },
    }

def verify_installed(dispatch, get, read):
    """Validate public authorization metadata with an independent, read-only client.

    Return no authorization or credentials. Recheck the pending run after the reads.
    """
    from github_writer_dispatch import verify_pending, require
    from datetime import datetime
    from hashlib import sha256
    import json

    def canonical(obj):
        return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

    proposal = preview(dispatch, get)
    path, role = next(iter(proposal["job_role"].items()))
    defaults = dict(
        allowed_redirect_uris=None, bound_claims_type="string", callback_mode="client",
        claim_mappings=None, clock_skew_leeway=0, expiration_leeway=0, groups_claim="",
        max_age=0, not_before_leeway=0, oauth2_metadata=None, oidc_disable_confirmation=False,
        oidc_scopes=None, token_bound_cidrs=[], token_max_ttl=0, token_num_uses=0,
        token_period=0, token_policies_template_claims=False, token_strictly_bind_ip=False,
        user_claim_json_pointer=False, verbose_oidc_logging=False,
    )
    require(canonical(read(path)["data"]) == canonical(defaults | role), "writer JWT role drift")
    for name, text in proposal["policies"].items():
        data = dict(read("sys/policies/acl/" + name)["data"])
        require(datetime.fromisoformat(data.pop("modified")).tzinfo is not None, "missing policy time")
        expected = dict(name=name, policy=text, allow_slashes_in_identity_templates=False,
                        allow_wildcards_in_identity_templates=False, version=1, cas_required=False)
        require(canonical(data) == canonical(expected), "writer ACL drift")
    require(get("commits/main")["sha"] == dispatch.source, "main changed during readback")
    verify_pending(dispatch, get)
    return {"run": proposal["run"], "source": proposal["source"],
            "metadata_sha256": sha256(canonical(proposal)).hexdigest()}
