"""One host-side private Google exchange per supervised dispatch. Disabled.

The installed dispatcher owns the schedule, requests one frame at a time
and separately finalizes each lane. No remote selection or restart.
"""
from contextlib import contextmanager
import fcntl
import os
import select
import socket
import struct
from threading import get_ident
import time

from cloud_https import Exchange, PORT
from dispatch_channel import _private
from dispatch_fence import private
from fence_socket import account
from install_service import record, require
from supervised_install import digest

# Fixed by the host owner. No CLI, worker or environment inputs.
INSTALLATION = None
_DEVICE = b"tailscale0\0"


def _interface(sock, address):
    info = fcntl.ioctl(sock, 0x8915, struct.pack("256s", _DEVICE))
    require(_private(address) and socket.inet_ntoa(info[20:24]) == address
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16) == _DEVICE
            and not sock.get_inheritable() and not sock.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT))


@contextmanager
def serve():
    owner = INSTALLATION
    require(owner is not None and os.getuid() == os.geteuid() == account("writer-dispatch"))
    exchange = owner.exchange
    require(type(exchange) is Exchange and PORT == 9443)
    address, directory = exchange._address, exchange._directory
    private(directory)
    pin = digest(exchange._common)
    thread, end = get_ident(), time.monotonic() + 1800
    held = False

    def current():
        require(not held and get_ident() == thread and owner is INSTALLATION
                and owner.exchange is exchange and address == exchange._address
                and directory == exchange._directory and digest(exchange._common) == pin
                and owner.current(pin) is True and time.monotonic() < end)

    current()
    # O_EXCL before binding. Never retry an interrupted order.
    record(directory, "listener-" + exchange._common["key"]["scope"], dict(binding=pin))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, _DEVICE)
        _interface(listener, address)
        current()
        listener.bind((address, PORT))
        require(listener.getsockname() == (address, 9443))
        listener.setblocking(False)
        listener.listen(5)

        def receive():
            nonlocal held
            try:
                current()
                while not select.select([listener], [], [], 0.25)[0]:
                    current()
                with listener.accept()[0] as conn:
                    _interface(listener, address)
                    current()
                    exchange.handle(conn)
                current()
            except BaseException:
                held = True
                listener.close()
                raise

        try:
            yield receive
            current()
        finally:
            held = True
