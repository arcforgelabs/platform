"""Bind the single planner session to its original issuer. No live defaults."""
from contextlib import contextmanager
from dataclasses import replace

import stage_witness as witness
from stage_session import Session, Ports, _check, require, linode, transport
import os
import time


def _current(pins, peers, account, fence):
    peer=linode.INSTALLATION
    require(type(peer) is transport.Planner and peer.pins is peers and peer.account == account)
    if peer.final_ack is True:
        # The Linode worker exits after its authenticated retirement reply.
        # Closing a failed exchange also clears phase, without this acknowledgement.
        require(peer.phase is None and peer.busy is False and peers.planner.pid==os.getpid()
                and peers.watch is pins.watch and peers.attempt is pins.attempt
                and time.monotonic_ns()<pins.deadline_ns and time.time()<pins.window.end)
        for party in (peers.planner,pins.watch,pins.owner,pins.broker,pins.issuer):
            party.alive()
    else:
        _check(pins,peers,account)
    return fence.exclusive(pins.attempt) is True
from stage_issuer_channel import Client


def bind(account, execution, *, pricing, approval, reports):
    """Build one session with the same pricing and approval used to check the raw fence."""
    require(callable(reports))
    @contextmanager
    def session(pins, peers, receive):
        _check(pins, peers, account)
        with execution(pins, peers, receive) as ports:
            require(type(ports) is Ports and ports.issuer is None)
            def current(original):
                require(original is pins)
                return _current(original,peers,account,ports.fence)
            client = Client(pins, peers.planner, current)
            try:
                with witness.reporting(reports, pins) as reporter:
                    fence = witness.Fence(ports.fence, reporter, issuer=client,
                                          custody=ports.custody, retirement=ports.retirement,
                                          execution=ports.execution, pricing=pricing, approval=approval)
                    yield replace(ports, issuer=client, fence=fence)
                require(client.finished is True and client.state=="spent")
            finally:
                client._close()
    return Session(account, pricing, approval, session)
