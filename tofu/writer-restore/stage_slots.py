"""Private planner descriptor placement. Only used in the new single-threaded child."""
from dataclasses import replace
import fcntl
import os

from stage_ipc import require


def reserve(pins, linode, launcher, watchdog, pipe):
    """Move known descriptors, never overwrite an unknown descriptor."""
    roles = ("owner", "watch", "broker", "issuer")
    people = (linode, launcher, watchdog, *(getattr(pins, name) for name in roles))
    for p in people:
        p.alive()
    originals = [p.pidfd for p in people] + [pipe]
    require(len(set(originals)) == 8 and min(originals) > 2
            and len(os.listdir("/proc/self/task")) == 1)
    # The child exits immediately on failure, before any listener or issuance.
    copied = [fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10) for fd in originals]
    for fd in originals:
        os.close(fd)
    relocated = [replace(p, pidfd=fd) for p, fd in zip(people, copied)]
    for p in relocated:
        p.alive()
    placeholders = []
    try:
        # Fill gaps first so an unexpected open FD cannot be silently displaced.
        while True:
            fd = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
            placeholders.append(fd)
            if fd >= 9:
                break
        require(set((7,8,9)).issubset(placeholders))
    finally:
        for fd in placeholders:
            if fd not in (7,8,9):
                os.close(fd)
    pins = replace(pins, **dict(zip(roles, relocated[3:])))
    return pins, *relocated[:3], copied[-1]
