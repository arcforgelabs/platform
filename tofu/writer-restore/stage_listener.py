"""Root Staff listener. One verified service, one handoff, no operator arguments."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path

from stage_ipc import Party, Pins, require
from stage_launch import accounts, WORKERS
import stage_staff_channel as channel


def _party(stack, pid, uid, gid):
    fd = os.pidfd_open(pid)
    stack.callback(os.close, fd)
    party = Party(pid, uid, gid, fd)
    party.alive()
    return party


def _peers(stack, window, attempt, row):
    ids = accounts()
    parties = {}
    # The authenticated supervisor sampled all five while gated. Never
    # rediscover workers by counting live provider subprocesses afterward.
    require(row["pin"] == window.check(attempt) and row["end"] == window.end
            and len({row[role] for role in WORKERS}) == len(WORKERS))
    for role in WORKERS:
        pid = row[role]
        uid, gid = ids[role]
        party = _party(stack, pid, uid, gid)
        proc = Path("/proc") / str(pid)
        fields = dict(line.split(":", 1) for line in (proc / "status").read_text().splitlines())
        require((proc / "cgroup").read_text() == channel.GROUP
                and int(fields["PPid"]) == row["launcher"]
                and fields["Uid"].split() == [str(uid)]*4
                and fields["Gid"].split() == [str(gid)]*4)
        parties[role] = party
    require(parties["watch"].uid == window.uid)
    for party in parties.values():
        party.alive()
    linode = parties.pop("linode")
    return Pins(**parties, window=window, attempt=attempt, deadline_ns=row["deadline_ns"]), linode


@contextmanager
def bound(window, attempt):
    """The caller binds connect_once to this closure before service.start_once."""
    require(os.getresuid() == os.getresgid() == (0, 0, 0))
    with ExitStack() as stack:
        staff = _party(stack, os.getpid(), 0, 0)
        accept = stack.enter_context(channel.listen(window, attempt))
        used = False

        @contextmanager
        def connect_once(row):
            nonlocal used
            require(not used and os.getpid() == staff.pid)
            used = True
            pins, _ = _peers(stack, window, attempt, row)
            with accept(pins, staff) as sender:
                yield sender
        yield connect_once
