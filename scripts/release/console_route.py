"""Console-only policy for a trusted engine. No provider credentials or live entry point."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import runpy
import tarfile
from typing import ContextManager, Protocol


# Always load policy from the reviewed engine tree, never from the candidate archive.
ROOT = Path(__file__).resolve().parents[2]
POLICY = runpy.run_path(str(ROOT / "ansible/roles/gateway-runner/files/platform-reviewed-apply"))
WORKER = 'cloudflare_workers_script.console["console"]'
DB = "cloudflare_d1_database.orders[0]"
KV = POLICY["CONSOLE_LISTING_KV"]
ACCOUNT = POLICY["WARP_ACCOUNT"]
TARGET = "console-production"


class Refused(ValueError):
    """Only categorical failures can cross the private boundary."""


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def digest(data):
    return sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


@dataclass(frozen=True)
class Artifacts:
    source: str
    bundle: str
    worker: str
    ui: str

    def __post_init__(self):
        require(re.fullmatch("[0-9a-f]{40}", self.source) and all(
            re.fullmatch("[0-9a-f]{64}", value) for value in (self.bundle, self.worker, self.ui)
        ), "invalid identity")


def artifacts(archive, confirmation):
    """Read the resolver's exact git archive in memory. Never extract candidate code."""
    bundle = digest(archive)
    require(confirmation["target"] == TARGET and confirmation["bundle_sha256"] == bundle,
            "unconfirmed bundle")
    manifest, seen, worker = {}, set(), None
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        for member in tar:
            path = member.name
            require(re.fullmatch(r"[A-Za-z0-9_./@+-]+", path)
                    and not {"", ".", ".."}.intersection(path.split("/"))
                    and path not in seen, "invalid bundle path")
            seen.add(path)
            if member.isdir():
                continue
            require(member.isfile() and not member.issparse(), "invalid bundle entry")
            if path == "tofu/console/bundle/dist-worker/index.js":
                worker = digest(tar.extractfile(member).read())
            elif path.startswith("tofu/console/bundle/dist/"):
                name = path.removeprefix("tofu/console/bundle/dist")
                # Cloudflare 5.29.0 getAssetManifestHash: sorted paths, then hash and size.
                manifest[name] = {"hash": digest(tar.extractfile(member).read())[:32], "size": member.size}
            else:
                require(path in {"tofu/console/bundle/SOURCE", "tofu/console/bundle/dist-worker/index.js.map"},
                        "unexpected bundle entry")
    require(worker and "/index.html" in manifest, "missing artifacts")
    return Artifacts(confirmation["source_sha"], bundle, worker, digest(canonical(manifest)))


def unchanged(body):
    return (body["actions"] == ["no-op"] and "before" in body and "after" in body
            and canonical(body["before"]) == canonical(body["after"])
            and not POLICY["profile_unknown"](body.get("after_unknown", {})))


def compare(plan, prior, desired):
    """The engine supplies a fresh, full private show of the exact saved plan."""
    try:
        _compare(plan, prior, desired)
    except Refused:
        raise
    except (POLICY["Refused"], ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        raise Refused("invalid private plan") from None


def compare_prepaid(plan, prior, desired, *, stripe_packs, catalogue, writer):
    """Private preflight only. Inputs must come independently from the trusted
    Stripe output, verified shared catalogue and protected Writer slot.
    This does not grant admission to the artifact-only executor.
    """
    try:
        require(isinstance(stripe_packs, list)
                and all(set(p) == {"sku", "label", "price_id", "price_cents", "commit_cents"}
                        and re.fullmatch("[a-z0-9-]{1,32}", p["sku"])
                        and isinstance(p["label"], str) and p["label"].strip()
                        and re.fullmatch("price_[a-zA-Z0-9]+", p["price_id"])
                        and type(p["price_cents"]) is int and type(p["commit_cents"]) is int
                        and 0 < p["commit_cents"] < p["price_cents"] < 2**53 for p in stripe_packs)
                and len({p["sku"] for p in stripe_packs}) == len(stripe_packs)
                and any(p["sku"] == "credits-50" and p["price_cents"] == 5000 for p in stripe_packs),
                "Stripe reference missing")
        require(set(catalogue) == {"rate_card_id", "credit_product_id", "credit_type_id", "usage_product_id"}
                and all(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", v)
                        for v in catalogue.values())
                and catalogue["credit_product_id"] != catalogue["usage_product_id"]
                and isinstance(writer, str) and writer.strip(), "catalogue inputs missing")
        (row,) = [item for item in plan["resource_changes"] if item["address"] == WORKER]
        body = row["change"]
        before, after = body["before"]["bindings"], body["after"]["bindings"]
        expected = {"CREDITS_MODE": "live", "CREDIT_PACKS": stripe_packs,
                    "METRONOME_CONFIG": catalogue, "METRONOME_API_KEY": writer}
        existing = {item["name"]: item for item in before}
        require(not any(name.startswith(("PAYG_TEST", "TARGET2", "DEV_CREDIT", "CREDIT", "METRONOME"))
                        for name in existing)
                and existing["CHECKOUT_ORIGIN"]["type"] == "plain_text"
                and existing["CHECKOUT_ORIGIN"]["text"] == "https://platform.arcforge.au"
                and existing["STRIPE_TAX"]["type"] == "plain_text"
                and existing["STRIPE_TAX"]["text"] == "automatic"
                and re.fullmatch("rk_live_.+", existing["STRIPE_SECRET_KEY"]["text"]),
                "incompatible live baseline")
        remaining = []
        for item in after:
            name = item["name"]
            if name not in expected:
                remaining.append(item)
                continue
            kind = "secret_text" if name == "METRONOME_API_KEY" else "plain_text"
            require(item["type"] == kind and all(v is None for k, v in item.items()
                                                 if k not in ("type", "name", "text")), "binding shape")
            value = item["text"]
            if name in ("CREDIT_PACKS", "METRONOME_CONFIG"):
                value = json.loads(value)
            require(canonical(value) == canonical(expected.pop(name)), "private input mismatch")
        require(not expected, "missing credit binding")
        # Only the four verified additions are excluded from the strict
        # artifact comparison. Never edit the actual plan or its unknowns.
        projected = dict(body, after=dict(body["after"], bindings=remaining))
        compare(dict(plan, resource_changes=[dict(item, change=projected) if item is row else item
                                             for item in plan["resource_changes"]]), prior, desired)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        raise Refused("prepaid plan comparison failed") from None


def _compare(plan, prior, desired):
    require((prior.worker, prior.ui) != (desired.worker, desired.ui), "unchanged artifacts")
    require(plan.get("applyable", True) is True and isinstance(plan.get("checks"), list) and plan["checks"]
            and (not plan.get("resource_drift") or POLICY["console_empty_tail_drift"](plan)), "incomplete or drifting plan")
    require(all(unchanged(body) for body in plan.get("output_changes", {}).values()), "output effect")
    (inventory, _, listing, _, _), _ = POLICY["console_listing_plan"](plan)
    names = {row["name"]: row.get("account") for row in inventory}
    require("c235hc" not in names and names.get("b2ka0z") == "c235hc", "listing baseline")
    rows = {row["address"]: row for row in plan["resource_changes"]}
    require(all(rows[key]["mode"] == "managed" for key in (KV, DB, WORKER)), "missing managed target")
    require(all(unchanged(row["change"]) for key, row in rows.items() if key != WORKER),
            "non-Worker effect")
    db = rows[DB]["change"]["after"]
    body = rows[WORKER]["change"]
    require(body["actions"] == ["update"] and not body.get("replace_paths"), "Worker action")
    POLICY["console_artifact_fields"](body, plan["configuration"], expected_hash=desired.worker)
    unknown = body.get("after_unknown", {})
    require(not any(POLICY["profile_unknown"](unknown.get(k, False)) for k in ("assets", "content_sha256")),
            "unknown artifact")
    for side, expected in (("before", prior), ("after", desired)):
        worker = body[side]
        require(worker["content_file"] == "bundle/dist-worker/index.js"
                and worker["assets"]["directory"] == "bundle/dist"
                and worker["content_sha256"] == expected.worker
                and worker["assets"]["asset_manifest_sha256"] == expected.ui, "artifact mismatch")
    require(db["account_id"] == worker["account_id"] == ACCOUNT and db["name"] == "arcforge-console-orders"
            and db["id"] and worker["script_name"] == "arcforge-console", "target mismatch")
    require(canonical(body["before"]["bindings"]) == canonical(worker["bindings"]), "binding change")
    bindings = {item["name"]: item for item in worker["bindings"]}
    forbidden = {"CREDITS_MODE", "CREDIT_PACKS", "METRONOME_CONFIG", "METRONOME_API_KEY",
                 "BILLING_SHADOW", "BILLING_RATED_USAGE", "BILLING_SANDBOX_PORTAL",
                 "BILLING_SANDBOX_ACCOUNT", "BILLING_SANDBOX_WEBHOOK_SECRET", "CONSOLE_PG", "CONSOLE_PG_SYSTEM"}
    require(len(bindings) == len(worker["bindings"]) and not forbidden.intersection(bindings)
            and bindings["CHECKOUT_DB"]["type"] == "d1" and bindings["CHECKOUT_DB"]["id"] == db["id"]
            and bindings["CLAWS"]["type"] == "kv_namespace"
            and bindings["CLAWS"]["namespace_id"] == listing["namespace_id"]
            and all(bindings[k]["type"] == "secret_text" and bindings[k]["text"]
                    for k in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET")), "binding policy")


BACKEND = f"https://{ACCOUNT}.r2.cloudflarestorage.com/arcforge-platform-tfstate-console/terraform.tfstate"
GATES = ("source-ci", "independent-review", "ui-review", "production-release", "migration-deferral",
         "unchanged-bindings", "pilots-off", "recovery-ready", "current-baseline")
POSTCHECKS = ("provider-version", "deployment-journal", "bindings", "listing", "database",
              "public-health", "authenticated-ui", "session-denials", "agents", "rehearsal", "billing")


@dataclass(frozen=True)
class Order:
    deploy: str
    prior: Artifacts
    desired: Artifacts
    plan: str
    confirmation: str
    run: int
    baseline_version: str
    state: str
    engine: str
    pause_id: str
    generation: int
    recovery_of: str | None = None

    def __post_init__(self):
        require(re.fullmatch(r"[a-zA-Z0-9_-]{1,96}", self.deploy)
                and type(self.run) is int and self.run > 0
                and re.fullmatch(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", self.baseline_version)
                and all(re.fullmatch("[0-9a-f]{64}", item) for item in
                        (self.plan, self.confirmation, self.state, self.engine))
                and re.fullmatch("[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", self.pause_id)
                and type(self.generation) is int and self.generation > 0
                and self.prior.source != self.desired.source, "invalid order")
        if self.recovery_of is not None:
            require(re.fullmatch("[0-9a-f]{64}", self.recovery_of), "invalid recovery link")

    @property
    def scope(self):
        return digest(canonical(dict(order=asdict(self), target=TARGET, backend=BACKEND,
                                     operation="console-artifacts-v1")))


@dataclass(frozen=True)
class Attempt:
    scope: str
    pause_id: str
    generation: int


def attempt(order):
    return Attempt(order.scope, order.pause_id, order.generation)


class Journal(Protocol):
    def prepare_once(self, order: Order) -> bool: ...
    def record_exit(self, key: Attempt, result: str) -> bool: ...
    def started(self, key: Attempt) -> bool:
        """Exact unresolved attempt still owns the durable target fence."""
        ...
    def handoff(self, key: Attempt, observation: "Observation") -> bool: ...
    def observe(self, key: Attempt, outcome: str, proof: str) -> bool:
        """CAS on unresolved fenced key. Only verified can atomically release its fence."""
        ...


@dataclass(frozen=True)
class Observation:
    key: Attempt
    state_before: str
    state_after: str
    artifacts: Artifacts
    version: str
    traffic: dict[str, int]
    checks: dict[str, bool]
    # Authenticated evidence digests returned by the independent observer, never job inputs.
    evidence: dict[str, str]


class Engine(Protocol):
    """Protected service boundary. Never construct this from workflow inputs."""
    journal: Journal

    def exclusive(self, target: str) -> ContextManager: ...
    def confirmation(self, run: int) -> dict: ...
    def archive(self, source: str) -> bytes: ...
    def identity(self) -> str: ...
    def backend(self) -> str: ...
    def state_digest(self) -> str: ...
    def verified(self, gate: str, order: Order) -> bool: ...
    def saved_plan(self, order: Order) -> bytes: ...
    def show(self, saved: bytes) -> dict: ...
    def consume_and_start(self, order: Order, key: Attempt) -> bool:
        """Atomically consume Staff approval, reserve the durable target fence and persist start."""
        ...
    def apply_saved(self, key: Attempt, saved: bytes) -> int: ...
    def verify_completion(self, key: Attempt, expected: str) -> bool: ...
    def proof_verified(self, key: Attempt, kind: str, observation: Observation) -> bool: ...
    def independent_readback(self, order: Order, key: Attempt) -> Observation: ...


def inspect(engine: Engine, order: Order) -> bytes:
    """Recompute inside the trusted engine's exclusive lease. Inputs are private."""
    record = engine.confirmation(order.run)
    require(digest(canonical(record)) == order.confirmation and record["run_id"] == order.run
            and record["reviewer"] and record["channel"] in ("dev", "beta", "stable"),
            "release confirmation mismatch")
    require(artifacts(engine.archive(order.desired.source), record) == order.desired, "candidate mismatch")
    require(engine.identity() == order.engine and engine.backend() == BACKEND
            and engine.state_digest() == order.state, "engine or state mismatch")
    for gate in GATES:
        require(engine.verified(gate, order) is True, "release gate missing")
    if order.recovery_of:
        require(engine.verified("forward-recovery", order) is True, "recovery not admitted")
    saved = engine.saved_plan(order)
    require(type(saved) is bytes and digest(saved) == order.plan, "saved plan mismatch")
    compare(engine.show(saved), order.prior, order.desired)
    return saved


def prepare(engine: Engine, order: Order) -> str:
    with engine.exclusive(TARGET):
        inspect(engine, order)
        require(engine.journal.prepare_once(order) is True, "order already recorded")
    return order.scope


def start(engine: Engine, order: Order) -> None:
    """Reserve and journal before any effect. An uncertain exit permits readback only."""
    with engine.exclusive(TARGET):
        saved = inspect(engine, order)
        require(engine.verified("independent-saved-plan", order) is True, "plan review missing")
        key = attempt(order)
        require(engine.consume_and_start(order, key) is True, "approval absent or already consumed")
        try:
            status = engine.apply_saved(key, saved)
        except Exception:
            status = None
        result = "applied" if type(status) is int and status == 0 else "uncertain"
        require(engine.journal.record_exit(key, result) is True, "reconcile required")


def apply(engine: Engine, order: Order) -> str:
    start(engine, order)
    return reconcile(engine, order)


EVIDENCE = ("provider", "state", "signout", "cumulative-audit", "credential-retirement", "cleanup")


def handoff_failure(engine: Engine, order: Order) -> str:
    """Read-only supervisor path. Never treat absent evidence as a failed apply."""
    with engine.exclusive(TARGET):
        require(engine.identity() == order.engine and engine.backend() == BACKEND, "wrong recovery route")
        key = attempt(order)
        require(engine.journal.started(key) is True, "no matching attempt")
        probe = engine.independent_readback(order, key)
        require(probe.key == key and probe.state_before == order.state
                and re.fullmatch("[0-9a-f]{64}", probe.state_after)
                and re.fullmatch(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", probe.version)
                and canonical(probe.traffic) == canonical({probe.version: 100})
                and all(probe.checks.get(name) is True for name in POSTCHECKS), "ambiguous failure baseline")
        require((probe.artifacts.worker, probe.artifacts.ui) != (order.desired.worker, order.desired.ui),
                "reconcile the desired artifacts")
        require(all(re.fullmatch("[0-9a-f]{64}", probe.evidence.get(kind, ""))
                    and engine.proof_verified(key, kind, probe) is True for kind in (*EVIDENCE, "failure")),
                "unverified failure")
        require(engine.verify_completion(key, "reconciled") is True, "unconfirmed failure")
        require(engine.journal.handoff(key, probe) is True, "failure handoff refused")
        return "repair-required"


def reconcile(engine: Engine, order: Order) -> str:
    """Independent provider and state readback only. Never rerun an uncertain write."""
    with engine.exclusive(TARGET):
        require(engine.identity() == order.engine and engine.backend() == BACKEND, "wrong recovery route")
        key = attempt(order)
        require(engine.journal.started(key) is True, "no matching attempt")
        probe = engine.independent_readback(order, key)
        require(probe.key == key, "unrelated observation")
        proof = all(re.fullmatch("[0-9a-f]{64}", probe.evidence.get(kind, ""))
                    and engine.proof_verified(key, kind, probe) is True for kind in EVIDENCE)
        verified = (proof and probe.state_before == order.state
                    and re.fullmatch("[0-9a-f]{64}", probe.state_after) and probe.state_after != order.state
                    and probe.artifacts == order.desired and probe.version != order.baseline_version
                    and isinstance(probe.version, str)
                    and re.fullmatch(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", probe.version)
                    and probe.traffic == {probe.version: 100}
                    and all(probe.checks.get(name) is True for name in POSTCHECKS))
        outcome = "verified" if verified and engine.verify_completion(key, "verified") is True else "held"
        require(engine.journal.observe(key, outcome, digest(canonical(asdict(probe)))) is True,
                "observation not recorded")
        return outcome
