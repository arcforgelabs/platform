"""One authenticated report stream per worker within the worker network namespace."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import socket
import threading
import time

import fence_socket as wire
import stage_observer as observer
from stage_witness import Reporter, Witness, require

ROLES = ("broker", "planner", "linode", "staff")


def _address(pins, role):
    require(role in ROLES)
    return b"\0writerstage-report-" + role.encode("ascii") + b"-" + bytes.fromhex(
        pins.window.check(pins.attempt))


def _left(pins):
    seconds = min(pins.window.end - time.time(), (pins.deadline_ns-time.monotonic_ns()) / 1e9)
    require(seconds > 0)
    return seconds


def sender(role):
    """A sealed worker selects its fixed role. Retry only before connection."""
    @contextmanager
    def reports(pins):
        address = _address(pins, role)
        end = time.monotonic() + min(5, _left(pins))
        with wire.channel() as sock:
            while True:
                wait = min(end-time.monotonic(), _left(pins))
                require(wait > 0)
                pins.watch.alive()
                sock.settimeout(wait)
                try:
                    sock.connect(address)
                    break
                except ConnectionRefusedError:
                    time.sleep(min(.01, wait))
            yield Reporter(sock, pins.window.check(pins.attempt), pins.watch)
    return reports


@contextmanager
def streams(witness):
    """No answer until every report stream has closed without a protocol error."""
    pins = witness.pins
    stopping = threading.Event()
    active = set()
    lock = threading.Lock()

    def receive(role, listener):
        while not stopping.is_set():
            listener.settimeout(min(.25, _left(pins)))
            try:
                sock, _ = listener.accept()
                break
            except TimeoutError:
                continue
        else:
            return False
        with sock:
            listener.close()
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            with lock:
                require(not stopping.is_set())
                active.add(sock)
            try:
                return witness.serve(role, sock)
            finally:
                with lock:
                    active.remove(sock)

    with ExitStack() as stack:
        listeners = {}
        for role in ROLES:
            listener = stack.enter_context(wire.channel())
            listener.bind(_address(pins, role))
            listener.listen(1)
            listeners[role] = listener
        with ThreadPoolExecutor(len(ROLES)) as pool:
            try:
                jobs = [pool.submit(receive, role, sock) for role, sock in listeners.items()]
                yield witness
                for job in jobs:
                    require(job.result(timeout=_left(pins)) is True)
                require(witness.served == set(ROLES) and not witness.broken)
            finally:
                stopping.set()
                with lock:
                    for sock in active:
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass


@contextmanager
def collect(pins, directory, linode, planner, staff):
    """The supervisor connects before issuance. Keep both ledgers until hangup."""
    witness = Witness(directory, pins, linode, planner, staff)
    with observer.connect(pins) as (sock, peer):
        with streams(witness):
            yield witness
        require(observer.serve(pins, sock, peer, witness.observers()) is True)
