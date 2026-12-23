"""Reviewed root controller only. No CLI, no account selection or permit renewal."""
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import stat
import subprocess

import package_expiry as expiry
import pickup_gate as pickup
import stage_service as service
import stage_unit as unit

ENTRY = Path("/usr/local/sbin/writerstage-pickup")
RULE = b'samuel ALL=(root) NOPASSWD: /usr/local/sbin/writerstage-pickup ""\n'
_PENDING = ".writerstage-2059.pending"
_need = service._need


def _pinned(entry_hash):
    unit._trusted(ENTRY.parent)
    unit._pinned(ENTRY,entry_hash)
    st = ENTRY.lstat()
    _need(st.st_gid==0 and stat.S_IMODE(st.st_mode)==0o700
          and "system.posix_acl_access" not in os.listxattr(ENTRY))


def _publish(folder):
    rename=ctypes.CDLL(None,use_errno=True).renameat2
    rename.argtypes=(ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
    rename.restype=ctypes.c_int
    _need(rename(folder,os.fsencode(_PENDING),folder,os.fsencode(expiry.STAFF.name),1)==0)
    os.fsync(folder)


def publish_once(owner,reservation,entry_hash):
    """Hold the dedicated operator lock. Expiry never waits on this lock."""
    _need(os.getresuid()==os.getresgid()==(0,)*3 and sha256(RULE).hexdigest()==expiry.STAFF_SHA256)
    unit._trusted(expiry.STAFF.parent)
    _pinned(entry_hash)
    unit._absent(expiry.STAFF)
    pending=expiry.STAFF.parent/_PENDING
    unit._absent(pending)
    _need(owner.staff_denied() is True and owner.hardware_operator("samuel") is True
          and owner.ready(reservation,entry_hash) is True and expiry.guarded(reservation) is True)
    pickup._claim("publish",dict(reservation=reservation,entry=entry_hash))
    folder=os.open(pending.parent,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:
        out=os.open(_PENDING,os.O_NOFOLLOW|os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600,dir_fd=folder)
        try:
            _need(not os.listxattr(out) and os.write(out,RULE)==len(RULE))
            os.fchmod(out,0o440)
            os.fsync(out)
        finally:
            os.close(out)
        unit._pinned(pending,expiry.STAFF_SHA256)
        subprocess.run(("/usr/sbin/visudo","-c","-f",str(pending)),check=True,timeout=3,
                       stdin=service._NULL,stdout=service._NULL,stderr=service._NULL,
                       cwd="/",env=service._ENV)
        _pinned(entry_hash)
        unit._absent(expiry.STATE/"picked")
        _need(owner.ready(reservation,entry_hash) is True and expiry.guarded(reservation) is True)
        _publish(folder)
        unit._pinned(expiry.STAFF,expiry.STAFF_SHA256)
        _need(expiry.guarded(reservation) is True and owner.exact_command_only() is True)
        return True
    except BaseException:
        try:
            expiry._cancel_publication()
        finally:
            expiry._staff_off()
        raise
    finally:
        os.close(folder)
