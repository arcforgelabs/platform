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


class Refused(RuntimeError):
    """The request must stop without starting an apply."""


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
                 plan: Path, environment: dict[str, str], recovery=None, reply_drop=None, drop_receipt=None):
        self.approval = approval
        self.permit = permit
        self.tofu = tofu
        self.workspace = workspace
        self.plan = plan
        self.environment = environment
        self.recovery = recovery
        self.reply_drop = reply_drop
        self.drop_receipt = drop_receipt

    def verify_backend(self):
        # The reviewed plan is generated in this private, initialized directory.
        # This check guards the active directory; the signed plan digest binds
        # the saved plan's own backend and resource changes.
        try:
            backend = json.loads((self.workspace / ".terraform/terraform.tfstate").read_bytes())["backend"]
            config = backend["config"]
        except (OSError, ValueError, KeyError, TypeError):
            raise Refused("initialized backend could not be verified") from None
        if (not isinstance(config, dict) or backend.get("type") != "s3" or config.get("bucket") != BUCKET
                or config.get("workspace_key_prefix") != "boxes" or config.get("key") != "terraform.tfstate"
                or config.get("use_lockfile") is not True
                or any(config.get(key) for key in ("access_key", "secret_key", "token", "profile", "assume_role",
                                                   "assume_role_with_web_identity", "shared_credentials_files",
                                                   "shared_config_files"))
                or not isinstance(config.get("endpoints"), dict)
                or config["endpoints"].get("s3") != self.approval.state_endpoint
                or self.environment.get("TF_WORKSPACE") != f"box-{self.approval.slot}"):
            raise Refused("backend does not match the admitted pilot workspace")
        if any(key == "TF_DATA_DIR" or key.startswith(("TF_CLI_ARGS", "AWS_ENDPOINT_URL"))
               for key in self.environment):
            raise Refused("writer environment overrides backend or command arguments")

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
                with self.reply_drop() if self.reply_drop else nullcontext() as endpoint:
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
        if observation is None or self.drop_receipt is not None and not self.drop_receipt.matches(observation.provider_id):
            return "hold"
        return "completed" if self.permit.finish(self.approval, authenticated_runner, generation, observation) else "hold"
