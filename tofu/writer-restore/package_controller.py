"""Independent root controller for the one installed package. No public entry."""
from contextlib import ExitStack
import array
from hashlib import sha256
import os
import re
import select
import socket
import struct
import time

import package_expiry as expiry
import stage_deadline as deadline
import stage_service as service
import stage_unit as unit

_need = service._need
_SECOND = 1_000_000_000


def _channel(link, pid):
    _need(type(link) is socket.socket and link.family == socket.AF_UNIX
          and link.type == socket.SOCK_SEQPACKET and not link.get_inheritable()
          and type(pid) is int and pid > 1 and pid != os.getpid()
          and link.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12) ==
          struct.pack("3i", pid, 0, 0)
          and link.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1)


def _send(link, body):
    _need(link.send(body, socket.MSG_DONTWAIT | socket.MSG_NOSIGNAL) == len(body))


def _read(link, pid):
    raw, aux, flags, _ = link.recvmsg(256, socket.CMSG_SPACE(12),
                                      socket.MSG_DONTWAIT | socket.MSG_CMSG_CLOEXEC)
    for level, kind, payload in aux:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            for fd in array.array("i", payload):
                os.close(fd)
    _need(not flags & ~socket.MSG_CMSG_CLOEXEC and raw and aux == [
        (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, struct.pack("3i", pid, 0, 0))])
    return raw


def _check_pin(local):
    _need(service._root() is local and re.fullmatch("[a-f0-9]{64}", local.package_sha256))
    _need(local.worker_uids == local.worker_gids ==
          dict(zip(unit.ROLES, range(721,726), strict=True)))
    _need(1170 <= local.window.end - local.window.start <= 1200
          and local.window.uid == local.worker_uids["watch"])
    pin = local.window.check(local.attempt)
    _need(re.fullmatch("[a-f0-9]{64}", pin))
    return (local.package_sha256 + ":" + pin).encode("ascii")


class Probe:
    """One root installer connection. Never reconnect after error, timeout or cutoff."""
    def __init__(self, link, controller, local, loss_fd):
        self.local = local
        self.stack = ExitStack()
        try:
            _channel(link, controller)
            self.link, self.controller, self.pin = link, controller, _check_pin(local)
            self.process = deadline._keep(self.stack, os.pidfd_open(controller))
            self.fds = [self.process, loss_fd, *_timers(self.stack, local.window.end)]
        except BaseException:
            self.stack.close()
            link.close()
            raise
        self.sequence = 0
        self.failed = False

    def close(self):
        self.failed = True
        try:
            self.link.close()
        finally:
            self.stack.close()

    def _active(self):
        _need(_check_pin(self.local) == self.pin)
        poll = select.poll()
        for fd in [self.link, *self.fds]:
            poll.register(fd, select.POLLIN)
        _need(not poll.poll(0))

    def finish(self):
        """Only confirms request receipt. Wait for separate removal and denial evidence."""
        try:
            _need(not self.failed and self.sequence > 0)
            self._active()
            _send(self.link, b"withdraw:" + self.pin)
            _need(select.select([self.link], [], [], 1)[0]
                  and _read(self.link, self.controller) == b"held")
        finally:
            self.close()

    def armed(self, pin):
        try:
            _need(not self.failed and self.sequence < 64 and pin == self.local.package_sha256)
            self._active()
            self.sequence += 1
            challenge = self.pin + b":" + str(self.sequence).encode() + b":" + os.urandom(32)
            sent = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            _send(self.link, challenge)
            _need(select.select([self.link], [], [], 1)[0]
                  and _read(self.link, self.controller) == sha256(challenge).digest())
            self._active()
            _need(time.clock_gettime_ns(time.CLOCK_BOOTTIME) - sent < _SECOND)
            return True
        except BaseException:
            self.close()
            raise


def _watch(link, installer, pin, timers, inhibitor):
    poll = select.poll()
    for fd in timers:
        poll.register(fd, select.POLLIN)
    poll.register(inhibitor, 0)
    poll.register(link, select.POLLIN)
    sequence = 0
    while True:
        notices = poll.poll(1000)
        _need(expiry.running(pin) is True)
        if not notices:
            continue
        if notices != [(link.fileno(), select.POLLIN)]:
            raise RuntimeError("Installer connection or deadline ended")
        sequence += 1
        message = _read(link, installer)
        if message == b"withdraw:" + pin:
            _need(sequence > 1 and deadline._held(inhibitor) and not select.select(timers, [], [], 0)[0])
            _send(link, b"held")
            return
        prefix = pin + b":" + str(sequence).encode() + b":"
        _need(sequence <= 64 and message.startswith(prefix) and len(message) == len(prefix)+32)
        _need(deadline._held(inhibitor) and not select.select(timers, [], [], 0)[0])
        _send(link, sha256(message).digest())


def _timers(stack, utc_end):
    mono, boot, now = time.monotonic_ns(), time.clock_gettime_ns(time.CLOCK_BOOTTIME), time.time_ns()
    remaining = utc_end * _SECOND - now
    _need(type(utc_end) is int and 1170 * _SECOND <= remaining <= 1200 * _SECOND)
    return [deadline._timer(stack, clock, start + remaining - 60 * _SECOND)
            for clock, start in ((time.CLOCK_MONOTONIC, mono), (time.CLOCK_BOOTTIME, boot),
                                 (time.CLOCK_REALTIME, now))]


def supervise(link, installer, local, custody):
    """A separate controller accepts one authenticated job under the existing locks.

    The deployment owner binds the original exclusive lease to one root process
    and records a durable withdrawal obligation before passing this channel.
    Independent service management must run withdrawal on controller loss too.
    """
    # The trusted external custodian, never a peer message, accepts the obligation.
    _need(custody.obligation(local) is True)
    with ExitStack() as stack:
        try:
            pin = _check_pin(local)
            _channel(link, installer)
            _need(custody.locked(local, installer) is True and custody.staff_denied() is True
                  and custody.independent_expiry(local, pin) is True
                  and expiry.admitted(local) is True)
            pidfd = deadline._keep(stack, os.pidfd_open(installer))
            _need(local.window.check(local.attempt) and custody.locked(local, installer) is True)
            timers = _timers(stack, local.window.end)
            inhibitor = deadline._inhibit(stack)
            _need(custody.locked(local, installer) is True and deadline._held(inhibitor))
            _watch(link, installer, pin, [*timers, pidfd, custody.loss_fd], inhibitor)
        finally:
            # Closing admission, stopping the group and proving provider denial
            # are independent obligations. A failed check cannot skip another.
            try:
                try:
                    link.close()
                finally:
                    _need(custody.fence_once(local) is True)
            finally:
                try:
                    _need(expiry.emergency() is True)
                finally:
                    try:
                        _need(custody.retire_providers_once(local) is True)
                    finally:
                        _need(custody.staff_denied() is True)
    return True

class PackageAuthority:
    """Trusted installer binding, valid only for the original session."""
    def __init__(self, probe, admission):
        _need(type(probe) is Probe)
        self.probe = probe
        self.admission = admission

    def staff_denied(self):
        return self.admission.staff_denied() is True

    def armed(self, pin):
        return self.probe.armed(pin) and expiry.admitted(self.probe.local)
