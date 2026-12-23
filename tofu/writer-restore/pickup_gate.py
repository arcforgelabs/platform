"""One already-admitted process only. No launcher, token input or provider operations."""
from hashlib import sha256
import os
from pathlib import Path
import re
import stat

import package_expiry as expiry
import stage_service as service
import stage_unit as unit

_need = service._need
ROOT = Path("/var/lib/writerstage-pickup")


def _claim(name, data):
    unit._trusted(ROOT)
    fd = os.open(ROOT, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        _need(stat.S_IMODE(os.fstat(fd).st_mode) == 0o700)
        body = service._line(data)
        service._claim(fd, name, body)
        _need(service._record(ROOT/name) == body)
    finally:
        os.close(fd)


class Pickup:
    """Construct only from the protected controller under the original lock."""
    def __init__(self, reservation, owner):
        expiry._pins()
        _need(re.fullmatch("[a-f0-9]{64}",reservation) and os.getresuid()==os.getresgid()==(0,)*3)
        self.owner = owner
        self.reservation = reservation
        self.identity = dict(reservation=reservation, boot=expiry._boot(), pid=os.getpid(),
                             ticks=expiry._owner(os.getpid()), package=expiry.PACKAGE,
                             staff=expiry.STAFF_SHA256)
        self.pin = sha256(service._line(self.identity)).hexdigest()
        self._admitted_once = False

    def close_admission_once(self, reservation, pid):
        _need(not self._admitted_once and reservation==self.reservation and pid==os.getpid()==self.identity["pid"])
        _need(self.owner.pickup_owned(self.pin) is True
              and self.owner.retirement_armed(self.pin) is True
              and expiry.guarded(reservation) is True)
        unit._trusted(expiry.STAFF.parent)
        unit._pinned(expiry.STAFF,expiry.STAFF_SHA256)
        try:
            _claim("claimed", self.identity)
        finally:
            expiry._staff_off()
        _need(self.staff_denied() and self.owner.retirement_armed(self.pin) is True)
        expiry.picked(reservation)
        _claim("closed", dict(pin=self.pin))
        self._admitted_once = True
        return self.pickup_current(reservation,pid)

    def staff_denied(self):
        unit._absent(expiry.STAFF)
        return self.owner.staff_denied() is True

    def pickup_current(self,reservation,pid):
        _need(self._admitted_once and reservation==self.reservation and pid==os.getpid()==self.identity["pid"]
              and self.identity["boot"]==expiry._boot() and expiry._owner(pid)==self.identity["ticks"])
        _need(service._record(ROOT/"claimed")==service._line(self.identity)
              and service._record(ROOT/"closed")==service._line(dict(pin=self.pin)))
        return (self.staff_denied() and expiry.guarded(reservation) is True
                and self.owner.pickup_owned(self.pin) is True
                and self.owner.retirement_armed(self.pin) is True)

    def logins_retired(self,reservation):
        return (self.pickup_current(reservation,os.getpid())
                and self.owner.logins_retired(self.pin) is True)

    def record_retirement(self,reservation,role,accepted):
        _need(reservation==self.reservation and role in ("linode","cloudflare")
              and type(accepted) is bool)
        self._admitted_once = False
        _claim(role, dict(pin=self.pin,command_accepted=accepted))
        # A successful command never establishes independent denial by itself.
        return self.owner.retirement_observed(self.pin,role,accepted) is True
