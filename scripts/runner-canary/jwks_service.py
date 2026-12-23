"""Masked public-key helper. Factory validation never starts a listener."""
import os
import pwd
import time

import dispatch_jwks
from install_service import require


def _verify():
    uid, dispatch_group = dispatch_jwks._directory()
    helper = pwd.getpwnam("writer-jwks")
    require(helper.pw_uid == uid and helper.pw_shell == "/usr/sbin/nologin"
            and helper.pw_gid == os.getgid() == os.getegid() > 0
            and helper.pw_gid != dispatch_group
            and not set(os.getgroups()).difference({helper.pw_gid})
            and not os.path.lexists(dispatch_jwks.PATH))


def factory():
    _verify()

    def serve():
        _verify()
        end = time.monotonic() + 1800
        with dispatch_jwks.listener() as listener:
            for _ in range(64):
                left = end - time.monotonic()
                require(left > 3)
                listener.settimeout(left - 3)
                conn, _ = listener.accept()
                with conn:
                    dispatch_jwks.serve_one(conn)

    return serve
