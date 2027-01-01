"""Installed owner integration draft, no CLI. Never accept submitted tokens or callbacks."""
import base64
import hashlib
import json
import os
import re
import ssl
import time
from urllib.request import build_opener, HTTPSHandler, ProxyHandler
from uuid import UUID

from console_journal import Admission, Delivery, encoded, require, reservation
from console_route import attempt
from private_review import inspect_private
import staff_scope as scope


def unique(pairs):
    values = dict(pairs)
    require(len(values) == len(pairs))
    return values


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Decision:
    """A single device exchange in the private owner process before the short GitHub proof."""

    def __init__(self, owner, staff):
        self.owner, self.staff = owner, staff
        self.pid = os.getpid()
        self.opened = self.spent = False
        self.proof = None

    def request(self, journal, order, shown):
        require(not self.opened and self.pid == os.getpid())
        self.opened = True
        try:
            self._request(journal, order, shown)
        except (Exception, SystemExit):
            self.proof = None
            raise ValueError("Console Staff exchange held for reconciliation") from None

    def _request(self, journal, order, shown):
        owner, staff, fence = self.owner, self.staff, journal.attempt
        summary = inspect_private(order, shown)
        require(summary is not None and fence.scope == reservation(order)
                and owner.reviewed(order, summary) is True and owner.current(order, fence) is True)
        holder = owner.enrolled_subject()
        expected = scope.role_for_review(holder)
        require(owner.verified_staff_setup(expected) is True)
        addr = owner.openbao_address()
        require(re.fullmatch(r"https://prod-forge-openbao(?:-[2-5])?\.tail652898\.ts\.net:8200", addr))
        env = dict(BAO_ADDR=addr, PATH="/usr/sbin:/usr/bin:/sbin:/bin")
        op = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context()), staff.NoRedirect())
        requested, started = int(time.time()), time.monotonic()
        status, dev = staff.post(op, scope.ISSUER, "auth/device", {"client_id": scope.CLIENT})
        interval, lifetime = dev.get("interval", 5), dev["expires_in"]
        require(status == 200 and type(interval) is type(lifetime) is int
                and 1 <= interval <= 60 and 1 <= lifetime <= 300)
        deadline = min(fence.deadline, requested + lifetime)
        self.until = started + deadline - requested
        link = dev["verification_uri_complete"]
        require(re.fullmatch("[A-Z0-9]{4}-[A-Z0-9]{4}", dev["user_code"])
                and link == scope.ISSUER + "/device?user_code=" + dev["user_code"]
                and type(dev["device_code"]) is str and dev["device_code"])
        args = order, fence.identity, digest(dev["device_code"].encode()), requested, deadline
        bound = scope.binding(*args)
        journal.bind_approval(attempt(order), bound)
        require(journal.approval_binding(attempt(order)) == bound and owner.current(order, fence) is True
                and time.monotonic() < self.until and time.time() < deadline)
        owner.display(order, summary, link, deadline)
        while time.monotonic() + interval < self.until:
            time.sleep(interval)
            require(time.monotonic() < self.until and time.time() < deadline)
            status, result = staff.post(op, scope.ISSUER, "token", dict(client_id=scope.CLIENT,
                grant_type="urn:ietf:params:oauth:grant-type:device_code", device_code=dev["device_code"]))
            if status != 200:
                require(status == 400 and result["error"] in ("authorization_pending", "slow_down"))
                if result["error"] == "slow_down":
                    interval += 5
                continue
            jwt = result["access_token"]
            require(time.monotonic() < self.until and time.time() < deadline and not result.get("refresh_token"))
            reply = json.loads(staff.bao(["write", "-format=json", "auth/jwt-console-2059/login", "-"],
                encoded(dict(role="console-2059", jwt=jwt)), env), object_pairs_hook=unique)
            auth = reply["auth"]
            try:
                # Only interpret the exact bytes verified by the pinned Staff mount.
                _, payload, _ = jwt.split(".")
                claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)),
                                    object_pairs_hook=unique)
                expires = scope.check(*args, bound, holder, claims, auth, int(time.time()))
                request = reply["request_id"]
                require(str(UUID(request)) == request and UUID(request).int != 0)
            finally:
                staff.bao(["token", "revoke", "-self"], None, dict(env, BAO_TOKEN=auth["client_token"]))
            require(owner.revocation_verified(request) is True and holder == owner.enrolled_subject()
                    and time.monotonic() < self.until and time.time() < expires)
            self.proof = (order, fence, bound, digest(jwt.encode("ascii")), request, claims["iat"], expires)
            return
        raise ValueError("Staff approval expired")

    def verify_start(self, order, fence):
        # Invoked under Journal.consume_and_start. Never open a nested DB transaction.
        require(self.pid == os.getpid() and self.proof is not None and not self.spent)
        self.spent = True
        original, pinned, bound, proof, request, issued, expires = self.proof
        self.proof = None
        require(original == order and pinned == fence and time.monotonic() < self.until)
        delivery = self.owner.authenticated_delivery(order, fence)
        require(type(delivery) is Delivery and delivery.matches(order, time.time(), fence.deadline)
                and self.owner.matches_start(order, fence, bound, request) is True
                and issued <= time.time() < expires and time.monotonic() < self.until)
        receipt = digest(encoded(["console-staff-start-v1", bound, proof, request, delivery.digest]))
        return Admission(order.scope, fence.identity, order.state, receipt, issued,
                         min(expires, delivery.expires), delivery)
