"""Attended Staff coordinator. Never unwrap, forward to a job or restart."""
from contextlib import ExitStack
from dataclasses import replace
import stage_report_channels as channels
import stage_witness as witness
import os
import re

import stage_linode_ipc as ipc
import stage_linode_parent as parent
import stage_linode_staff as handoff
import stage_listener as listener
import stage_service as service
import stage_staff as cloud
from stage_ledger import require

INSTALLATION = None


def _send(channel, token, current):
    require(current() is True and channel.ready() is True and current() is True)
    require(channel.consume_once(token) is True and current() is True)
    require(channel.accept_once() is True and current() is True)


def _deliver(local, reservation, first, second):
    import package_expiry as expiry
    # The coordinator reserves one attempt only after both human approvals.
    with local.reserve_once(reservation) as site:
        require(site is service.INSTALLATION and site.current() is True and expiry.admitted(site) is True
                and local is INSTALLATION and local.bound(reservation, site) is True)
        window, attempt = site.window, site.attempt
        pin = window.check(attempt)
        with ExitStack() as stack:
            me = listener._party(stack, os.getpid(), 0, 0)
            accept = stack.enter_context(handoff.listen(window, attempt))
            broker = stack.enter_context(service.start_once())
            require(broker.local is site and broker.row["pin"] == pin)
            base, linode = listener._peers(stack, window, attempt, broker.row)
            planner = listener._party(stack, broker.row["planner"], 0, 0)
            pins = ipc.Pins(planner, linode, base.watch, window, attempt,
                            base.deadline_ns, local.account)
            require(ipc.validate(pins) == pin and local.peers_once(pin, pins) is True)
            vendor = stack.enter_context(accept(pins, me))

            def current():
                return (local is INSTALLATION and service.INSTALLATION is site
                        and local.bound(reservation, site) is True and site.current() is True
                        and expiry.admitted(site) is True and ipc.validate(pins) == pin)

            # The Cloudflare broker starts the state-key clock on delivery.
            # Reuse all eight pidfds, cutoff and independent withdrawal marker.
            # A distinct phase counter preserves the original broker exchange.
            guarded = service._Handoff(site, vendor, broker.row, broker.fds)
            _send(guarded, first, current)
            _send(broker, second, current)
        require(local.accepted(pin) is True)


def _retire(local, reservation, mint, role, wrap):
    # The obligation exists before login. Never pass a secret to the observer.
    if wrap is None:
        return
    accepted = False
    try:
        accepted = cloud._drop(mint, wrap) is True
    finally:
        require(local.record_retirement(reservation, role, accepted) is True)
    require(accepted)


def approve():
    """No arguments or retry. A false result always requires reconciliation."""
    global INSTALLATION
    root = INSTALLATION
    try:
        require(root is not None and not isinstance(root, witness.Staff))
        with ExitStack() as resources:
            def connect(pins):
                # _deliver closes its peer pidfds before accepted(). Keep a
                # private reference to this same watcher until the final report.
                pins.watch.alive()
                fd = os.dup(pins.watch.pidfd)
                resources.callback(os.close, fd)
                pinned = replace(pins, watch=replace(pins.watch, pidfd=fd))
                return resources.enter_context(witness.reporting(channels.sender("staff"), pinned))

            local = witness.Staff(root, connect)
            INSTALLATION = local
            try:
                result = _approve(local)
                require(INSTALLATION is local)
                return result
            finally:
                INSTALLATION = root
    except BaseException:
        return False


def _approve(local):
    try:
        require(local is not None and os.getresuid() == os.getresgid() == (0,)*3)
        linode, broker = parent.INSTALLATION, cloud.INSTALLATION
        reservation = local.reservation
        require(re.fullmatch("[0-9a-f]{64}", reservation)
                and linode is not broker and linode.reservation == reservation
                and broker.reservation == reservation and local.admitted(reservation) is True
                and linode.admitted(parent.PATH) is True and broker.admitted() is True)
        # Consume this process's one admission and prove that no new caller can enter.
        pid = os.getpid()
        require(local.close_admission_once(reservation, pid) is True
                and local.staff_denied() is True
                and local.pickup_current(reservation, pid) is True)
        mint = cloud._mint(linode)
        require(cloud._mint(broker) is mint)
        first = second = None
        try:
            first = parent._wrapped(linode, reservation, mint)
            require(local is INSTALLATION and linode is parent.INSTALLATION
                    and broker is cloud.INSTALLATION and local.staff_denied() is True
                    and local.pickup_current(reservation, pid) is True
                    and broker.claim_login() is True)
            second = cloud._wrapped(mint, broker)
            require(first != second and local is INSTALLATION and linode is parent.INSTALLATION
                    and broker is cloud.INSTALLATION and broker.current() is True
                    and local.pending(reservation) is True and local.staff_denied() is True
                    and local.pickup_current(reservation, pid) is True
                    and local.logins_retired(reservation) is True)
            _deliver(local, reservation, first, second)
        except BaseException:
            # Either wrapper may already be consumed. Never replay delivery.
            try:
                _retire(local, reservation, mint, "linode", first)
            finally:
                if first is not None and first == second:
                    require(local.record_retirement(reservation, "cloudflare", False) is True)
                else:
                    _retire(local, reservation, mint, "cloudflare", second)
            raise
        finally:
            first = second = None
            os.environ.pop("BAO_ADDR", None)
        return True
    except BaseException:
        return False
