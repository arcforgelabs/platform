"""One armed planner child. No CLI, activation, live defaults or retry."""
from dataclasses import dataclass
import os
import time
from threading import Lock

import stage_custody as custody
import stage_execute as execute
import stage_ipc as ipc
import stage_linode as linode
import stage_linode_ipc as transport
import stage_link as link
import stage_native as native
import stage_owner as owner
import stage_purchase_key as purchase
from stage_native import require


_ONCE = Lock()


@dataclass(frozen=True, repr=False)
class Ports:
    """Only the protected execution context can supply these capabilities."""
    link_pins: link.Pins
    custody: object
    endpoint: object
    fence: object
    issuer: object
    retirement: object
    execution: object


def _clean():
    require(owner.SOURCE is owner.DIGEST is owner.AUTHORITY is owner.RETIREMENT is None
            and owner.PRIVATE_PLAN is owner.PLAN_LINK is link.SPEND is None
            and execute.INSTALLATION is linode.INSTALLATION is native.INSTALLATION is None)


def _check(pins, peers, account):
    require(type(pins) is ipc.Pins and type(peers) is transport.Pins
            and pins.window is peers.window and pins.attempt is peers.attempt
            and pins.watch is peers.watch and pins.deadline_ns == peers.deadline_ns
            and peers.account == account and peers.planner.pid == os.getpid()
            and os.getresuid() == os.getresgid() == (0,)*3 and not os.getgroups()
            and len(os.listdir("/proc/self/task")) == 1)
    require(transport.validate(peers) == pins.window.check(pins.attempt))
    parties = (pins.owner, pins.watch, pins.broker, pins.issuer, peers.planner, peers.linode)
    require(len({p.pid for p in parties}) == len({p.pidfd for p in parties}) == len(parties))
    for p in parties:
        p.alive()


@dataclass(frozen=True, repr=False)
class Session:
    account: str
    pricing: object
    approval: object
    execution: object

    def run_once(self, pins, peers, receive, accept):
        """Called by the armed guard. Any failure must terminate this child.

        execution(pins, peers, receive) must yield Ports under the original
        custody lock (FD9), passphrase (FD7) and empty profile slot (FD8).
        Acquire receive(pins, peers.planner) lazily in profile_once, never
        while entering the context. Finish that handshake after delivery,
        before child exit. The external guard independently proves shutdown.
        """
        require(_ONCE.acquire(blocking=False))
        _clean()
        _check(pins, peers, self.account)
        delivered = closed = False
        with self.execution(pins, peers, receive) as ports:
            require(type(ports) is Ports and type(ports.link_pins) is link.Pins)
            lp = ports.link_pins
            require(lp.source == pins.window.source and lp.bundle == pins.window.digest
                    and type(lp.end) is int and time.time() < lp.end <= pins.window.end)
            roles = (self.pricing, self.approval, ports.execution, ports.custody,
                     ports.fence, ports.issuer, ports.retirement)
            require(all(x is not None for x in roles) and len({id(x) for x in roles}) == len(roles)
                    and callable(self.pricing.quote) and callable(self.approval.sign_exact))
            lock = native.locked()
            with accept() as peer:
                _clean()
                _check(pins, peers, self.account)
                require(type(peer) is transport.Planner and peer.pins is peers
                        and peer.account == self.account and peer.phase == "plan" and peer.seq == 0
                        and all(x is not peer for x in roles))
                peer._check()
                try:
                    linode.INSTALLATION = peer
                    execute.INSTALLATION = ports.execution
                    executor = execute.Executor()
                    policy = link.SPEND = link.Spend(self.account, purchase.KEY, self.pricing,
                                                     self.approval, executor)
                    planner = owner.PLAN_LINK = native.INSTALLATION = link.Link(lp, ports.custody)
                    owner.SOURCE, owner.DIGEST = lp.source, lp.bundle
                    require(native.locked() == lock and custody.deliver(
                        pins.window, ports.endpoint, ports.fence, ports.issuer, ports.retirement) is True)
                    require(native.locked() == lock and owner.PRIVATE_PLAN is None
                            and planner is owner.PLAN_LINK is native.INSTALLATION
                            and planner.policy is policy is link.SPEND
                            and planner.completed is True and planner.attempt is pins.attempt
                            and planner.consumed is True and planner.closed is True
                            and owner.AUTHORITY is planner.authority and owner.RETIREMENT is ports.retirement
                            and execute.INSTALLATION is ports.execution and executor.spent is True
                            and executor.reader is executor.pair is None
                            and linode.INSTALLATION is peer and peer.phase is None and peer.busy is False)
                    delivered = True
                finally:
                    owner.SOURCE = owner.DIGEST = owner.AUTHORITY = owner.RETIREMENT = None
                    owner.PLAN_LINK = link.SPEND = native.INSTALLATION = None
                    execute.INSTALLATION = linode.INSTALLATION = None
            require(delivered and native.locked() == lock)
            _clean()
            closed = True
        require(closed and time.monotonic_ns() < pins.deadline_ns and time.time() < pins.window.end)
        _clean()
        return True
