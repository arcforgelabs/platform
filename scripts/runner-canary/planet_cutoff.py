"""Disabled, independent #2059 owner service. No role writes or access grants."""
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

import planet_rotation as db
from dispatch_fence import private
from github_evidence import _deadline, _unique
from install_service import require, record
from supervised_install import canonical, digest

CLI_SHA = "ab850096f6d2b056ffd77b29a62312564d10b43f412f384c54b797e7e00d397b"
ORG = "samuel-arcforge"
DATABASE = "arcforge-runner-jobs"
PREFIX = "organizations/" + ORG + "/service-tokens"
SCOPE = "connect_production_branch"
MINIMUM = re.compile(r"[a-zA-Z0-9_-]{1,128}")


@dataclass(frozen=True)
class Target:
    pair: object
    token_id: str
    token_name: str
    database_id: str
    access_id: str
    issued: int
    expires: int
    role: db.Role  # original dedicated claim identity for the fixed read probe
    branch: str
    host: str


def _time(raw):
    stamp = datetime.fromisoformat(raw.replace("Z","+00:00"))
    require(stamp.tzinfo is not None)
    return int(stamp.timestamp())


def _target(t):
    require(type(t) is Target and MINIMUM.fullmatch(t.token_id)
            and MINIMUM.fullmatch(t.database_id) and MINIMUM.fullmatch(t.access_id)
            and re.fullmatch("pilot-2059-[a-z0-9-]{1,60}",t.token_name)
            and sha256(t.token_id.encode()).hexdigest() == t.pair.token_ref
            and t.issued <= t.pair.start < t.pair.end and t.expires == t.pair.end
            and type(t.role) is db.Role and t.role.label == "claim"
            and MINIMUM.fullmatch(t.role.provider_id) and t.role.expiry > t.expires)
    return digest(asdict(t.pair))


def _command(cli, args):
    # Operator context only. Never use or export a service-token override.
    require(cli.is_absolute() and cli.resolve(strict=True) == cli
            and sha256(cli.read_bytes()).hexdigest() == CLI_SHA
            and not any(k.upper().startswith(("PSCALE_","PLANETSCALE_","SSLKEYLOGFILE"))
                        for k in os.environ))
    result = subprocess.run([str(cli), *args, "--org", ORG, "--format", "json"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            cwd=cli.parent, timeout=5, check=False)
    require(result.returncode==0 and len(result.stdout) <= 1048576)
    return result.stdout


class Inventory:
    """Owner's pinned CLI, or an independent approved metadata reader."""
    def __init__(self, target, cli):
        self.pin = _target(target)
        self.t, self.cli = target, Path(cli)

    def _read(self, suffix):
        return json.loads(_command(self.cli,["api",PREFIX+suffix]),object_pairs_hook=_unique)

    def identity(self):
        # The organization, provider ID and creation epoch are immutable.
        # Never let changed permissions, label or TTL veto containment.
        t = self.t
        require(_target(t)==self.pin)
        row = self._read("/"+t.token_id)
        require(row["id"]==t.token_id and _time(row["created_at"])==t.issued)
        return row

    def inspect(self):
        t = self.t
        row = self.identity()
        require(row["name"]==t.token_name and _time(row["expires_at"])==t.expires
                and row.get("token") is None and row.get("plain_text_refresh_token") is None
                and row.get("oauth_accesses_by_resource") is None)
        access, = row["service_token_accesses"]
        require(access["id"]==t.access_id and access["access"]==SCOPE
                and access["resource_name"]==DATABASE and access["resource_id"]==t.database_id
                and access["resource_type"] in ("database","Database")
                and access["resource"]["id"]==t.database_id and access["resource"]["name"]==DATABASE
                and access["resource"]["deleted_at"] is None)
        return digest(asdict(t))

    def absent(self):
        # A failed GET or a paginated/truncated list never means absent.
        require(_target(self.t)==self.pin)
        raw = self._read("?page=1&per_page=100")
        rows = raw["data"]
        require(raw["type"]=="list" and type(rows) is list and raw["current_page"]==1
                and type(raw["total_count"]) is int and raw["total_count"]==len(rows)
                and raw["next_page"] is raw["prev_page"] is raw["next_page_url"] is raw["prev_page_url"] is None
                and len({r["id"] for r in rows})==len(rows)
                and all(MINIMUM.fullmatch(r["id"]) and r["id"]!=self.t.token_id
                        and r["name"]!=self.t.token_name for r in rows))
        return True


class Parent:
    """Sealed owner-only context, separate from both dispatch and observation."""
    def __init__(self, inventory, directory, original, observer_key):
        private(directory)
        self.inventory, self.root, self.original = inventory, directory, original
        self.t, self.pin = inventory.t, inventory.pin
        self.mark = dict(pair=self.pin, target=digest(asdict(self.t)))
        self.first = None
        self.verified = False
        self.observer = Ed25519PublicKey.from_public_bytes(observer_key)
        self.placement = None

    def _exists(self, name):
        try:
            path = self.root/name
            require(not path.is_symlink())
            row = json.loads(path.read_bytes(),object_pairs_hook=_unique)
        except FileNotFoundError:
            return False
        require(row==self.mark)
        return True

    def _credential(self):
        # Protected custody is write-once and retained through denial proof.
        identity, secret = self.original(self.pin,self.t.pair.token_ref)
        require(identity == self.t.token_id and re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,2048}",secret))
        stamp = sha256(secret.encode()).digest()
        require(self.first is None or secrets.compare_digest(stamp,self.first))
        self.first = stamp
        return secret

    def _probe(self, denied):
        # Same API, path and authentication mode as the actual writer.
        require("SSLKEYLOGFILE" not in os.environ)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_verify_locations(cafile=str(db.CA_FILE))
        require(ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED
                and getattr(ctx,"keylog_filename",None) is None)
        conn = db.HTTPSConnection(db.API,port=443,timeout=3,context=ctx)
        try:
            require(conn.debuglevel==0)
            conn.request("GET",db.BASE+self.t.role.provider_id,headers={
                "Authorization":"Bearer "+self._credential(), "Accept":"application/json",
                "Connection":"close", "User-Agent":"arcforge-runner-2059"})
            reply = conn.getresponse()
            require(reply.status==(401 if denied else 200)
                    and reply.headers.get_content_type()=="application/json"
                    and reply.getheader("Location") is None and reply.getheader("Content-Encoding") is None)
            body = reply.read(65537)
            require(0<len(body)<=65536 and reply.length in (0,None))
            row = json.loads(body,object_pairs_hook=_unique)
            require(type(row) is dict)
            if not denied:
                role = self.t.role
                require(row["id"]==role.provider_id and row["name"]=="pilot-2059-claim"
                        and row["access_host_url"]==self.t.host and row["default"] is False
                        and row["inherited_roles"]==[] and row["with_replication"] is False
                        and row["username"]==role.user+"."+self.t.branch
                        and row["branch"]["id"]==self.t.branch and row["branch"]["name"]=="main")
        finally:
            conn.close()

    def arm(self):
        # The independently supervised process calls this before placement.
        require(not any(self.root.iterdir()) and time.time()<self.t.expires)
        require(self.inventory.inspect()==self.mark["target"])
        record(self.root,"matched",self.mark)
        self._probe(False)
        record(self.root,"armed",self.mark)
        self.verified = True

    def active(self, pin):
        require(pin==self.pin and self._exists("armed") and self.verified
                and not self._exists("delete") and time.time()<self.t.expires)
        return self.mark["target"]

    def challenge_armed(self, pin, nonce):
        require(db.SHA256.fullmatch(nonce))
        target = self.active(pin)
        if not self._exists("placed"):
            self.placement = (nonce,time.monotonic())
        return target

    def place(self, pin, ref, nonce, signature):
        from planet_watchdog import DOMAIN
        expected,started = self.placement
        self.placement = None
        require(ref==self.t.pair.token_ref and expected==nonce and time.monotonic()-started<5
                and self.active(pin)==self.mark["target"] and not self._exists("placed"))
        self.observer.verify(signature,DOMAIN+canonical(dict(event="parent-cutoff-armed",
                             pair=pin,slot=-1,nonce=nonce,order=None)))
        require(self.inventory.inspect()==self.mark["target"] and time.monotonic()-started<5)
        record(self.root,"placed",self.mark)
        return True

    def reader(self, pin, ref):
        # Private watchdog peer alone. No dispatch or observer operation.
        require(self.active(pin)==self.mark["target"] and ref==self.t.pair.token_ref
                and self._exists("placed"))
        return self.t.token_id,self._credential()

    def challenge(self, pin, ref, nonce):
        require(self.active(pin)==self.mark["target"] and ref==self.t.pair.token_ref and db.SHA256.fullmatch(nonce)
                and self._exists("placed"))
        return digest([nonce,self._credential()])

    def remove(self, pin, ref):
        require(pin==self.pin and ref==self.t.pair.token_ref and _target(self.t)==pin)
        fd = os.open(self.root,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if not self._exists("delete"):
                # A drifted or ambiguous ID is held, never guessed or replaced.
                self.inventory.identity()
                record(self.root,"delete",self.mark)
                try:
                    _command(self.inventory.cli,["service-token","delete",self.t.token_id])
                except Exception:
                    pass
        finally:
            os.close(fd)
        return self.denied()

    def denied(self):
        require(self._exists("delete") and self.inventory.absent())
        self._probe(True)
        # Without an initial known-good credential, absence is recorded outside
        # this service, but the original-token denial cannot be certified.
        require(self.verified and self._exists("armed"))
        return True

    def run(self, heartbeat):
        """Independent owner process, externally restarted on termination."""
        try:
            self.arm()
            hard = time.monotonic()+(self.t.expires-time.time())
            while time.monotonic()<hard and time.time()<self.t.expires and not self._exists("delete"):
                with _deadline():
                    alive = heartbeat(self.pin)
                if alive is not True:
                    break
                time.sleep(.5)
        finally:
            self.remove(self.pin,self.t.pair.token_ref)
