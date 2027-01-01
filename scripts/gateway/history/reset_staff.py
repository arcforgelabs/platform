"""Single-purpose exchange for an installed, trusted foreground owner only.

No CLI or listener. The owner supplies the pinned staff-login module and
issuer, verifier, role readback, and exclusive private request journal.
"""
import base64
import json
import ssl
import time
import urllib.parse
import urllib.request

from reset_types import canonical, decode, digest, require
from reset_receiver import ACTION, CLIENT, ROLE, MOUNT, POLICY, role_spec
from reset_record import bind


class StaffExchange:
    def __init__(self, owner, login):
        self.owner, self.login = owner, login
        self.used = False

    def verify_configuration(self, client, mount, role, spec):
        return ((client,mount,role)==(CLIENT,MOUNT,ROLE) and
                self.owner.verify_staff_pins() is True and
                self.owner.read_role_spec(MOUNT,ROLE)==spec)

    def request_once(self, client, mount, role, raw, binding):
        o = self.owner
        require(not self.used and binding == bind(raw) and o.fenced() is True and
                self.verify_configuration(client,mount,role,role_spec(binding,o.holder)),
                "unavailable Staff exchange")
        self.used = True
        m = decode(raw)
        issuer, address = o.pinned_addresses()
        for url in (issuer,address):
            parsed = urllib.parse.urlsplit(url)
            require(parsed.scheme=="https" and parsed.hostname and not parsed.username
                    and not parsed.password and not parsed.query and not parsed.fragment, "address")
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=o.private_ca())),
            self.login.NoRedirect())
        started = time.monotonic()
        requested = int(time.time())
        status, device = self.login.post(op,issuer,"auth/device",{"client_id":CLIENT})
        require(status==200, "device request failed")
        link = device["verification_uri_complete"]
        dest = urllib.parse.urlsplit(link)
        require(dest.scheme=="https" and dest.netloc==urllib.parse.urlsplit(issuer).netloc
                and not dest.username and not dest.password and not dest.fragment, "untrusted link")
        code, lifetime, interval = device["device_code"], device["expires_in"], device.get("interval",5)
        require(type(code) is str and code and type(lifetime) is int and 0<lifetime<=300
                and type(interval) is int and 1<=interval<=60, "invalid challenge")
        expires = min(m["expires"],requested+lifetime,o.request_deadline(binding))
        challenge = digest(canonical([CLIENT,binding,m["nonce"],m["journal"],o.holder,
                                      digest(code.encode()),requested,expires]))

        def live():
            require(time.monotonic()<started+lifetime and int(time.time())<expires and
                    o.fenced() is True and o.approved_manifest()==binding and
                    o.current_request(binding)==challenge, "stale request")

        require(o.bind_device(binding,challenge,expires) is True, "request custody")
        live()
        o.deliver_private(raw,binding,link)
        while True:
            time.sleep(interval)
            live()
            status, reply = self.login.post(op,issuer,"token",{
                "grant_type":"urn:ietf:params:oauth:grant-type:device_code",
                "client_id":CLIENT,"device_code":code})
            live()
            if status==200:
                break
            if reply.get("error")=="slow_down":
                interval += 5
            else:
                require(reply.get("error")=="authorization_pending","Staff approval stopped")
        env = dict(PATH="/usr/sbin:/usr/bin:/sbin:/bin",BAO_ADDR=address)
        jwt = reply["access_token"]
        verified = json.loads(self.login.bao(["write","-format=json",MOUNT,"-"],
                              canonical(dict(role=ROLE,jwt=jwt)),env))
        auth = verified["auth"]
        try:
            live()
            data = auth["metadata"]
            # OpenBao validated these same bytes with the pinned issuer and client.
            payload = jwt.split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(payload+"="*(-len(payload)%4)))
            require(data["action"]==ACTION and data["private_subject"]==data["configured_holder"]==o.holder
                    and claims["sub"]==o.holder and claims["azp"]==CLIENT
                    and claims["iss"]==issuer and type(claims["auth_time"]) is int
                    and requested<claims["auth_time"]<=int(time.time())<claims["exp"]
                    and auth["policies"]==auth["token_policies"]==[POLICY]
                    and not auth.get("identity_policies"), "unverified Staff approval")
            receipt = dict(challenge=challenge,expires=expires,subject=o.holder,holder=o.holder,action=ACTION,manifest=binding,
                           request_id=verified["request_id"],authenticated_at=claims["auth_time"],
                           policy=POLICY,client=CLIENT)
        finally:
            self.login.bao(["token","revoke","-self"],None,dict(env,BAO_TOKEN=auth["client_token"]))
        live()
        require(o.consume_device(binding,challenge,receipt["request_id"],digest(jwt.encode()),expires)
                is True, "unconfirmed consumption")
        return dict(receipt,revoked=True)
