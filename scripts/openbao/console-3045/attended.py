"""Private command for the reviewed #3045 owner. No CLI or live registration."""
import base64
from dataclasses import asdict, dataclass, replace
import hashlib
import json
import re
import secrets
import ssl
import time
import urllib.request


SOURCE = "34e3751e9a19fb3b10ab532ef7129a0297fd7430"
CONFIRMATION = "aa81e80a60f92a0017fca8094ca9e3d3ea8211ab157b79ba0e38d1cd855834a5"
STACK = "d54135ad2133d50eded0bf23d0aa733a0ced21cc0fad35841e993335cb0df044"
CLIENT = "openbao-console-3045"
ISSUER = "https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff"
ACTION = "console-production/artifacts-3045"
JOURNAL = "console-3045-release"
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
HASH = re.compile("[0-9a-f]{64}")


def require(condition):
    if not condition:
        raise ValueError("Console approval refused")


def digest(data):
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Scope:
    installed: str
    engine: str
    configuration: str
    state: str
    plan: str
    review: str
    generation: int
    pause: str

    def __post_init__(self):
        require(re.fullmatch("[0-9a-f]{40}", self.installed)
                and all(HASH.fullmatch(h) for h in (self.engine, self.configuration,
                                                      self.state, self.plan, self.review))
                and type(self.generation) is int and self.generation > 0
                and UUID.fullmatch(self.pause) and self.pause.replace("-", "") != "0"*32)

    @property
    def review_target(self):
        # The pre-decision target cannot depend on its eventual decision.
        return replace(self, review="0"*64).binding

    @property
    def binding(self):
        order = dict(action=ACTION, journal=JOURNAL, caller="samuel", release=SOURCE,
                     stack=STACK, confirmation=CONFIRMATION, run=52663354499, **asdict(self))
        return digest(json.dumps(order, sort_keys=True, separators=(",", ":")).encode())


def review_request(report, scope):
    """Only send the gateway's fixed evidence, never arbitrary plan keys or values."""
    counts = ("unchanged_resources", "refresh_records")
    require(type(report) is dict and all(type(report[k]) is int and 0 <= report[k] <= 100000 for k in counts))
    expected = dict(
        target=scope.review_target, plan=scope.plan, source=SOURCE, confirmation=CONFIRMATION, stack=STACK,
        before=dict(worker="73b1be93f0a8b4ef31140eb451bed6a4c76e340c2623cd6bb0d8357bfe976a33",
                    assets="c43b81057c21c7dadfd47105aff94dc78b2ac00ba93e96e85bfb6bf90a969873"),
        after=dict(worker="75b417f154c814eff55eeb95f9a605374d2c49d38629be1505b65b68d16b98dc",
                   assets="448f5c258f43f9f001c8d95d6931e1f05159641abdc9603f70ea9174430e9b6c"),
        changes={"cloudflare_workers_script.console": "update"},
        unchanged_bindings=45, unchanged_registrations=4, **{k: report[k] for k in counts})
    require(report == expected and report["unchanged_resources"] >= 2
            and report["refresh_records"] <= report["unchanged_resources"] + 1)
    return json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()


# Only an independently reviewed installation can enroll the reviewer.
# Never accept a public key, principal or algorithm from a decision.
REVIEWER = "console-3045-independent-review"
REVIEW_PUBLIC_KEY = None


def review_statement(scope, report, nonce, issued):
    """Canonical approval statement. The reviewer reconstructs it before signing."""
    require(type(nonce) is bytes and len(nonce) == 32 and type(issued) is int)
    return json.dumps(dict(
        purpose="arcforge/console/3045/plan-review/v1", reviewer=REVIEWER,
        decision="approve", source=SOURCE, confirmation=CONFIRMATION,
        target=scope.review_target, plan=scope.plan, report=digest(report),
        nonce=nonce.hex(), issued=issued, expires=issued + 300,
    ), sort_keys=True, separators=(",", ":")).encode("ascii")


def review_verifier():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    require(type(REVIEW_PUBLIC_KEY) is bytes and len(REVIEW_PUBLIC_KEY) == 32
            and REVIEW_PUBLIC_KEY != bytes(32))
    return Ed25519PublicKey.from_public_bytes(REVIEW_PUBLIC_KEY)


def _validated(reply, jwt, requested, holder):
    # Only called after OpenBao has verified the signature of these JWT bytes.
    auth = reply["auth"]
    meta = auth["metadata"]
    require(UUID.fullmatch(holder) and UUID.fullmatch(reply["request_id"])
            and meta["private_subject"] == meta["configured_holder"] == holder
            and meta["action"] == ACTION and meta["release"] == SOURCE
            and auth["policies"] == auth["token_policies"] == ["console-3045-auth"]
            and not auth.get("identity_policies"))
    _, payload, _ = jwt.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    now = int(time.time())
    require(claims["sub"] == claims["console_3045_holder"] == holder
            and claims["iss"] == ISSUER and claims["azp"] == CLIENT
            and claims["console_3045_action"] == ACTION and claims["console_3045_release"] == SOURCE
            and type(claims["auth_time"]) is int and requested < claims["auth_time"] <= now
            and type(claims["iat"]) is int and claims["auth_time"] <= claims["iat"] <= now
            and now < claims["auth_time"] + 300
            and type(claims["exp"]) is int and now < claims["exp"] <= claims["iat"] + 300)
    return digest(jwt.encode("ascii")), min(claims["exp"], claims["auth_time"] + 300)


def _device(staff, job, scope, approval):
    """Only the waiting process exchanges the device request. No receipt import."""
    env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "BAO_ADDR": job.openbao_address()}
    require(re.fullmatch(r"https://prod-forge-openbao(?:-[2-5])?\.tail652898\.ts\.net:8200", env["BAO_ADDR"]))
    holder = job.enrolled_subject()
    require(UUID.fullmatch(holder))
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                    urllib.request.HTTPSHandler(context=ssl.create_default_context()),
                                    staff.NoRedirect())
    requested, start = int(time.time()), time.monotonic()
    code, dev = staff.post(op, ISSUER, "auth/device", {"client_id": CLIENT})
    require(code == 200 and type(dev["expires_in"]) is int and 0 < dev["expires_in"] <= 300)
    deadline = start + dev["expires_in"]
    interval = dev.get("interval", 5)
    link = dev["verification_uri_complete"]
    require(type(interval) is int and 1 <= interval <= 60 and time.monotonic() < deadline
            and re.fullmatch("[A-Z0-9]{4}-[A-Z0-9]{4}", dev["user_code"])
            and link == ISSUER + "/device?user_code=" + dev["user_code"] and dev["device_code"])
    challenge = digest(dev["device_code"].encode())
    require(approval.bind_once(scope.binding, challenge, deadline) is True)
    job.display(scope, link, deadline)
    while time.monotonic() + interval < deadline:
        time.sleep(interval)
        require(time.monotonic() < deadline)
        code, token = staff.post(op, ISSUER, "token", {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "client_id": CLIENT, "device_code": dev["device_code"]})
        if code != 200:
            require(code == 400 and token.get("error") in ("authorization_pending", "slow_down"))
            if token["error"] == "slow_down":
                interval += 5
            continue
        require(time.monotonic() < deadline)
        jwt = token["access_token"]
        payload = json.dumps({"role": "console-3045", "jwt": jwt}).encode()
        reply = json.loads(staff.bao(["write", "-format=json", "auth/jwt-console-3045/login", "-"],
                                     payload, env))
        try:
            proof, expires = _validated(reply, jwt, requested, holder)
        finally:
            staff.bao(["token", "revoke", "-self"], None, dict(env, BAO_TOKEN=reply["auth"]["client_token"]))
        require(time.monotonic() < deadline and time.time() < expires and job.enrolled_subject() == holder)
        return challenge, proof, reply["request_id"], deadline, expires
    raise ValueError("Console approval expired")


def _execute(owner, staff, argv):
    require(argv == ["console-3045-apply", SOURCE, JOURNAL])
    verifier = review_verifier()
    installed = owner.installed()
    with (owner.direct.console_3045_session(owner.role, owner.journals, installed) as check,
          owner.private_job(SOURCE, CONFIRMATION, STACK) as job):
        check()
        require(job.installed() == installed)
        with job.sealed_plan() as plan:
            saved = plan.read()
            require(type(saved) is bytes and saved)
            rendered = plan.show(saved)
            scope = Scope(installed, job.engine(), job.configuration(), job.state(),
                          digest(saved), "0"*64, job.generation(), job.pause())
            target = scope.review_target
            # The private owner must validate the complete plan locally. Only
            # its fixed, non-secret evidence may cross the reviewer boundary.
            report = job.review_evidence(rendered, target, scope.plan)
            request_bytes = review_request(report, scope)
            issued, start = int(time.time()), time.monotonic()
            statement = review_statement(scope, request_bytes, secrets.token_bytes(32), issued)
            signature = job.independent_review(request_bytes, statement)
            require(type(signature) is bytes and len(signature) == 64)
            verifier.verify(signature, statement)
            scope = replace(scope, review=digest(statement + signature))

            def reviewed():
                check()
                verifier.verify(signature, statement)
                return (job.current(scope) is True and plan.read() == saved
                        and issued <= time.time() < issued + 300
                        and 0 <= time.monotonic() - start < 300)

            require(reviewed())
            approval = owner.direct.Console3045Approval(
                owner.journals, lambda candidate: candidate == scope and reviewed())
            require(approval.record_review(scope) is True)
            challenge, proof, request, until, expires = _device(staff, job, scope, approval)

            def current():
                return (reviewed() and time.monotonic() < until and time.time() < expires)

            require(current())
            # Recheck freshness inside the durable native transaction. The start
            # receipt consumes the challenge and proof and fences other writers.
            require(approval.consume_and_start(scope, challenge, proof, request, until, expires) is True)
            plan.guard = current
            result = 1
            try:
                require(current())
                status = plan.apply(saved)
                if type(status) is int and status == 0:
                    result = 0
            finally:
                require(approval.record_exit(scope, result) is True)
            require(result == 0)
        check()
        observation = job.verify_and_retire(scope)
        check()
        require(type(observation) is str and HASH.fullmatch(observation) and observation != "0"*64)
        require(approval.close_verified(scope, observation) is True)


def execute(owner, staff, argv):
    try:
        _execute(owner, staff, argv)
        return "verified"
    except (Exception, SystemExit):
        pass
    raise ValueError("Console release held. Check the private journal before any further action.")
