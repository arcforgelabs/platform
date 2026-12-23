"""Disabled, one-window OpenBao retirement observer. No login or raw log route.

The supervisor pre-binds node 1, the grant and the exact operation before
the reader exists. Its crash watchdog and the owner's emergency retirement
must run independently of this client, even on loss of the first response.
"""
import re
import time

from admin_retirement import _context, _same, _verify
from install_service import require
from reconcile_grant import _hash
from restore_service import authenticated
from role_cleanup import RetirementUnproven, _proof
from supervised_install import digest


LIST = "auth/token/accessors"
LOOKUP = "auth/token/lookup-accessor"


def policy():
    # OpenBao calls the lookup update. It cannot create or revoke a login.
    return ('path "auth/token/accessors" { capabilities = ["list", "sudo"] }\n'
            'path "auth/token/lookup-accessor" { capabilities = ["update"] }\n')


def _inventory(request, check, subject, phase, context):
    """Compare the two bookend lists and all stable per-accessor fields.

    No output contains a raw accessor. Never accept a caller-selected accessor.
    """
    def read(method, path, body):
        check()
        code, result = request(method, path, body)
        check()
        require(code == 200 and type(result) is dict and not result.get("warnings")
                and not result.get("errors") and type(result["data"]) is dict)
        return result["data"]

    def listing():
        data = read("LIST", LIST, None)
        require(set(data) <= {"keys", "key_info"})
        keys = data["keys"]
        require(type(keys) is list and 0 < len(keys) <= 512 and len(set(keys)) == len(keys))
        require(all(type(k) is str and re.fullmatch("[a-zA-Z0-9_-]{1,256}", k) for k in keys))
        return sorted(keys)

    keys = listing()
    others, roots = [], []
    for accessor in keys:
        data = read("POST", LOOKUP, {"accessor": accessor})
        require(data["accessor"] == accessor and not data.get("id"))
        fingerprint = digest(accessor)
        policies = data["policies"]
        inherited = data.get("identity_policies") or []
        for names in (policies, inherited):
            require(type(names) is list and all(type(n) is str and n for n in names))
        if "root" in policies or "root" in inherited:
            require(policies == ["root"] and not inherited and fingerprint == subject)
            roots.append(fingerprint)
        else:
            require(fingerprint != subject)
            # TTL counts down. Preserve changes to absolute expiry or actual grants.
            others.append(digest({k:v for k, v in data.items() if k != "ttl"}))
    require(roots == ([subject] if phase == 0 else []) and keys == listing())
    view = dict(at=int(time.time()), roots=roots, unrelated=digest(sorted(others)),
                other_count=len(others), complete=True)
    return dict(view, id=digest([context, phase, view]))


def _events(service, key, binding, views, check, *, evidence=None):
    """Strict projections from five pre-bound sources, never a general log query."""
    found = []
    upper = None
    for node in range(1, 6):
        check()
        reply=service.matching(node)
        packet = authenticated(key, b"admin-matching-events", reply)
        if evidence is not None:
            evidence.append(tuple(reply))
        check()
        events = packet["events"]
        require(type(events) is list and len(events) <= 3)
        through = packet["through"]
        require(type(through) is int and views[-1]["at"] <= through <= time.time())
        require(upper is None or through==upper)
        upper=through
        _same(packet, dict(binding, voter=node, since=binding["reserved"], through=through,
                           complete=True, no_gaps=True, events=events))
        require(len(events)==(3 if node==1 else 0))
        for event in events:
            require(event["subject"] == binding["subject"] and type(event["at"]) is int
                    and binding["reserved"] <= event["at"] <= through)
            _hash(event["id"])
            found.append(event)
    require(len(found) == 3)
    order = ("issued", "POST auth/token/revoke-self", "GET auth/token/lookup-self")
    require(tuple(item["operation"] for item in found)==order)
    replies = ("known", [204, None], [403, {"errors": ["permission denied"]}])
    for event, operation, response in zip(found, order, replies, strict=True):
        _same(event, dict(id=event["id"], at=event["at"], subject=binding["subject"],
                          operation=operation, response=response))
    require(len({e["id"] for e in found}) == 3)
    return found


def observe(plan, context, *, approval, subject, owner_key, observer_key, supervisor_key, source_key,
            supervisor, observer, channel, retirement_nonce):
    """Private observer process only, with separately pinned and isolated services.

    'channel' implements only the two inventory methods. 'observer.matching'
    must already be filtered by the approved attempt and accessor fingerprint.
    Broker unconditionally retires this reader on exit. No owner credential
    or recovery material is accepted here. No caller-supplied event text.
    """
    try:
        base = _context(plan, approval, owner_key, observer_key, supervisor_key, source_key)
        for pin in (context["nonce"], retirement_nonce, subject):
            _hash(pin)
        _same(context, dict(base, reserved=context["reserved"], nonce=context["nonce"]))
        require(type(context["reserved"]) is int and plan["start"] <= context["reserved"]
                and type(supervisor_key) is bytes and len(supervisor_key) == 32
                and supervisor_key not in (observer_key, owner_key) and supervisor is not observer)
        binding = dict(context, subject=subject, policy=digest(policy()),
                       retirement_pin=digest(retirement_nonce))
        stop = time.monotonic() + plan["end"] - time.time()

        def check():
            require(supervisor.current() is True and digest(plan) == approval
                    and context["reserved"] <= time.time() < plan["end"] and time.monotonic() < stop)
            _same(binding, dict(context, subject=subject, policy=digest(policy()),
                                retirement_pin=digest(retirement_nonce)))

        check()
        admission=supervisor.admission()
        _proof(supervisor_key, b"admin-inventory-admitted", admission,
               dict(binding, active_node=1, single_use=True, independent_cutoff=True,
                    exclusive=True, orphan=True,default_policy=False,no_inheritance=True, exact_grant=True, matching_events_only=True))
        views = [_inventory(channel, check, subject, 0, context)]
        check()
        # Wait only for the separately authorized owner's signed response.
        # This observer never causes the admin to log out or delays its deadline.
        own = supervisor.owner_receipt()
        check()
        row = authenticated(owner_key, b"admin-self-retirement", own)
        _same(row, dict(context, subject=subject, events=row["events"]))
        for phase in (1, 2):
            view = _inventory(channel, check, subject, phase, context)
            require(view["unrelated"] == views[0]["unrelated"]
                    and view["other_count"] == views[0]["other_count"])
            views.append(view)
        matches=[]
        events = _events(observer, observer_key, binding, views, check,evidence=matches)
        originals=observer.originals()
        require(type(originals) is tuple and len(originals)==5)
        collection=None
        for filtered,match in zip(originals,matches,strict=True):
            check()
            source=authenticated(source_key,b"admin-matched-source",filtered)
            packet=authenticated(observer_key,b"admin-matching-events",match)
            _hash(source["collection"])
            if collection is None:
                collection=source["collection"]
            _same(source,dict(packet,correlated=True,collection=collection))
        _same(events, row["events"])
        check()
        # The signer must independently confirm lock, audit continuity and
        # shutdown guarantees. It cannot sign arbitrary supplied statements.
        proof = observer.attest(digest(views), digest(events))
        check()
        signed = authenticated(observer_key, b"admin-independent-retirement", proof)
        _same(signed["inventories"], views)
        _verify(context, plan, owner_key, observer_key, own, proof)
        check()
    finally:
        try:
            try:
                retired = supervisor.retire(retirement_nonce)
            finally:
                denied = observer.denial(retirement_nonce)
            _hash(retirement_nonce)
            require(supervisor is not observer and supervisor_key != observer_key)
            receipt = dict(approval=approval, context=digest(context), nonce=retirement_nonce,
                           policy=digest(policy()), reader_revoked=True, policy_removed=True,
                           no_reissue=True, projection_closed=True)
            _proof(supervisor_key, b"admin-inventory-retired", retired, receipt)
            _proof(observer_key, b"admin-inventory-denial", denied,
                   dict(receipt, list_denied=True, lookup_denied=True, unrelated_intact=True))
        except BaseException:
            raise RetirementUnproven("Inventory cleanup requires independent reconciliation.") from None
    return dict(admin=proof,admission=admission,retired=retired,denied=denied,
                owner=own, matches=tuple(matches),originals=originals)
