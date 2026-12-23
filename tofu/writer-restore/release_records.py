"""Fixed controller receipt store. No CLI, authorization or service control.

Compose with the independently provisioned owner under its exclusive deployment
and manager locks. The owner must enforce immutable pins, anti-rollback,
exclusive original-boot history, controller shutdown and all live denials.
Local identity records alone cannot attest that a timer never ran.
"""
import ctypes
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import struct

import claimed_expiry as claimed
import install_expiry as install
import package_expiry as expiry
import remove_expiry as inverse
import stage_service as service
import stage_unit as unit

ROOT = Path("/var/lib/writerstage-release")
_need = service._need


def _stat_identity(path, info):
    # Linux statx. Directory ctime changes as child files are created.
    data = ctypes.create_string_buffer(256)
    query = ctypes.CDLL(None).statx
    query.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p)
    query.restype = ctypes.c_int
    _need(query(-100, os.fsencode(path), 0x100, 0x1900, data) == 0)
    _need(struct.unpack_from("=I", data)[0] & 0x1900 == 0x1900
          and struct.unpack_from("=Q", data, 32)[0] == info.st_ino)
    sec, ns = struct.unpack_from("=qI", data, 80)
    _need(sec > 0 and ns < 10**9)
    major, minor = struct.unpack_from("=II", data, 136)
    _need(os.makedev(major, minor) == info.st_dev)
    return sec, ns, struct.unpack_from("=Q", data, 144)[0]


def _birth(path, info):
    # The sealed supervisor and the withdrawal role may use different
    # mount namespaces. Check mount equality locally on each read. Bind
    # the durable receipt to the same object AND its original parent.
    parent = path.parent.lstat()
    _need(stat.S_ISDIR(parent.st_mode) and parent.st_dev == info.st_dev)
    sec, ns, mount = _stat_identity(path, info)
    start, subsec, parent_mount = _stat_identity(path.parent, parent)
    _need(mount > 0 and mount == parent_mount
          and os.path.samestat(path.parent.lstat(), parent)
          and os.path.samestat(path.lstat(), info))
    return [sec, ns, parent.st_dev, parent.st_ino, start, subsec]


def _pin(value):
    _need(type(value) is str and re.fullmatch("[a-f0-9]{64}", value) and value != "0"*64)


class Records:
    """One instance per isolated owner process, using the original sealed inputs.

    evidence.claimed_idle and evidence.original_boot_unstarted must check
    the independent history even after cancellation. The owner supplies
    pickup_deadline_matches from its sealed independent reservation.
    """
    def __init__(self, files, reservation, evidence):
        expiry._pins()
        _pin(reservation)
        self.paths = install._paths(dict(files))
        for digest in self.paths.values():
            _pin(digest)
        self.objects = (expiry.STATE, inverse._PATH, *self.paths)
        self.link = install._link()
        self.reservation = reservation
        self.evidence = evidence
        self.boot = expiry._boot()
        self.pin = sha256(service._line(dict(
            reservation=reservation, boot=self.boot, staff=expiry.STAFF_SHA256,
            package=expiry.PACKAGE, unit=expiry.FRAGMENT, link=str(self.link),
            folders=[str(p) for p in self.objects[:2]],
            files={str(p): v for p, v in self.paths.items()}))).hexdigest()

    def _root(self):
        _need(os.getresuid() == os.getresgid() == (0,)*3 and self.boot == expiry._boot())
        unit._trusted(ROOT)
        info = ROOT.lstat()
        _need(info.st_uid == info.st_gid == 0 and stat.S_IMODE(info.st_mode) == 0o700
              and not set(os.listxattr(ROOT)) & {"system.posix_acl_default", "system.posix_acl_access"})

    def _save(self, name, data):
        self._root()
        fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            service._claim(fd, name, data)
        finally:
            os.close(fd)
        _need(service._record(ROOT/name) == data)
        return True

    def _line(self, **kwargs):
        info = ROOT.lstat()
        return service._line(dict(pin=self.pin, root=[info.st_dev, info.st_ino, _birth(ROOT, info)], **kwargs))

    def _base(self):
        self._root()
        _need(service._record(ROOT/"reserved") == self._line())

    def reserve_once(self, paths):
        _need(paths == self.paths and os.getresuid() == os.getresgid() == (0,)*3)
        unit._trusted(ROOT.parent)
        ROOT.mkdir(mode=0o700)
        install._sync(ROOT.parent)
        return self._save("reserved", self._line())

    def _identity(self, path, info):
        self._base()
        _need(path in (*self.objects, self.link))
        unit._trusted(path.parent)
        _need(info.st_uid == info.st_gid == 0 and info.st_ctime_ns == path.lstat().st_ctime_ns
              and os.path.samestat(path.lstat(), info))
        fields = dict(path=str(path), dev=info.st_dev, ino=info.st_ino, mode=info.st_mode,
                      birth=_birth(path, info))
        if path in self.objects[:2]:
            _need(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700)
        else:
            _need(info.st_nlink == 1)
            fields["ctime"] = info.st_ctime_ns
            if path == self.link:
                _need(stat.S_ISLNK(info.st_mode) and os.readlink(path) == str(expiry.UNITS/inverse._TIMER))
            else:
                unit._pinned(path, self.paths[path])
                _need(stat.S_IMODE(info.st_mode) == 0o644)
        _need(os.path.samestat(path.lstat(), info) and path.lstat().st_ctime_ns == info.st_ctime_ns)
        return self._line(**fields)

    def _key(self, path):
        return "item-" + str((*self.objects, self.link).index(path))

    def created(self, path, info):
        data = self._identity(path, info)
        unit._absent(ROOT/"cancel")
        if path == self.link:
            self._start()
        else:
            unit._absent(ROOT/"decision")
            unit._absent(ROOT/"sealed")
        return self._save(self._key(path), data)

    def created_exact(self, path, info):
        data = self._identity(path, info)
        _need(service._record(ROOT/self._key(path)) == data)
        return True

    def _inventory(self, paths):
        _need(paths == self.paths)
        for p in self.objects:
            self.created_exact(p, p.lstat())
        _need(set(os.listdir(inverse._PATH)) == inverse._FILES)

    def staged(self, paths):
        self._inventory(paths)
        unit._absent(ROOT/"decision")
        return self._save("sealed", self._line())

    def staged_exact(self, paths):
        self._inventory(paths)
        _need(service._record(ROOT/"sealed") == self._line())
        return True

    def _decision(self):
        row = claimed.inactive_pickup(self.evidence)
        _need(row["reservation"] == self.reservation)
        return self._line(start=sha256(service._line(row)).hexdigest())

    def commit_start_once(self):
        self.staged_exact(self.paths)
        unit._absent(self.link)
        _need(os.listdir(expiry.STATE) == ["pickup"])
        return self._save("decision", self._decision())

    def _start(self):
        self.staged_exact(self.paths)
        _need(service._record(ROOT/"decision") == self._decision())

    def original_boot_unstarted(self, paths):
        self._base()
        _need(paths == self.paths and self.evidence.original_boot_unstarted(paths) is True)
        for name in ("decision", "cancel", self._key(self.link)):
            unit._absent(ROOT/name)
        unit._absent(self.link)
        if not expiry._absent(ROOT/"sealed"):
            self.staged_exact(paths)
        for path in self.objects:
            if expiry._absent(path):
                unit._absent(ROOT/self._key(path))
            else:
                self.created_exact(path, path.lstat())
        return True

    def cancel_unstarted_once(self, paths):
        self.original_boot_unstarted(paths)
        return self._save("decision", self._line(cancel=True))

    def claimed_idle(self, paths, row, identity):
        self._start()
        _need(paths == self.paths and row == claimed.inactive_pickup(self.evidence)
              and os.listdir(expiry.STATE) == ["pickup"])
        if identity is None:
            unit._absent(self.link)
            unit._absent(ROOT/self._key(self.link))
        else:
            info = self.link.lstat()
            _need(identity == (info.st_dev, info.st_ino, info.st_ctime_ns))
            self.created_exact(self.link, info)
        _need(self.evidence.claimed_idle(paths, row, identity) is True)
        return True

    def cancel_claimed_once(self, paths, row, identity, pickup):
        self.claimed_idle(paths, row, identity)
        _need(pickup == "never-admitted" and claimed._proof(self.evidence, row) == pickup)
        return self._save("cancel", self._line(identity=identity, pickup=pickup,
                          start=sha256(self._decision()).hexdigest()))
