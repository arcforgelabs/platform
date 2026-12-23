"""Private owner process only. No provider login or path supplied by a caller."""
from contextlib import contextmanager
from pathlib import Path
import os
import re
import sys
import time

import stage_launch as launch
from stage_ipc import require
from stage_worker import Installation, Owner

# Build-time pins from reviewed source, boot bundle and public identity inventory.
SOURCE = BUNDLE = PRINCIPAL = None
IDS = dict(owner=721, watch=722, broker=723, issuer=724, linode=725)


def _process():
    require(sys.flags.isolated and sys.dont_write_bytecode
            and sys.argv == [str(launch.BASE / "owner")]
            and os.getresuid() == os.getresgid() == (IDS["owner"],)*3
            and not os.getgroups() and os.getppid() > 1
            and Path("/proc/self/cgroup").read_text() == "0::/system.slice/writerstage.service/peers\n")


def _current(pins):
    _process()
    window, attempt = pins.window, pins.attempt
    window.check(attempt)
    require(window.source == SOURCE and window.digest == BUNDLE
            and window.uid == IDS["watch"] and 1170 <= window.end - window.start <= 1200
            and 0 < pins.deadline_ns - time.monotonic_ns() <= 1200_000_000_000
            and pins.owner.pid == os.getpid())
    peers = [getattr(pins, role) for role in launch.ROLES]
    require(len({p.pid for p in peers}) == len(peers))
    for role, peer in zip(launch.ROLES, peers, strict=True):
        require(peer.uid == peer.gid == IDS[role])
        peer.alive()
    return True


@contextmanager
def _open(pins):
    require(_current(pins) is True)
    yield Owner(PRINCIPAL)


def worker(role):
    require(role == "owner")
    _process()
    for value, size in ((SOURCE,40),(BUNDLE,64),(PRINCIPAL,32)):
        require(type(value) is str and len(value) == size and value != "0"*size
                and re.fullmatch("[0-9a-f]+", value))
    return Installation(role, _current, _open)
