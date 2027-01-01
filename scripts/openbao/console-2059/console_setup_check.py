"""Validate non-secret OpenBao setup observations. No access to a running service."""
from console_cloud_proof import PATH, REPO
from console_journal import require

MOUNT = "console-delivery-2059"
AUTH = "jwt-console-delivery"
ISSUER = "https://token.actions.githubusercontent.com"


def storage(mount, config):
    require(mount["type"] == "kv" and mount["options"]["version"] == "2"
            and config["cas_required"] is True and type(config["max_versions"]) is int
            and config["max_versions"] == 1 and config["delete_version_after"] == "0s")


def auth_config(config):
    require(config["bound_issuer"] == config["oidc_discovery_url"] == ISSUER
            and not any(config.get(k) for k in ("default_role", "jwks_url",
                        "jwt_validation_pubkeys", "oidc_discovery_ca_pem", "oidc_client_id")))


def claims(binding):
    return dict(repository=REPO, repository_id="1409878220", repository_owner_id="283047083",
                workflow_ref=f"{REPO}/{PATH}@refs/heads/main", workflow_sha=binding.workflow_sha,
                ref="refs/heads/main", sha=binding.workflow_sha, run_attempt="1",
                run_id=str(binding.run), environment="production-release",
                event_name="workflow_dispatch", runner_environment="github-hosted")


def role(binding, observed, verified_subject):
    require(isinstance(verified_subject, str) and verified_subject.strip()
            and "*" not in verified_subject and observed["bound_subject"] == verified_subject
            and observed["role_type"] == "jwt" and observed["bound_claims_type"] == "string"
            and observed["bound_claims"] == claims(binding)
            and observed["bound_audiences"] == ["arcforge-console-delivery-2059"]
            and observed["token_type"] == "service" and observed["token_no_default_policy"] is True
            and type(observed["token_num_uses"]) is int and observed["token_num_uses"] == 1
            and observed["token_policies"] == [f"{MOUNT}-{binding.run}"]
            and not observed.get("token_period") and not observed.get("groups_claim")
            and all(type(observed[k]) is int and 0 < observed[k] <= 60
                    for k in ("token_ttl", "token_max_ttl", "token_explicit_max_ttl")))
