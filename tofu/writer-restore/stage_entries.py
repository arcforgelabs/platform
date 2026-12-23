"""Fixed isolated Python entry files. No installer, CLI selector or dynamic paths."""
from hashlib import sha256
import os
import sys

import stage_launch

INSTALLATION = None
_PREFIX = b"""import os, sys
try:
    if not sys.flags.isolated or not sys.dont_write_bytecode or len(sys.argv) != 1:
        os._exit(1)
    sys.path.insert(0, "/usr/lib/writerstage")
    import stage_sdk
    stage_sdk.activate()
    import stage_entries
    stage_entries.enter("""
_SUFFIX = b""")
finally:
    os._exit(1)
"""


def entries():
    return {name: _PREFIX + repr(name).encode("ascii") + _SUFFIX
            for name in ("launch", *stage_launch.WORKERS)}


def enter(name):
    try:
        if sys.argv != [str(stage_launch.BASE / name)]:
            os._exit(1)
        if name == "issuer":
            if INSTALLATION is not None:
                os._exit(1)
            import stage_issuer_entry
            installation = stage_issuer_entry
        elif name == "owner":
            if INSTALLATION is not None:
                os._exit(1)
            import stage_owner_entry
            installation = stage_owner_entry
        else:
            installation = INSTALLATION
        if installation is None:
            os._exit(1)
        if name == "launch":
            if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
                os._exit(1)
            os.setgroups([])
            window, attempt = installation.reserved_once()
            files = entries()
            hashes = {role: sha256(files[role]).hexdigest() for role in stage_launch.WORKERS}
            ok = stage_launch.supervise(window, attempt, hashes, installation.planner)
        elif name == "linode":
            if os.getuid() == 0 or os.getgid() == 0:
                os._exit(1)
            window, attempt, deadline, watch, planner = stage_launch.receive_linode()
            try:
                ok = installation.linode(window, attempt, deadline, watch, planner)
            finally:
                os.close(planner.pidfd)
                os.close(watch.pidfd)
        else:
            if name not in stage_launch.ROLES or os.getuid() == 0:
                os._exit(1)
            import stage_worker
            import stage_runtime
            stage_worker.bind(name, installation.worker(name))
            ok = stage_runtime.run(name)
        if ok is True:
            os._exit(0)
    finally:
        os._exit(1)
