"""Offline integration only. No listener, login command, writer or token input.

Only an installed owner may supply the trusted Staff exchange. The exchange must
use the pinned Staff issuer and OpenBao verifier, revoke its login token before
returning and deliver only validated metadata directly, never caller JSON.
"""
import re
from reset_record import bind
from reset_types import canonical, decode, digest, exact, hex_id, require

CLIENT = "openbao-gateway-history"
ACTION = "prod-forge-gateway/history-reset-once"
POLICY = "gateway-history-auth"
ROLE = "gateway-history"
MOUNT = "auth/jwt-gateway-history/login"
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def role_spec(binding, holder):
    """Holder is independently pinned again in proof_id after verification."""
    hex_id(binding,64)
    require(binding != "0"*64 and UUID.fullmatch(holder), "invalid entitlement")
    return dict(role_type="jwt", bound_audiences=[CLIENT], user_claim="sub",
                bound_claims=dict(azp=CLIENT,sub=holder,gateway_history_holder=holder,
                                  gateway_history_action=ACTION),
                claim_mappings=dict(sub="private_subject",gateway_history_holder="configured_holder",
                                    gateway_history_action="action"),
                token_policies=[POLICY], token_no_default_policy=True,
                token_ttl="5m", token_max_ttl="5m", token_explicit_max_ttl="5m")


def proof_id(receipt, binding, holder, requested, now):
    exact(receipt, "subject holder action manifest request_id challenge expires authenticated_at policy client revoked")
    require(type(requested) is int and type(now) is int and
            type(receipt["authenticated_at"]) is int and
            requested < receipt["authenticated_at"] <= now < requested+300,
            "fresh Staff authentication required")
    hex_id(receipt["challenge"],64)
    require(type(receipt["expires"]) is int and now < receipt["expires"] <= requested + 300, "challenge lifetime")
    require(UUID.fullmatch(receipt["request_id"]) and receipt["subject"] == holder == receipt["holder"]
            and receipt["action"] == ACTION and receipt["manifest"] == binding
            and receipt["policy"] == POLICY and receipt["client"] == CLIENT
            and receipt["revoked"] is True, "wrong Staff entitlement")
    return digest(b"gateway/history-staff/v1\0" + canonical(receipt))


class Receiver:
    """Single attempt per owner. The existing Record enforces durable consumption."""
    def __init__(self, store, owner, staff, holder):
        self.store, self.owner, self.staff, self.holder = store, owner, staff, holder
        self.started = False

    def accept(self, raw):
        binding = bind(raw)
        manifest = decode(raw)
        owner = self.owner
        require(not self.started and owner.fenced() is True and
                owner.approved_manifest()==binding and owner.verify_inventory_and_dispositions(raw) is True
                and owner.ready_for_staff(binding) is True, "no approved operation")
        require(not self.store.db.execute("SELECT 1 FROM claim UNION SELECT 1 FROM seal").fetchone(),
                "already spent")
        spec = role_spec(binding, self.holder)
        require(self.staff.verify_configuration(CLIENT,MOUNT,ROLE,spec) is True, "unverified Staff policy")
        requested = owner.clock()
        require(requested < manifest["expires"] and owner.merges_open() is True, "not ready")
        require(owner.begin_staff(binding,manifest["journal"],requested) is True,
                "no exclusive pending request")
        self.started = True
        # The private approval UI must show the exact immutable operation.
        receipt = self.staff.request_once(CLIENT,MOUNT,ROLE,raw,binding)
        now = owner.clock()
        proof = proof_id(receipt,binding,self.holder,requested,now)
        require(now < manifest["expires"] and owner.merges_open() is True and owner.fenced() is True
                and owner.approved_manifest() == binding and owner.read_refs() == manifest["refs"]["before"]
                and owner.read_policy_digest() == manifest["policy"], "approval drift")
        # This receipt is retained by the separately trusted owner, never a bearer grant.
        require(owner.record_staff(binding,manifest["journal"],proof,min(receipt["expires"],manifest["expires"]))
                is True, "unknown receipt custody")
        self.pending = (binding,proof,min(receipt["expires"],manifest["expires"]))

    def consume(self, raw):
        require(hasattr(self,"pending"), "no pending approval")
        binding,proof,deadline = self.pending
        del self.pending
        owner = self.owner
        require(binding == bind(raw) and owner.clock() < deadline and
                owner.verified_staff_proof(binding,decode(raw)["journal"]) == proof
                and owner.fenced() is True, "expired or changed receipt")
        self.store.reserve(raw,owner,expected_proof=proof,staff_deadline=deadline)
