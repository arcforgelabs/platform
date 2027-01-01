"""Private owner only. Consume already authenticated observations, never request JSON."""
import hashlib
import re
from uuid import UUID
from console_journal import encoded, require
from private_review import CONFIRMATION, DESIRED, PRIOR, VERSION

RUN = 53078342034
CLIENT = "openbao-console-2059"
ISSUER = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
EXPECTED = dict(action="console-production/artifacts-2059", release=DESIRED.source,
                confirmation=CONFIRMATION, run=str(RUN))


def binding(order, fence, challenge, requested, deadline):
    require(order.run == RUN and order.confirmation == CONFIRMATION and order.desired == DESIRED
            and order.prior == PRIOR and order.baseline_version == VERSION and order.recovery_of is None
            and type(requested) is type(deadline) is int and requested < deadline <= requested + 300
            and type(fence) is str and re.fullmatch("[0-9a-f]{64}", fence) and re.fullmatch("[0-9a-f]{64}", challenge))
    return hashlib.sha256(encoded(["console-staff-v1", order.scope, fence, challenge,
                                  requested, deadline])).hexdigest()


def check(order, fence, challenge, requested, deadline, recorded, holder, claims, auth, now):
    # Verified Staff claims and OpenBao metadata must come from the same exchange.
    # Caller resolves the holder independently and records the binding before display.
    require(recorded == binding(order, fence, challenge, requested, deadline)
            and type(now) is int and requested < now < deadline
            and type(holder) is str and str(UUID(holder)) == holder and UUID(holder).int != 0)
    meta = auth["metadata"]
    require(auth["policies"] == auth["token_policies"] == ["console-2059-auth"]
            and not auth.get("identity_policies")
            and meta["private_subject"] == meta["configured_holder"] == holder
            and claims["sub"] == claims["console_2059_holder"] == holder
            and claims["iss"] == ISSUER and claims["azp"] == CLIENT
            and claims["aud"] in (CLIENT, [CLIENT])
            and all(claims["console_2059_" + k] == meta[k] == v for k, v in EXPECTED.items()))
    start, issued, expires = (claims[k] for k in ("auth_time", "iat", "exp"))
    require(type(start) is type(issued) is type(expires) is int
            and requested < start <= issued <= now < expires <= issued + 300)
    # Never a portable permit. The journal must commit one start after proof and retirement.
    return min(deadline, expires, start + 300)



def role_for_review(subject):
    """Render only from a separately verified directory subject, never a token claim."""
    from pathlib import Path
    import json
    require(type(subject) is str and str(UUID(subject)) == subject and UUID(subject).int != 0)
    template = json.loads(Path(__file__).with_name("role.json").read_bytes())
    mappings = dict(sub="private_subject", console_2059_holder="configured_holder")
    mappings.update({"console_2059_" + key: key for key in EXPECTED})
    bound = {"console_2059_" + key: value for key, value in EXPECTED.items()}
    expected = dict(role_type="jwt", bound_audiences=[CLIENT], user_claim="sub",
                    bound_claims=dict(bound, azp=CLIENT), claim_mappings=mappings,
                    token_policies=["console-2059-auth"], token_no_default_policy=True,
                    token_ttl="5m", token_max_ttl="5m", token_explicit_max_ttl="5m",
                    token_type="service", token_num_uses=1, bound_subject="UNRESOLVED-DO-NOT-INSTALL")
    require(encoded(template) == encoded(expected))
    template["bound_subject"] = subject
    template["bound_claims"]["console_2059_holder"] = subject
    return template
