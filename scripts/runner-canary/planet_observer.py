"""Private pilot-only proof sources. No CLI credential or provider bearer to observer."""
from dataclasses import asdict
import json
import os
import secrets
import stat
import time
from types import SimpleNamespace

import planet_rotation as db
from planet_watchdog import PHASES, DOMAIN
from install_service import require
from supervised_install import canonical, digest


class LoginProbe:
    """Local to the existing credential boundary. Export only status(), never inputs."""
    def __init__(self, pair, config):
        self.pin = digest(asdict(pair))
        self.root = config.directory
        self.installation = pair.installation
        self.client = SimpleNamespace(host=config.host, branch=config.branch)
        self.roles = {r.label:r for r in config.roles}
        require(tuple(self.roles)==db.LABELS and self.installation==
                digest([db.BASE,config.host,config.branch,[asdict(r) for r in config.roles]]))
        self.pending = {}
        self.checked = set()

    def __call__(self, order, label, issued, replacement):
        require(order.installation==self.installation
                and label in dict(db.SLOTS[order.operation,order.lane]).values())
        key = digest(asdict(order)), label
        role = self.roles[label]
        if replacement is None:
            require(key not in self.pending and key not in self.checked and time.time()<order.end)
            db._login(self.client,role,issued,stale=False)
            self.pending[key] = digest(issued)
        else:
            require(key not in self.checked and secrets.compare_digest(self.pending[key],digest(issued))
                    and replacement["password"]!=issued["password"])
            db._login(self.client,role,issued,stale=True)
            db._login(self.client,role,replacement,stale=False)
            del self.pending[key]
            self.checked.add(key)
        return True

    def status(self, pin, order, label):
        require(pin==self.pin and type(order) is db.Order and order.installation==self.installation
                and db.RUN_ID.fullmatch(order.run) and label in dict(db.SLOTS[order.operation,order.lane]).values())
        key = digest(asdict(order)), label
        if key in self.checked:
            return "retired"
        # A successful provider response is distinct from a successful SQL
        # probe. This proof allows cleanup only, never credential release.
        db.private(self.root)
        path = self.root/f"rotate-{order.run}-{order.lane}-{label}-issue-returned"
        if not path.exists():
            return "unknown"
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and info.st_nlink==1
                and stat.S_IMODE(info.st_mode)==0o600 and 0<info.st_size<4096
                and json.loads(path.read_bytes(),object_pairs_hook=db._unique)==
                dict(order=key[0],installation=self.installation))
        return "acknowledged"


class Observer:
    """Separate process. Bind only authenticated, fixed-purpose peer operations."""
    def __init__(self, *, inventory, active, challenge_armed, challenge, denied, status, load, sign):
        self.inventory = inventory
        self.pin = inventory.pin
        self.active, self.challenge, self.denied = active,challenge,denied
        self.status, self.load, self.sign = status,load,sign
        self.target = digest(asdict(inventory.t))
        self.challenge_armed = challenge_armed

    def _armed(self, pin):
        require(pin==self.pin and self.active(pin)==self.target
                and self.inventory.inspect()==self.target)

    def token(self, pin, ref, nonce):
        require(pin==self.pin and ref==self.inventory.t.pair.token_ref and db.SHA256.fullmatch(nonce))
        self._armed(pin)
        response = self.challenge(pin,ref,nonce)
        require(db.SHA256.fullmatch(response))
        return self.sign(db.TOKEN_DOMAIN+canonical(dict(pair=pin,token_ref=ref,nonce=nonce,challenge=response)))

    def _order(self, slot):
        # The protected issuer-side review log, never supplied by the requesting worker.
        order = self.load(self.pin,slot)
        require(type(order) is db.Order and (order.operation,order.lane)==PHASES[slot]
                and order.installation==self.inventory.t.pair.installation)
        return order

    def _retired(self,order):
        for _,label in db.SLOTS[order.operation,order.lane]:
            require(self.status(self.pin,order,label)=="retired")

    def prove(self,event,pin,slot,nonce):
        require(pin==self.pin and db.SHA256.fullmatch(nonce) and type(slot) is int)
        order = None
        if event=="parent-absent-and-token-denied":
            require(slot==len(PHASES) and self.inventory.absent() is True
                    and self.denied() is True)
        elif event=="parent-cutoff-armed":
            require(slot==-1)
            self._armed(pin)
            require(self.challenge_armed(pin,nonce)==self.target)
        else:
            require(0<=slot<len(PHASES))
            order = self._order(slot)
            if event=="parent-armed-and-prior-retired":
                self._armed(pin)
                for i in range(slot):
                    self._retired(self._order(i))
            elif event=="old-logins-denied-no-sessions":
                self._retired(order)
            else:
                label = event.removeprefix("reset-settled-")
                require(event=="reset-settled-"+label and label in dict(db.SLOTS[order.operation,order.lane]).values()
                        and self.status(pin,order,label)=="acknowledged")
        body = dict(event=event,pair=pin,slot=slot,nonce=nonce,order=None if order is None else digest(asdict(order)))
        return self.sign(DOMAIN+canonical(body))
