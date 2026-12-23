"""Operator process only. No installed credentials, CLI or default binding."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
from stage_process import invoke
import time

import stage_native as native
from stage_native import require

INSTALLATION = None


def _value(value):
    require(type(value) is str and value and value.isascii() and value.isprintable()
            and not any(c.isspace() for c in value))
    return value


@contextmanager
def _profile(fields):
    # The dedicated, single-threaded launcher reserves FD 8 with /dev/null.
    # Do not overwrite an unexpected lock, socket, journal or previous grant.
    require(os.getresuid() == (0, 0, 0) and set(fields) == native.PROFILE
            and len(os.listdir("/proc/self/task")) == 1
            and os.path.samestat(os.stat("/dev/null"), os.fstat(8)))
    data = "".join(k+"="+_value(fields[k])+"\n" for k in sorted(fields)).encode("ascii")
    require(0 < len(data) <= 16384)
    saved = fcntl.fcntl(8, fcntl.F_DUPFD_CLOEXEC, 10)
    try:
        fd = os.memfd_create("restore-profile", os.MFD_ALLOW_SEALING | os.MFD_CLOEXEC)
        try:
            os.fchmod(fd, 0o600)
            require(os.write(fd, data) == len(data))
            fcntl.fcntl(fd, fcntl.F_ADD_SEALS, native.SEALS)
            os.dup2(fd, 8, inheritable=False)
        finally:
            os.close(fd)
        env = native.profile()
        try:
            yield env
        finally:
            env.clear()
    finally:
        try:
            os.dup2(saved, 8, inheritable=False)
        finally:
            os.close(saved)


class Executor:
    def __init__(self):
        require(INSTALLATION is not None)
        from stage_linode import Leases
        self.local = INSTALLATION
        self.linode = Leases()
        self.prepared = self.spent = False
        self.reader = self.token_hash = self.pair = None

    def _current(self):
        owner = native.INSTALLATION
        require(self.local is INSTALLATION and owner is self.reader.owner
                and owner.policy.executor is self and native.locked() == owner.lock
                and self.local.current(owner.attempt) is True)
        self.reader.check()
        return owner

    @contextmanager
    def _credentials(self, token, write):
        owner = self._current()
        fingerprint = native.digest(_value(token).encode("ascii"))
        if write:
            require(self.token_hash is not None and fingerprint != self.token_hash)
        else:
            self.token_hash = fingerprint
        # The same private state and restore-only enrollment are retained
        # across plan and apply. Only the Linode credential changes.
        require(self.pair is not None)
        state, join = self.pair
        require(type(state) is type(join) is tuple and len(state) == len(join) == 2)
        fields = dict(TF_VAR_linode_token=token, AWS_ACCESS_KEY_ID=state[0],
                      AWS_SECRET_ACCESS_KEY=state[1], TAILSCALE_OAUTH_CLIENT_ID=join[0],
                      TAILSCALE_OAUTH_CLIENT_SECRET=join[1])
        with _profile(fields) as env:
            other = native.digest(native.canonical({k: v for k, v in env.items()
                                                   if k != "TF_VAR_linode_token"}))
            if write:
                require(other == self.profile_hash)
            else:
                self.profile_hash = other
            yield env

    def prepare_once(self, reader):
        require(not self.prepared and type(reader) is native.Reader and not reader.env)
        self.prepared = True
        self.reader = reader
        owner = self._current()
        require(owner.plan is None and not owner.consumed)
        require(self.pair is None)
        self.pair = self.local.profile_once(owner.attempt)
        require(type(self.pair) is tuple and len(self.pair) == 2)
        with self.linode.plan_once() as token:
            with self._credentials(token, False) as env:
                reader.env = env
                reader.prepare()
                phrase = env["TF_VAR_state_passphrase"]
        reader.env = dict(TF_VAR_state_passphrase=phrase)
        require(self._current() is owner and owner.plan == reader.plan)

    def execute_once(self, fd, receipt, proof, end):
        require(self.prepared and not self.spent)
        self.spent = True
        owner = self._current()
        r = self.reader
        require(fd == r.fd and owner.consumed and end == owner.end and proof == owner.proof
                and owner.approved == native.digest(proof[0]+proof[1])
                and "spend-claimed" in owner.journal.records)
        with self.linode.apply_once(fd, receipt, proof, end) as token:
            with self._credentials(token, True) as profile:
                owner._check()
                require(self._current() is owner and native.digest(native.sealed(fd)) == owner.plan
                        and native.sealed(fd) == r.saved and Path.cwd() == r.cwd)
                env = dict(profile, PATH="/usr/bin:/bin", HOME=os.environ["HOME"],
                           TF_IN_AUTOMATION="1", CHECKPOINT_DISABLE="1", TF_WORKSPACE="default")
                try:
                    owner._budget(60)
                    require(self.local.claim_execution(owner.attempt, owner.approved) is True)
                    require(self._current() is owner and native.sealed(fd) == r.saved)
                    owner._budget(60)
                    left = min(55, end-time.time()-3, owner.limit-time.monotonic()-3)
                    require(left > 0)
                    invoke(r, ["apply", "-input=false", "-lock-timeout=0s",
                               "/proc/self/fd/" + str(fd)], env, left, saved=True)
                finally:
                    env.clear()
        return self.local.reconcile_once(owner.attempt, owner.approved) is True
