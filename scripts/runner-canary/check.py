"""Unprivileged sealed-bundle import checks."""
import os
from pathlib import Path
import pwd
import sys

ROLES = ("writer-observer", "writer-supervisor", "writer-restore", "writer-dispatch", "writer-jwks", "writer-issuer")
CODE = Path("/opt/writer-recovery")
STATE = Path("/var/lib")


def check(account):
    if account not in ROLES or os.geteuid() != pwd.getpwnam(account).pw_uid or not os.geteuid():
        raise PermissionError("Wrong recovery identity")
    for name in ROLES:
        directory = STATE / name
        if name == account:
            info = directory.lstat()
            if info.st_uid != os.geteuid() or info.st_mode & 0o7777 != 0o700:
                raise PermissionError("Unsafe recovery directory")
        elif any(os.access(directory, bit) for bit in (os.R_OK, os.W_OK, os.X_OK)):
            raise PermissionError("Shared recovery state")
    sys.path.insert(0, str(CODE))
    from fence_socket import Client, serve
    if account == "writer-issuer":
        import issuer_projection, issuer_service, requester_peer
        if issuer_projection.PREVIEW is not None or issuer_service.INSTALLATION is not None:
            raise PermissionError("Unexpected issuer binding during sealed check")
        return requester_peer.issuer, issuer_projection.serve, issuer_service.main
    if account == "writer-jwks":
        from jwks_service import factory
        return factory()
    if account == "writer-dispatch":
        from dispatch_transport import serve_one
        import dispatch_windows
        if dispatch_windows.INSTALLATION is not None:
            raise PermissionError("Unexpected workstation binding")
        import cloud_https, cloud_peer, release_snapshot, dispatch_channel, dispatch_evidence, github_evidence
        import cloud_listener, cloud_readers
        if cloud_listener.INSTALLATION is not None or cloud_listener.cloud_assignment.AUTHORITY is not None:
            raise PermissionError("Unexpected dispatch binding during sealed check")
        from jwt.algorithms import get_default_algorithms
        get_default_algorithms()["RS256"]
        return Client, serve_one, release_snapshot.owner, cloud_https.Stream, cloud_peer.google
    if account == "writer-supervisor":
        from dispatch_fence import Authority
        return Authority.release, serve
    if account == "writer-observer":
        from restore_collector import Collector
        return Collector
    from restore_service import restore
    from writer_control import role
    role("00000000-0000-4000-8000-000000000001", "100.64.0.10", "restore")
    return restore


if __name__ == "__main__":
    if not (sys.flags.isolated and sys.flags.dont_write_bytecode and Path(__file__) == CODE / "check.py"):
        raise SystemExit(1)
    check(sys.argv[1])
