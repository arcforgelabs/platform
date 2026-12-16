"""Execute a locally approved saved plan through the one-use canary permit."""
from contextlib import nullcontext
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from uuid import UUID
from urllib.parse import urlsplit


BUCKET = "arcforge-platform-tfstate-runner-canary"
PLAN_INPUTS = {
    "TF_VAR_state_passphrase", "TF_VAR_gateway_ssh_public_key", "TF_VAR_customers_dir",
    "TF_VAR_runner_canary_access", "TF_VAR_account_id", "TF_VAR_zone_name", "TF_VAR_team_name",
}
PROVIDER_INPUTS = {"TF_VAR_linode_token", "TF_VAR_tailscale_oauth_client"}


class Refused(RuntimeError):
    """The request must stop without starting an apply."""


def require_pilot_access(value, account, slot, grant):
    expected = {"account": "cggeyr", "slot": "bgav8q", "grant": "a12170db-2a1a-414b-8b88-96a48d72b2c1"}
    if value != expected or value != {"account": account, "slot": slot, "grant": grant}:
        raise Refused("canary access differs from the reviewed Staff request")


def backend_fingerprint(workspace, endpoint, slot, environment):
    try:
        backend = json.loads((workspace / ".terraform/terraform.tfstate").read_bytes())["backend"]
        config = backend["config"]
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused("initialized backend could not be verified") from None
    if (not isinstance(config, dict) or backend.get("type") != "s3" or config.get("bucket") != BUCKET
            or config.get("workspace_key_prefix") != "boxes" or config.get("key") != "terraform.tfstate"
            or config.get("use_lockfile") is not True
            or any(config.get(key) for key in ("access_key", "secret_key", "token", "profile", "assume_role",
                                               "assume_role_with_web_identity", "shared_credentials_files",
                                               "shared_config_files"))
            or not isinstance(config.get("endpoints"), dict) or config["endpoints"].get("s3") != endpoint
            or environment.get("TF_WORKSPACE") != f"box-{slot}"):
        raise Refused("backend does not match the admitted pilot workspace")
    if any(key == "TF_DATA_DIR" or key.startswith(("TF_CLI_ARGS", "AWS_ENDPOINT_URL")) for key in environment):
        raise Refused("writer environment overrides backend or command arguments")
    encoded = json.dumps({"backend": backend, "workspace": f"box-{slot}"},
                         sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def configuration_fingerprint(workspace, environment):
    # The customer stack uses only sibling modules and its selected customer
    # directory. Hash configuration and template bytes, never state or plans.
    modules = workspace.parent / "modules"
    customers = workspace / environment.get("TF_VAR_customers_dir", "../../customers")
    roster = workspace / "../../customers/support-ssh.json"
    if not modules.is_dir() or not customers.is_dir():
        raise Refused("the reviewed modules and customer inputs are unavailable")
    if any(key.startswith("TF_VAR_") and key not in PLAN_INPUTS | PROVIDER_INPUTS for key in environment):
        raise Refused("unexpected caller-selected configuration input")
    if any(".tfvars" in path.suffixes for path in workspace.iterdir()):
        raise Refused("variable files are outside the admitted canary input path")
    config_files = (path for path in workspace.iterdir()
                    if path.is_file() and (".tf" in path.suffixes or ".tofu" in path.suffixes
                                           or ".tfvars" in path.suffixes or path.name == ".terraform.lock.hcl"))
    module_files = (path for path in modules.rglob("*")
                    if path.is_file() and not any(part.startswith(".") for part in path.relative_to(modules).parts))
    customer_files = customers.glob("*.yaml")
    manifest = []
    for scope, base, files in (("stack", workspace, config_files), ("modules", modules, module_files),
                               ("customers", customers, customer_files), ("roster", roster.parent, [roster])):
        for path in sorted(files):
            if path.is_symlink() or not path.resolve().is_relative_to(base.resolve()):
                raise Refused("the planning tree contains a linked input")
            with path.open("rb") as source:
                manifest.append([scope, str(path.relative_to(base)), hashlib.file_digest(source, "sha256").hexdigest()])
    inputs = {key: environment[key] for key in PLAN_INPUTS - {"TF_VAR_state_passphrase"} if key in environment}
    encoded = json.dumps([manifest, inputs], sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def runner_bindings(runners):
    if set(runners) != {"a", "b"}:
        raise Refused("explicit Runner A and Runner B enrollments are required")
    bindings = [(runners[runner]["uid"], runners[runner]["db_user"]) for runner in ("a", "b")]
    if (len({uid for uid, _ in bindings}) != 2 or len({name for _, name in bindings}) != 2
            or any(type(uid) is not int or uid < 1 or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", name)
                   for uid, name in bindings)):
        raise Refused("expected two distinct enrolled users and database identities")
    return bindings


@dataclass(frozen=True)
class Approval:
    grant: UUID
    account: str
    slot: str
    plan_sha256: str
    effect: UUID
    monthly_quote_cents: int
    state_endpoint: str
    monthly_cap_cents: int
    expires_at: int
    staff_approval_sha256: str

    def __post_init__(self):
        endpoint = urlsplit(self.state_endpoint)
        if (not re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}", self.account)
                or not re.fullmatch(r"b[0-9a-hjkmnp-tv-z]{5}", self.slot)
                or not re.fullmatch(r"[0-9a-f]{64}", self.plan_sha256)
                or type(self.monthly_quote_cents) is not int or self.monthly_quote_cents < 1
                or type(self.monthly_cap_cents) is not int or self.monthly_cap_cents < self.monthly_quote_cents
                or type(self.expires_at) is not int or self.expires_at < 1
                or not re.fullmatch(r"[0-9a-f]{64}", self.staff_approval_sha256)
                or endpoint.scheme != "https" or not endpoint.netloc or endpoint.username is not None
                or endpoint.path or endpoint.query or endpoint.fragment):
            raise Refused("invalid one-box approval")


class PostgresPermit:
    def __init__(self, psql: Path, environment: dict[str, str]):
        self.psql = psql
        self.environment = environment

    def _request(self, query, **variables) -> bool:
        arguments = [str(self.psql), "-XqAt", "-v", "ON_ERROR_STOP=1"]
        for name, value in variables.items():
            arguments.extend(("-v", f"{name}={value}"))
        # psql autocommits the single statement. A lost response leaves the
        # outcome unknown and must never be treated as permission to apply.
        try:
            response = subprocess.run(arguments, input=query, text=True, capture_output=True,
                                      env=self.environment, timeout=15, check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            raise Refused("permit result could not be verified") from None
        if response not in ("t", "f"):
            raise Refused("permit response was invalid")
        return response == "t"

    def reserve(self, approval: Approval, authenticated_runner: str, generation: int) -> bool:
        return self._request("""
            SELECT runner_canary.reserve_create(
                :'grant'::uuid, :'runner'::name, :'generation'::bigint, :'account', :'slot',
                :'digest', :'effect'::uuid, :'quote'::integer, :'cap'::integer,
                :'expires'::bigint, :'approval_digest');
        """, grant=approval.grant, runner=authenticated_runner, generation=generation,
            account=approval.account, slot=approval.slot, digest=approval.plan_sha256,
            effect=approval.effect, quote=approval.monthly_quote_cents, cap=approval.monthly_cap_cents,
            expires=approval.expires_at, approval_digest=approval.staff_approval_sha256)

    def record_create_exit(self, approval: Approval, authenticated_runner: str, generation: int) -> bool:
        return self._request("""
            SELECT runner_canary.record_create_exit(
                :'grant'::uuid, :'runner'::name, :'generation'::bigint, :'effect'::uuid);
        """, grant=approval.grant, runner=authenticated_runner, generation=generation, effect=approval.effect)

    def record_provider_receipt(self, approval: Approval, authenticated_runner: str, generation: int, provider_id: int) -> bool:
        return self._request("""
            SELECT runner_canary.record_provider_receipt(
                :'grant'::uuid, :'runner'::name, :'generation'::bigint, :'effect'::uuid, :'provider'::bigint);
        """, grant=approval.grant, runner=authenticated_runner, generation=generation,
            effect=approval.effect, provider=provider_id)

    def can_reconcile(self, approval: Approval, authenticated_runner: str, generation: int) -> bool:
        return self._request("""
            SELECT runner_canary.can_reconcile(:'grant'::uuid, :'runner'::name, :'generation'::bigint, :'effect'::uuid);
        """, grant=approval.grant, runner=authenticated_runner, generation=generation, effect=approval.effect)

    def finish(self, approval: Approval, authenticated_runner: str, generation: int, observation) -> bool:
        return self._request("""
            SELECT runner_canary.finish(:'grant'::uuid, :'runner'::name, :'generation'::bigint, :'effect'::uuid,
                :'provider'::bigint, :'state'::bigint, :'lineage'::uuid);
        """, grant=approval.grant, runner=authenticated_runner, generation=generation, effect=approval.effect,
            provider=observation.provider_id, state=observation.state_id, lineage=observation.lineage)


class Writer:
    def __init__(self, approval: Approval, permit: PostgresPermit, tofu: Path, workspace: Path,
                 plan: Path, environment: dict[str, str], recovery=None, reply_drop=None,
                 approved_backend=None, approved_configuration=None):
        self.approval = approval
        self.permit = permit
        self.tofu = tofu
        self.workspace = workspace
        self.plan = plan
        self.environment = environment
        self.recovery = recovery
        self.reply_drop = reply_drop
        self.approved_backend = approved_backend
        self.approved_configuration = approved_configuration

    def verify_backend(self):
        actual = backend_fingerprint(self.workspace, self.approval.state_endpoint,
                                     self.approval.slot, self.environment)
        if self.approved_backend is not None and actual != self.approved_backend:
            raise Refused("initialized backend differs from the trusted plan receipt")
        if self.approved_configuration is not None and configuration_fingerprint(
            self.workspace, self.environment,
        ) != self.approved_configuration:
            raise Refused("configuration differs from the trusted plan receipt")

    def create(self, authenticated_runner: str, generation: int) -> str:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", authenticated_runner) or type(generation) is not int or generation < 1:
            raise Refused("invalid authenticated runner or generation")
        self.verify_backend()
        try:
            payload = self.plan.read_bytes()
        except OSError:
            raise Refused("approved plan is unavailable") from None
        if hashlib.sha256(payload).hexdigest() != self.approval.plan_sha256:
            raise Refused("saved plan bytes differ from the approved digest")

        with tempfile.TemporaryDirectory(prefix="approved-", dir=self.workspace) as directory:
            checked_plan = Path(directory) / "plan"
            checked_plan.write_bytes(payload)
            if not self.permit.reserve(self.approval, authenticated_runner, generation):
                return "hold"
            try:
                with self.reply_drop(authenticated_runner, generation) if self.reply_drop else nullcontext() as endpoint:
                    environment = self.environment | {"LINODE_URL": endpoint} if endpoint else self.environment
                    execution = subprocess.run(
                        [self.tofu, "apply", "-input=false", "-no-color", str(checked_plan)],
                        cwd=self.workspace, env=environment, stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600,
                    )
            except (OSError, subprocess.SubprocessError):
                return "hold"
            if execution.returncode < 0:
                return "hold"
            if not self.permit.record_create_exit(self.approval, authenticated_runner, generation):
                return "hold"
            # Even exit zero requires independent provider and state readback.
            return "verify" if execution.returncode == 0 else "reconcile"

    def reconcile(self, authenticated_runner: str, generation: int) -> str:
        self.verify_backend()
        if self.recovery is None or not self.permit.can_reconcile(self.approval, authenticated_runner, generation):
            return "hold"
        observation = self.recovery.observe()
        if observation is None:
            return "hold"
        self.verify_backend()
        return "completed" if self.permit.finish(self.approval, authenticated_runner, generation, observation) else "hold"
