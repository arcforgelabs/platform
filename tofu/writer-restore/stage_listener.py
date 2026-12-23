"""Root Staff listener. One verified service, one handoff, no operator arguments."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path

from stage_ipc import Party, Pins, require
from stage_launch import accounts, UNIT
import stage_staff_channel as channel


def _party(stack, pid, uid, gid):
    fd = os.pidfd_open(pid)
    stack.callback(os.close, fd)
    party = Party(pid, uid, gid, fd)
    party.alive()
    return party


def _peers(stack, window, attempt, broker, deadline):
    roles = {pair: role for role, pair in accounts().items()}
    parties = {}
    # Called inside stage_service._identities' lifetime. The separately
    # authenticated broker pidfd stays open throughout this exchange.
    ids = (UNIT / "peers/cgroup.procs").read_text().split()
    require(len(ids) == len(set(ids)) == 4)
    for pid in map(int, ids):
        proc = Path("/proc") / str(pid)
        fd = os.pidfd_open(pid)
        stack.callback(os.close, fd)
        fields = dict(line.split(":", 1) for line in (proc / "status").read_text().splitlines())
        uid, gid = int(fields["Uid"].split()[0]), int(fields["Gid"].split()[0])
        role = roles.pop((uid, gid))
        party = Party(pid, uid, gid, fd)
        require((proc / "cgroup").read_text() == channel.GROUP
                and fields["Uid"].split() == [str(uid)]*4
                and fields["Gid"].split() == [str(gid)]*4)
        parties[role] = party
    require(not roles and parties["broker"].pid == broker and parties["watch"].uid == window.uid)
    for party in parties.values():
        party.alive()
    return Pins(**parties, window=window, attempt=attempt, deadline_ns=deadline)


@contextmanager
def bound(window, attempt):
    """The caller binds connect_once to this closure before service.start_once."""
    require(os.getresuid() == os.getresgid() == (0, 0, 0))
    with ExitStack() as stack:
        staff = _party(stack, os.getpid(), 0, 0)
        accept = stack.enter_context(channel.listen(window, attempt))
        used = False

        @contextmanager
        def connect_once(broker, deadline):
            nonlocal used
            require(not used and os.getpid() == staff.pid)
            used = True
            pins = _peers(stack, window, attempt, broker, deadline)
            with accept(pins, staff) as sender:
                yield sender
        yield connect_once
