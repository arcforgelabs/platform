"""Private #814 Console switch. No CLI, credentials, installed operator or generic apply.

The trusted gateway supplies the immutable reviewed scope, a private full
OpenTofu show and an independently approved exact plan projection. Only
the journal owner can issue a single-use apply, under the Console lock.
No approval or provider evidence is accepted from the buyer.
"""
import hashlib
import json
import re
import time
from uuid import UUID

ACCOUNT = "fdc03af65091401927c0557d895df743"
WORKER = 'cloudflare_workers_script.console["console"]'
DB = "cloudflare_d1_database.orders[0]"
LISTING = "cloudflare_workers_kv.claws"
IDENTITY = "terraform_data.target2_identity[0]"
TOKEN, POLICY, APP = ("cloudflare_zero_trust_access_" + k + ".target2_box[0]"
                      for k in ("service_token", "policy", "application"))
OUTPUT = "target2_box_access"
PHASES = {"connect": ("off", "connected"), "disconnect": ("connected", "disconnected"),
          "retire": ("disconnected", "retired"), "reset": ("retired", "off")}
PRIVATE = {"PAYG_TEST_STRIPE", "PAYG_TEST_SIGNATURE", "PAYG_TEST_METER"}
EXTRA = PRIVATE | {"PAYG_TEST_SETTINGS", "PAYG_TEST_DB", "TARGET2_HOLD",
                   "TARGET2_BOX_AUD", "TARGET2_BOX_CLIENT", "TARGET2_PAIR"}


class Held(Exception):
    pass


def check(ok):
    if not ok:
        raise Held("Target 2 switch requires reconciliation")


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(x):
    return hashlib.sha256(encode(x).encode()).hexdigest()


def uid(x):
    return str(UUID(x)) == x and UUID(x).version == 4


def inputs(scope, phase):
    """Only approved server records supply these two non-secret variables."""
    check(phase in PHASES)
    q = scope["offer"]
    check(set(q) == {"account", "uid", "order", "candidate", "start", "expires", "stripeAccount",
                     "price", "usageProduct", "hourlyE8", "holdE8", "database"})
    check(q["account"] == "cmanat" and q["usageProduct"] == "eb4743f0-04e1-4d47-ad7b-97faa1aa9281")
    ids = (q["uid"], q["order"], scope["hold"], q["database"], scope["orders"])
    check(all(uid(v) for v in ids) and len(set(ids)) == len(ids))
    check(all(re.fullmatch("[0-9a-f]{40}", v) for v in (scope["source"], q["candidate"])))
    check(all(re.fullmatch("[0-9a-f]{64}", scope[k]) for k in ("worker", "assets", "baseline")))
    check(all(type(q[k]) is int for k in ("start", "expires", "hourlyE8", "holdE8")))
    check(q["start"] > 0 and q["start"] % 1000 == q["expires"] % 1000 == 0
          and 2760000 <= q["expires"] - q["start"] <= 3600000
          and q["start"] // 86400000 == (q["expires"] - 1) // 86400000
          and 0 < q["hourlyE8"] <= q["holdE8"] <= 1818000000
          and re.fullmatch("acct_[a-zA-Z0-9]+", q["stripeAccount"])
          and re.fullmatch("price_[a-zA-Z0-9]+", q["price"]))
    if phase == "reset":
        return dict(payg_test=None, target2_pair=None)
    return dict(payg_test=dict(q) if phase == "connect" else None,
                target2_pair=dict(phase=phase, order=q["order"], hold=scope["hold"], candidate=q["candidate"]))


def known(mask):
    if type(mask) is dict:
        return all(known(v) for v in mask.values())
    if type(mask) is list:
        return all(known(v) for v in mask)
    return mask is False


def unchanged(c):
    check(c["actions"] == ["no-op"] and encode(c["before"]) == encode(c["after"])
          and known(c.get("after_unknown", {})))


def compact(x):
    if type(x) is dict:
        return {k: compact(v) for k, v in x.items() if v is not None}
    if type(x) is list:
        return [compact(v) for v in x]
    return x


def worker(w, state, s):
    q = s["offer"]
    check(w["account_id"] == ACCOUNT and w["script_name"] == "arcforge-console"
          and w["content_file"] == "bundle/dist-worker/index.js" and w["content_sha256"] == s["worker"]
          and w["assets"]["directory"] == "bundle/dist"
          and w["assets"]["asset_manifest_sha256"] == s["assets"])
    migrations = {"off": None, "connected": dict(new_tag="target2-v1", new_sqlite_classes=["Target2Pair"]),
                  "disconnected": dict(new_tag="target2-v1"),
                  "retired": dict(old_tag="target2-v1", new_tag="target2-retired", deleted_classes=["Target2Pair"])}
    check(compact(w.get("migrations")) == migrations[state])
    bindings = {b["name"]: b for b in w["bindings"]}
    check(len(bindings) == len(w["bindings"]))
    extra = {k for k in bindings if k.startswith(("PAYG_", "TARGET2_", "DEV_CREDIT_", "SANDBOX_"))}
    check(extra == (EXTRA if state == "connected" else set()))
    check(not set(bindings).intersection({"CREDITS_MODE", "CREDIT_PACKS", "METRONOME_CONFIG",
          "METRONOME_API_KEY", "BILLING_SHADOW", "BILLING_RATED_USAGE", "BILLING_SANDBOX_PORTAL",
          "BILLING_SANDBOX_ACCOUNT", "BILLING_SANDBOX_WEBHOOK_SECRET", "CONSOLE_PG", "CONSOLE_PG_SYSTEM"}))
    base = [b for b in w["bindings"] if b["name"] not in EXTRA]
    check(digest(base) == s["baseline"] and bindings["CHECKOUT_DB"]["id"] == s["orders"]
          and bindings["CLAWS"]["namespace_id"] == s["listing"]
          and bindings["CHECKOUT_DB"]["type"] == "d1" and bindings["CLAWS"]["type"] == "kv_namespace"
          and all(b.get("id") != q["database"] for b in base))
    if not extra:
        return
    b = {k: compact(bindings[k]) for k in extra}
    check(b["PAYG_TEST_DB"] == dict(name="PAYG_TEST_DB", type="d1", id=q["database"]))
    check(b["TARGET2_PAIR"] == dict(name="TARGET2_PAIR", type="durable_object_namespace", class_name="Target2Pair"))
    for key in extra - {"PAYG_TEST_DB", "TARGET2_PAIR"}:
        kind = "plain_text" if key in {"PAYG_TEST_SETTINGS", "TARGET2_BOX_AUD"} else "secret_text"
        check(b[key].get("type") == kind and set(b[key]) <= {"type", "name", "text"})
    check(b["TARGET2_HOLD"]["text"] == s["hold"])
    check(b["PAYG_TEST_SETTINGS"]["text"] == encode({k: v for k, v in q.items() if k != "database"}))
    check(set(s["placement"]) == PRIVATE and len(set(s["placement"].values())) == len(PRIVATE))
    for k in PRIVATE:
        value = b[k]["text"]
        check(type(value) is str and value and digest(value) == s["placement"][k])


def _compare(plan, s, phase):
    prior, next_state = PHASES[phase]
    variables = inputs(s, phase)
    check(all(encode(plan["variables"][k]["value"]) == encode(v) for k, v in variables.items()))
    check(plan.get("applyable", True) is True and plan.get("complete", True) is True
          and plan.get("errored", False) is False and not plan.get("resource_drift")
          and not plan.get("deferred_changes") and not plan.get("action_invocations"))
    check(plan["checks"] and all(c["status"] == "pass" for c in plan["checks"]))
    rows = {}
    for row in plan["resource_changes"]:
        k, c = row["address"], row["change"]
        check(k not in rows and (row["mode"] == "managed" or
              (row["mode"] == "data" and k.startswith("data.") and c["actions"] == ["no-op"])) and not row.get("previous_address")
              and not row.get("deposed") and not c.get("importing") and not c.get("replace_paths"))
        rows[k] = c
    check(rows[LISTING]["before"]["account_id"] == ACCOUNT and rows[LISTING]["before"]["key_name"] == "claws")
    check(rows[DB]["before"]["account_id"] == ACCOUNT and rows[DB]["before"]["id"] == s["orders"]
          and rows[DB]["before"]["name"] == "arcforge-console-orders"
          and rows[LISTING]["before"]["namespace_id"] == s["listing"])
    c = rows[WORKER]
    check(c["actions"] == ["update"])
    before, after = c["before"], c["after"]
    worker(before, prior, s)
    worker(after, next_state, s)
    computed = {"etag", "modified_on", "has_assets", "has_modules", "last_deployed_from", "handlers",
                "named_handlers", "migration_tag", "placement_mode", "placement_status", "startup_time_ms"}
    tags = {"off": None, "connected": "target2-v1", "disconnected": "target2-v1", "retired": "target2-retired"}
    check(before.get("migration_tag") == tags[prior])
    mask = c.get("after_unknown", {})
    if mask.get("migration_tag") is not True:
        check(after.get("migration_tag") == ("target2-retired" if phase == "reset" else tags[next_state]))
    for name, empty in (("annotations", (None,)), ("placement", (None,)), ("tail_consumers", (None, []))):
        if mask.get(name) is True:
            config, = (r for r in plan["configuration"]["root_module"]["resources"]
                       if r["address"] == "cloudflare_workers_script.console")
            check(name not in config["expressions"] and before.get(name) in empty and after.get(name) in empty)
            computed.add(name)

    def fixed(w):
        return {k: v for k, v in w.items() if k not in computed | {"bindings", "migrations"}}
    check(encode(fixed(before)) == encode(fixed(after)))
    check(all(known(v) for k, v in mask.items() if k not in computed | {"bindings"}))
    flags = mask.get("bindings", False)
    peers = {"TARGET2_BOX_AUD", "TARGET2_BOX_CLIENT"}
    if phase == "connect":
        check(type(flags) is list)
    if flags is not False:
        check(len(flags) == len(after["bindings"]))
        for flag, binding in zip(flags, after["bindings"]):
            if phase == "connect" and binding["name"] in peers:
                check(binding.get("text") is None and flag["text"] is True
                      and all(known(v) for k, v in flag.items() if k != "text"))
            else:
                check(known(flag))
    identity = rows[IDENTITY]
    pair = variables["target2_pair"] or inputs(s, "retire")["target2_pair"]
    selected = identity["before" if phase == "reset" else "after"]
    check(selected["input"] == [pair["order"], pair["hold"], pair["candidate"]])
    if phase == "connect":
        check(identity["actions"] == ["create"] and identity["before"] is None)
    elif phase == "reset":
        check(identity["actions"] == ["delete"] and identity["after"] is None)
    else:
        unchanged(identity)
    trio = {TOKEN, POLICY, APP}
    if phase in ("retire", "reset"):
        check(not trio.intersection(rows))
    else:
        connect = phase == "connect"
        for key in trio:
            change = rows[key]
            check(change["actions"] == (["create"] if connect else ["delete"]))
            check(change["before" if connect else "after"] is None)
        token, policy, app = (compact(rows[k]["after" if connect else "before"]) for k in (TOKEN, POLICY, APP))
        check(all(x["account_id"] == ACCOUNT for x in (token, policy, app)))
        if connect:
            check(set(token) == {"account_id", "name", "duration"})
            check(set(policy) == {"account_id", "name", "decision", "include"})
            check(set(app) == {"account_id", "name", "type", "domain", "destinations", "app_launcher_visible",
                               "session_duration", "policies"})
            check(rows[TOKEN]["after_unknown"]["id"] is True
                  and rows[TOKEN]["after_unknown"]["client_id"] is True
                  and rows[TOKEN]["after_unknown"]["client_secret"] is True
                  and rows[APP]["after_unknown"]["aud"] is True
                  and rows[APP]["after_unknown"]["policies"][0]["id"] is True
                  and rows[POLICY]["after_unknown"]["include"][0]["service_token"]["token_id"] is True
                  and rows[POLICY]["after_unknown"]["id"] is True)
            check(not any(k in token for k in ("id", "client_id", "client_secret"))
                  and "aud" not in app and "id" not in policy)
        else:
            bound = {b["name"]: b.get("text") for b in before["bindings"]}
            check(token["client_id"] and app["aud"] and token["client_secret"] and token["id"] and policy["id"]
                  and bound["TARGET2_BOX_CLIENT"] == token["client_id"] and bound["TARGET2_BOX_AUD"] == app["aud"])
        check(token["duration"] == "1h" and token["name"] == "Target 2 Test cmanat to Console pair only")
        check(policy["name"] == "Target 2 Test box only" and policy["decision"] == "non_identity"
              and not policy.get("exclude") and not policy.get("require")
              and policy["include"] == [{"service_token": {"token_id": token["id"]} if not connect else {}}])
        domain = "platform.arcforge.au/api/target2/box-pair"
        check(app["type"] == "self_hosted" and app["domain"] == domain and app["name"] == "Target 2 Test pair"
              and app["app_launcher_visible"] is False and app["session_duration"] == "1h"
              and app["destinations"] == [dict(type="public", uri=domain)]
              and app["policies"] == ([dict(precedence=1)] if connect else [dict(id=policy["id"], precedence=1)]))
    for key, change in rows.items():
        if key not in trio | {WORKER, IDENTITY}:
            unchanged(change)
    for name, change in plan["output_changes"].items():
        if name != OUTPUT or phase in ("retire", "reset"):
            unchanged(change)
    if phase in ("connect", "disconnect"):
        output = plan["output_changes"][OUTPUT]
        check(output["actions"] == (["create"] if phase == "connect" else ["delete"]))
        side = "after" if phase == "connect" else "before"
        check(output[side + "_sensitive"] is True)
        access = compact(output[side])
        check(all(access[k] == pair[k] for k in ("order", "hold", "candidate")))
        if phase == "connect":
            check(set(access) == {"order", "hold", "candidate"} and output.get("before") is None)
            unknown = output["after_unknown"]
            check(unknown["client_id"] is True and unknown["client_secret"] is True
                  and all(known(v) for k, v in unknown.items() if k not in {"client_id", "client_secret"}))
        else:
            check(set(access) == {"order", "hold", "candidate", "client_id", "client_secret"} and output.get("after") is None)
            check(access["client_id"] == token["client_id"] and access["client_secret"] == token["client_secret"])


def execute(owner, phase):
    """The installed owner must lock, attest and apply the very same sealed file.

    Independent review pins the entire private show, including configuration,
    references, provider-computed fields, unknowns and all Access defaults.
    The approval is consumed durably before dispatch. Never retry a lost receipt.
    """
    try:
        with owner.exclusive_console():
            scope = owner.reviewed_scope("cmanat", phase)
            fingerprint = digest(scope)
            prior, target = PHASES[phase]
            check(owner.verify_baseline(fingerprint, prior) is True)
            with owner.saved_plan(scope["source"], inputs(scope, phase)) as saved:
                plan = saved.private_show()
                _compare(plan, scope, phase)
                check(digest(scope) == fingerprint)
                receipt = (fingerprint, phase, saved.sha256, digest(plan))
                check(re.fullmatch("[0-9a-f]{64}", saved.sha256))
                check(owner.independent_review(*receipt) is True)

                def fresh():
                    check(digest(scope) == fingerprint and owner.verify_baseline(fingerprint, prior) is True)
                    if phase == "connect":
                        check(owner.verify_owner_clock_cleanup(fingerprint) is True)
                    else:
                        check(owner.verify_stopped(fingerprint, prior) is True)
                        if phase == "retire":
                            check(owner.verified_empty_namespace(fingerprint) is True)
                        if phase == "reset":
                            check(owner.reconciled(fingerprint) is True)

                fresh()
                check(owner.consume_staff_approval_once(*receipt) is True)
                fresh()
                check(saved.sha256 == receipt[2] and digest(saved.private_show()) == receipt[3])
                check(owner.verify_dispatch(*receipt) is True)
                check(saved.apply_exact(receipt[2]) is True)
                check(owner.independent_readback(fingerprint, target) is True)
                check(owner.close_verified(*receipt) is True)
                return target
    except Exception:
        pass
    raise Held("Target 2 switch requires reconciliation")


# The installed owner shares the Console dispatch fence. Never create a second
# local lock or initialize a missing store on the way to a provider write.
TARGET = "console-production"
OPERATION = "target2-switch-814-v1"


def reservation(fingerprint, phase):
    check(phase in PHASES and re.fullmatch("[0-9a-f]{64}", fingerprint))
    return digest([TARGET, OPERATION, fingerprint, phase])


def install_journal(authority):
    """Offline enrollment once, before the trial and outside dispatch."""
    with authority.transaction() as (db, _):
        check(db.execute("SELECT 1 FROM targets WHERE target=?", (TARGET,)).fetchone())
        check(not db.execute("SELECT 1 FROM attempts WHERE released IS NULL").fetchone())
        db.execute("""CREATE TABLE target2_switch(
            step INTEGER PRIMARY KEY, generation INTEGER NOT NULL UNIQUE,
            fingerprint TEXT NOT NULL, fence TEXT NOT NULL UNIQUE,
            receipt TEXT NOT NULL UNIQUE, permit TEXT NOT NULL UNIQUE,
            expiry INTEGER NOT NULL, observation TEXT UNIQUE)""")


class SwitchJournal:
    """Installed authority methods for execute. Both verifiers are trusted,
    private in-process callbacks. Neither a plan nor an operator supplies proof.
    """

    def __init__(self, authority, lease, verify_staff, verify_observation):
        self.authority, self.lease = authority, lease
        self.verify_staff, self.verify_observation = verify_staff, verify_observation

    def _current(self, db, pause, fingerprint, phase):
        a = self.lease.attempt
        check(a.target == TARGET and a.scope == reservation(fingerprint, phase))
        check(self.authority.matches(db, pause, a))
        check(self.lease.open is True and time.monotonic() < self.lease.until
              and time.time() < a.deadline)

    def _binding(self, fingerprint, phase, plan, show):
        check(all(re.fullmatch("[0-9a-f]{64}", value) for value in (plan, show)))
        a = self.lease.attempt
        with self.authority.transaction() as (db, pause):
            self._current(db, pause, fingerprint, phase)
        return digest([reservation(fingerprint, phase), a.identity, plan, show])

    @staticmethod
    def _ready(db, step, fingerprint):
        rows = db.execute("SELECT step,fingerprint,observation FROM target2_switch ORDER BY step").fetchall()
        check(len(rows) == step and all(i == n and f == fingerprint and obs
                                        for n, (i, f, obs) in enumerate(rows)))

    def consume_staff_approval_once(self, fingerprint, phase, plan, show):
        receipt = self._binding(fingerprint, phase, plan, show)
        a = self.lease.attempt
        step = list(PHASES).index(phase)
        with self.authority.transaction() as (db, pause):
            self._current(db, pause, fingerprint, phase)
            self._ready(db, step, fingerprint)
        # Verifier authenticates the exact purpose, receipt and fence.
        bound, permit, issued, expires = self.verify_staff(OPERATION, receipt, a.identity)
        check(bound == receipt and re.fullmatch("[0-9a-f]{64}", permit))
        with self.authority.transaction() as (db, pause):
            self._current(db, pause, fingerprint, phase)
            check(type(issued) is type(expires) is int and
                  issued <= time.time() < expires <= min(issued + 300, a.deadline))
            self._ready(db, step, fingerprint)
            db.execute("INSERT INTO target2_switch VALUES (?,?,?,?,?,?,?,NULL)",
                       (step, a.generation, fingerprint, a.identity, receipt, permit, expires))
        return True

    def close_verified(self, fingerprint, phase, plan, show):
        receipt = self._binding(fingerprint, phase, plan, show)
        a = self.lease.attempt
        target = PHASES[phase][1]
        bound, state, proof = self.verify_observation(OPERATION, receipt, a.identity, target)
        check(bound == receipt and state == target and re.fullmatch("[0-9a-f]{64}", proof))
        with self.authority.transaction() as (db, pause):
            self._current(db, pause, fingerprint, phase)
            check(db.execute("""UPDATE target2_switch SET observation=?
                WHERE generation=? AND fence=? AND receipt=? AND observation IS NULL""",
                             (proof, a.generation, a.identity, receipt)).rowcount == 1)
        return True

    def verify_dispatch(self, fingerprint, phase, plan, show):
        receipt = self._binding(fingerprint, phase, plan, show)
        a = self.lease.attempt
        with self.authority.transaction() as (db, pause):
            self._current(db, pause, fingerprint, phase)
            return db.execute("""SELECT 1 FROM target2_switch WHERE generation=? AND fence=?
                AND receipt=? AND observation IS NULL AND expiry>?""",
                              (a.generation, a.identity, receipt, time.time())).fetchone() == (1,)
