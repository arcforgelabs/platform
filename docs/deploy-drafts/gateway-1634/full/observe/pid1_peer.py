"""Guest-only PID 1 peer. GIO as a wire codec; no broker, helper process, logs or monitor privilege.

No automatic connection; only the fixed guest opener can establish the trusted transport.
No method on this reader starts/stops/reloads anything. Serial is correlation, NOT loss evidence.
"""
from pathlib import Path
import re
import socket
import struct
import time

from gi.repository import Gio, GLib

ROOT = '/org/freedesktop/systemd1'
MANAGER = 'org.freedesktop.systemd1.Manager'
PROPERTIES = 'org.freedesktop.DBus.Properties'
CAP = Gio.DBusCapabilityFlags.NONE
TYPE = Gio.DBusMessageType
MAX_WIRE = 256 * 1024


def need(ok, why):
    if not ok:
        raise ValueError(why)


def _remaining(end):
    left = end - time.monotonic()
    need(left > 0, 'PID 1 observation deadline')
    return left


def _take(sock, n, end):
    buf = bytearray()
    while len(buf) < n:
        sock.settimeout(_remaining(end))
        b = sock.recv(n-len(buf))
        need(b, 'PID 1 connection closed')
        buf.extend(b)
    return bytes(buf)


def receive(sock,end):
    h = _take(sock,16,end)
    size = Gio.DBusMessage.bytes_needed(h)
    need(16 <= size <= MAX_WIRE, 'invalid or oversized PID 1 frame')
    m = Gio.DBusMessage.new_from_blob(h + _take(sock,size-16,end),CAP)
    need(m.get_num_unix_fds() == 0 and m.get_serial() != 0, 'unsupported PID 1 frame')
    return m


def _pid1(sock):
    cred = sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize('3i'))
    need(struct.unpack('3i',cred) == (1,0,0), 'not the root PID 1 peer')


def guest_peer(boot):
    from admission import require_guest  # driver module, not a configurable admission callback
    require_guest()
    need(bool(re.fullmatch('[0-9a-f]{32}',boot)) and
         Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','') == boot,
         'guest boot anchor differs')
    sock = socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    try:
        end = time.monotonic()+3
        sock.settimeout(_remaining(end)); sock.connect('/run/systemd/private')
        _pid1(sock)  # kernel creds on THIS connected FD; neither the path nor AUTH OK is proof
        sock.sendall(b'\x00AUTH EXTERNAL 30\r\n')  # uid 0 ASCII hex; do not negotiate FDs
        reply = bytearray()
        while len(reply) < 64 and not reply.endswith(b'\r\n'):
            reply.extend(_take(sock,1,end))
        need(re.fullmatch(rb'OK [a-f0-9]{32}\r\n',reply), 'PID 1 refused EXTERNAL')
        sock.settimeout(_remaining(end)); sock.sendall(b'BEGIN\r\n')
        return _Peer(sock)
    except BaseException:
        sock.close()
        raise


class _Peer:
    def __init__(self,sock):
        self.sock = sock
        self.serial = 0

    def close(self):
        self.sock.close()

    def send(self,path,iface,member,body,end):
        need((iface == MANAGER and path == ROOT and member in ('Subscribe','ListJobs') and body is None)
             or (iface == PROPERTIES and member == 'Get' and body.get_type_string() == '(ss)'),
             'not an observation request')
        self.serial += 1
        need(self.serial <= 1_000_000, 'PID 1 request budget exceeded')
        m = Gio.DBusMessage.new_method_call(None,path,iface,member)
        m.set_serial(self.serial)
        if body is not None:
            m.set_body(body)
        self.sock.settimeout(_remaining(end)); self.sock.sendall(m.to_blob(CAP))
        return self.serial

    def get(self,path,iface,name,end):
        return self.send(path,PROPERTIES,'Get',GLib.Variant('(ss)',(iface,name)),end)


def value(m, signature):
    body = m.get_body()
    need(m.get_signature() == signature and (body is not None or not signature), 'wrong D-Bus signature')
    return body.unpack() if body else ()


def scalar(m,signature):
    need(m.get_signature() == 'v','expected property variant')
    inner = m.get_body().get_child_value(0).get_variant()
    need(inner.get_type_string() == signature,'wrong property type')
    return inner.unpack()
