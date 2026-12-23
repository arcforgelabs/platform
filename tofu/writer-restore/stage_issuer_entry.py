"""Private issuer process only. No provider login or path supplied by a caller."""
from pathlib import Path
import os
import re
import sys
import time

import stage_launch as launch
from stage_ipc import require
from stage_issuer_channel import issuer_installation

# Build-time pins from reviewed source, boot bundle and public identity inventory.
SOURCE = BUNDLE = None
IDS = dict(owner=721, watch=722, broker=723, issuer=724, linode=725)


def _process():
    require(sys.flags.isolated and sys.dont_write_bytecode
            and sys.argv == [str(launch.BASE / "issuer")]
            and os.getresuid() == os.getresgid() == (IDS["issuer"],)*3
            and not os.getgroups() and os.getppid() > 1
            and Path("/proc/self/cgroup").read_text() == "0::/system.slice/writerstage.service/peers\n")


def _current(pins):
    _process()
    window, attempt = pins.window, pins.attempt
    window.check(attempt)
    require(window.source == SOURCE and window.digest == BUNDLE
            and window.uid == IDS["watch"] and 1170 <= window.end - window.start <= 1200
            and 0 < pins.deadline_ns - time.monotonic_ns() <= 1200_000_000_000
            and pins.issuer.pid == os.getpid())
    peers = [getattr(pins, role) for role in launch.ROLES]
    require(len({p.pid for p in peers}) == len(peers))
    for role, peer in zip(launch.ROLES, peers, strict=True):
        require(peer.uid == peer.gid == IDS[role])
        peer.alive()
    return True


def worker(role):
    require(role == "issuer")
    _process()
    for value, size in ((SOURCE,40),(BUNDLE,64)):
        require(type(value) is str and len(value) == size and value != "0"*size
                and re.fullmatch("[0-9a-f]+", value))
    return issuer_installation(launch.resolve_planner, _current)
