"""Private restore plan held under platform-tofu's lock. No provider write command."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import importlib.util
import stat
import subprocess
import sys
import time


# Installed owner endpoint and immutable public pins only. Not supplied by a job.
INSTALLATION = None
LOCK = Path("/run/platform-tofu/writer-restore.lock")
SEALS = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
PROFILE = {"TF_VAR_linode_token", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
           "TAILSCALE_OAUTH_CLIENT_ID", "TAILSCALE_OAUTH_CLIENT_SECRET"}
VERSIONS = "286f72b246cbbd624584daa7fc5e5c702575a4b1335a869ed540e3a82cebd55b"


def require(ok):
    if not ok:
        raise RuntimeError("private restore review refused")


def digest(value):
    return sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def private(fd):
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
            and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size <= 16384)
    if info.st_nlink != 1:
        expected = {7: "writer-restore-state", 8: "restore-profile"}
        require(fd in expected and info.st_nlink == 0 and not os.get_inheritable(fd)
                and os.readlink(f"/proc/self/fd/{fd}") == f"/memfd:{expected[fd]} (deleted)"
                and fcntl.fcntl(fd, fcntl.F_GET_SEALS) & SEALS == SEALS)
    data = os.pread(fd, 16385, 0)
    require(len(data) == info.st_size and b"\x00" not in data)
    return data.decode()


def profile():
    passphrase = private(7).removesuffix("\n")
    require(len(passphrase) >= 32 and "\n" not in passphrase and "\r" not in passphrase)
    env = {}
    for line in private(8).splitlines():
        name, value = line.split("=", 1)
        require(name in PROFILE and name not in env and value and not any(c.isspace() for c in value))
        env[name] = value
    require(set(env) == PROFILE)
    env["TF_VAR_state_passphrase"] = passphrase
    return env


def locked():
    info = LOCK.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
            and not info.st_mode & 0o077 and os.path.samestat(info, os.fstat(9)))
    # Do not reacquire an abandoned lock. Inspect this inherited open description.
    lines = Path("/proc/self/fdinfo/9").read_text().splitlines()
    require(any(re.match(r"lock:\s+\d+: FLOCK\s+ADVISORY\s+WRITE\s+", line) for line in lines))
    return info.st_dev, info.st_ino


def sealed(fd):
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and not info.st_nlink and 0 < info.st_size <= 64 << 20
            and fcntl.fcntl(fd, fcntl.F_GET_SEALS) & SEALS == SEALS)
    blob = os.pread(fd, info.st_size, 0)
    require(len(blob) == info.st_size)
    envelope = json.loads(blob)
    require(set(envelope) == {"meta", "encrypted_data", "encryption_version"}
            and envelope["encryption_version"] == "v0"
            and set(envelope["meta"]) == {"key_provider.pbkdf2.state"}
            and type(envelope["encrypted_data"]) is str and envelope["encrypted_data"])
    return blob


class Reader:
    """Dedicated process. Pass only the receipt to the independent reviewer."""

    def __init__(self, owner, source, attempt, ticket, env, fd):
        self.owner, self.source, self.bundle = owner, source, owner.bundle
        self.attempt, self.ticket, self.env, self.fd = attempt, dict(ticket), env, fd
        self.core, self.sha = owner.core, owner.core_sha256
        self.cwd = Path.cwd()
        self.binding = digest(canonical(dict(source=source, bundle=self.bundle, nonce=attempt.nonce)))
        self.saved = self.plan = None
        self.issued = datetime.strptime(ticket["issued"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        self.limit = time.monotonic() + min(300, self.issued + 300 - time.time())
        self.started = False

    def check(self):
        locked()
        require(self.owner.matches(self.ticket) is True
                and INSTALLATION is self.owner and self.source == self.owner.source == self.attempt.source
                and self.bundle == self.owner.bundle == self.attempt.digest == self.ticket["digest"]
                and self.core == self.owner.core and self.sha == self.owner.core_sha256
                and Path.cwd() == self.cwd
                and re.fullmatch(r"/var/lib/platform-tofu-source/writer-restore\.[a-zA-Z0-9]{6}/tree/tofu/writer-restore",
                                 str(self.cwd))
                and Path(self.core).is_absolute() and digest(Path(self.core).read_bytes()) == self.sha
                and digest(Path("versions.tf").read_bytes()) == VERSIONS
                and self.owner.current(self.source, self.bundle, self.binding, self.plan) is True
                and self.owner.matches(self.ticket) is True
                and INSTALLATION is self.owner and time.monotonic() < self.limit
                and 0 <= time.time() - self.issued < 300)
        locked()

    def _run(self, args, *, plan=False, show=False):
        self.check()
        env = dict(PATH="/usr/bin:/bin", HOME=os.environ["HOME"], TF_IN_AUTOMATION="1",
                   CHECKPOINT_DISABLE="1", TF_WORKSPACE="default",
                   TF_VAR_state_passphrase=self.env["TF_VAR_state_passphrase"])
        if not show:
            env.update({k:v for k,v in self.env.items() if k.startswith("AWS_")})
        if plan:
            env.update(self.env)
            ticket = dict(self.ticket)
            require(self.owner.matches(ticket) is True)
            env["TF_VAR_boot_ticket"] = canonical(ticket).decode()
        try:
            if getattr(self, "supervised", False):
                from stage_process import invoke
                out = invoke(self, args, env, min(120, self.limit-time.monotonic()),
                             show=show, saved=plan or show)
            else:
                result = subprocess.run([self.core, *args], env=env, stdin=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, stdout=subprocess.PIPE if show else subprocess.DEVNULL,
                                        timeout=min(120, self.limit-time.monotonic()), check=False,
                                        pass_fds=(self.fd,) if plan or show else ())
                require(result.returncode == 0)
                out = result.stdout
        finally:
            env.clear()
        self.check()
        return out

    def prepare(self):
        require(not self.started)
        self.started = True
        self._run(["init", "-input=false", "-lockfile=readonly"])
        self._run(["plan", "-input=false", "-refresh=true", "-out=/proc/self/fd/" + str(self.fd)], plan=True)
        fcntl.fcntl(self.fd, fcntl.F_ADD_SEALS, SEALS)
        self.saved = sealed(self.fd)
        self.plan = digest(self.saved)
        require(self.owner.bind(self.binding, self.plan, self.fd) is True)
        self.check()

    def current(self, source, bundle, binding, plan):
        require((source, bundle, binding, plan) == (self.source, self.bundle, self.binding, self.plan)
                and self.saved is not None and self.saved == sealed(self.fd) and digest(self.saved) == plan)
        self.check()
        return True

    def show(self, saved):
        require(saved == self.saved and self.current(self.source, self.bundle, self.binding, self.plan))
        raw = self._run(["show", "-json", "/proc/self/fd/" + str(self.fd)], show=True)
        require(0 < len(raw) <= 16 << 20 and self.saved == sealed(self.fd))
        return raw


@contextmanager
def review(source, *, continuation=None):
    owner = INSTALLATION
    require(os.getuid() == os.geteuid() == 0 and owner is not None and owner.source == source
            and re.fullmatch("[a-f0-9]{40}", source) and re.fullmatch("[a-f0-9]{64}", owner.bundle))
    locked()
    env = profile() if continuation is None else {}
    path = Path(__file__).with_name("stage_plan.py")
    require(digest(path.read_bytes()) == owner.verifier_sha256)
    # This must durably consume the unique qualified offer before any plan.
    attempt, ticket = owner.claim(source, owner.bundle)
    fd = os.memfd_create("restore-private", os.MFD_ALLOW_SEALING | os.MFD_CLOEXEC)
    reader = executor = None
    try:
        identity = os.fstat(fd)
        reader = Reader(owner, source, attempt, ticket, env, fd)
        spec = importlib.util.spec_from_file_location("restore_gate", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.SOURCE, module.DIGEST, module.READER = source, reader.bundle, reader
        gate = module.review
        if continuation is None:
            reader.prepare()
        else:
            from stage_execute import Executor
            require(continuation is owner is INSTALLATION and type(owner.policy.executor) is Executor)
            reader.supervised = True
            executor = owner.policy.executor
            executor.prepare_once(reader)
        receipt = gate(attempt, reader.ticket, reader.saved)
        exact = canonical(receipt)
        reader.check()
        yield exact
        if continuation is not None:
            require(continuation is owner is INSTALLATION)
            authorization = continuation.approve(exact)
        reader.check()
        require(canonical(gate(attempt, reader.ticket, reader.saved)) == exact)
        if continuation is not None:
            require(continuation is owner is INSTALLATION and reader.fd == fd
                    and os.path.samestat(identity, os.fstat(fd)) and sealed(fd) == reader.saved)
            reader.check()
            continuation.commit(fd, identity, exact, authorization)
    finally:
        env.clear()
        if reader is not None:
            reader.env.clear()
            reader.ticket.clear()
            reader.saved = None
        if executor is not None:
            executor.reader = executor.pair = None
        os.close(fd)


def main():
    try:
        require(len(sys.argv) == 2)
        owner = INSTALLATION
        with review(sys.argv[1]) as receipt:
            require(owner is INSTALLATION)
            # No descriptor, private JSON, approval or apply operation crosses.
            owner.hold(receipt)
    except BaseException:
        pass
    # A review-only process must never signal completed boot or purchase.
    return 1


if __name__ == "__main__":
    sys.exit(main())
