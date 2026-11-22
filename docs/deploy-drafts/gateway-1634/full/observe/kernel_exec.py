"""Guest-only raw sched_process_exec predicate. No CLI, event queue or unit-name lookup.

The only exception is the exact admitted cloud-final cgroup, never a subtree.
See kernel_exec.md for the custody/scope prerequisites and the limits of a cut.
"""
from contextlib import ExitStack, contextmanager
import ctypes as C
import os
from pathlib import Path
import re
import struct

from systemd_events import CUTS


_CGROUP = '/system.slice/cloud-final.service'
_GROUP_DIR = '/sys/fs/cgroup' + _CGROUP
_TRACE = b'sched_process_exec'
_RAW_PROGRAM = 17  # Linux UAPI: BPF_PROG_TYPE_RAW_TRACEPOINT


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _insn(code, dst=0, src=0, off=0, imm=0):
    return struct.pack('<BBhI', code, dst | (src << 4), off, imm & 0xffffffff)


def _program(group_id, map_fd):
    """Fixed Linux little-endian eBPF. No event data, task pointers or string reads."""
    _need(0 < group_id < 1 << 64 and 0 <= map_fd < 1 << 31, 'bad kernel identity')
    return b''.join((
        _insn(0x85, imm=80),                     # r0 = bpf_get_current_cgroup_id()
        _insn(0x18, 1, imm=group_id), _insn(0, imm=group_id >> 32),
        _insn(0x18, 2, 2, imm=map_fd), _insn(0),  # r2 = &preallocated array[0] (PSEUDO_MAP_VALUE)
        _insn(0x1d, 0, 1, off=2),                # if r0 == exact allowed ID, goto allowed
        _insn(0x7a, 2, off=0, imm=1),            # forbidden: sticky aligned u64 = 1
        _insn(0x05, off=2),                      # goto done
        _insn(0xb7, 1, imm=1),                   # allowed: atomic u64 increment at +8
        _insn(0xdb, 2, 1, off=8, imm=0),
        _insn(0xb7, 0), _insn(0x95),               # done: return 0; observation only
    ))


class _Lib:
    """Maintained libbpf syscall wrappers; loaded only after guest admission."""
    def __init__(self):
        lib = C.CDLL('/usr/lib/x86_64-linux-gnu/libbpf.so.1')
        i, u, p, s = C.c_int, C.c_uint32, C.c_void_p, C.c_char_p
        for name, args in (
            ('bpf_map_create', (i, s, u, u, u, p)), ('bpf_map_freeze', (i,)),
            ('bpf_prog_load', (i, s, s, p, C.c_size_t, p)),
            ('bpf_raw_tracepoint_open', (s, i)), ('bpf_map_lookup_elem', (i, p, p)),
            ('bpf_obj_get_info_by_fd', (i, p, p)),
        ):
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = args, i
            setattr(self, name, fn)


def _info(lib, fd, buf):
    n = C.c_uint32(C.sizeof(buf))
    _need(lib.bpf_obj_get_info_by_fd(fd, buf, C.byref(n)) == 0 and n.value == C.sizeof(buf),
          'unavailable kernel observation metadata')


def _prog(lib, fd):
    # x86-64 UAPI struct bpf_prog_info, through verified_insns (inclusive).
    # Refuse a zero-filled/restricted info tail rather than accepting it as no misses.
    buf = C.create_string_buffer(220)
    _info(lib, fd, buf)
    typ, prog = struct.unpack_from('<II', buf)
    misses, verified = struct.unpack_from('<QI', buf, 208)
    _need(typ == _RAW_PROGRAM and prog and verified and misses == 0,
          'wrong or incomplete kernel execution feed')
    return prog


def _link(lib, fd, prog):
    name = C.create_string_buffer(64)
    buf = C.create_string_buffer(32)  # bpf_link_info through raw_tracepoint member
    struct.pack_into('<QI', buf, 16, C.addressof(name), C.sizeof(name))
    _info(lib, fd, buf)
    typ, link, attached = struct.unpack_from('<III', buf)
    _need(typ == 1 and link and attached == prog and name.value == _TRACE,
          'kernel execution link changed')
    return link


def _boot(boot):
    _need(re.fullmatch('[a-f0-9]{32}', boot) and
          Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-', '') == boot,
          'kernel observer boot changed')


def _scope(fd):
    path = Path('/proc/thread-self/cgroup').read_bytes()
    _need(os.path.samefile('/proc/self/ns/cgroup', '/proc/1/ns/cgroup') and
          path == ('0::' + _CGROUP + '\n').encode() and
          os.path.samestat(os.fstat(fd), os.stat(_GROUP_DIR, follow_symlinks=False)),
          'unexpected kernel observer cgroup')
    # No legacy, overmounted or subtree cgroupfs. Admission also verifies the other mounts.
    roots = [row.split(' - ', 1) for row in Path('/proc/self/mountinfo').read_text().splitlines()
             if row.split()[4] == '/sys/fs/cgroup']
    _need(len(roots) == 1 and roots[0][0].split()[3] == '/' and
          roots[0][1].split()[0] == 'cgroup2', 'unverified cgroup2 root')


class _Guard:
    def __init__(self, boot, group, lib, latch, program, link):
        self.boot, self.group, self.lib = boot, group, lib
        self.latch, self.program, self.link = latch, program, link
        self.pid = os.getpid()
        self.prog_id = _prog(lib, program)
        self.link_id = _link(lib, link, self.prog_id)
        self.last = self.cut = 0
        self.enter = None
        self.valid = True

    def check(self):
        """Raise irreversibly on any forbidden exec, upstream miss or bad read.

        Return the actual allowed-exec activity serial (not a workload count).
        Use only from the serial custody owner. See the separate merged-fence gate.
        """
        _need(self.valid, 'invalidated kernel execution observation')
        self.valid = False
        _need(os.getpid() == self.pid, 'different kernel observer process')
        _boot(self.boot)
        _scope(self.group)
        _need(_link(self.lib, self.link, self.prog_id) == self.link_id, 'kernel link replaced')
        key, value = C.c_uint32(), (C.c_uint64 * 2)()
        _need(self.lib.bpf_map_lookup_elem(self.latch, C.byref(key), value) == 0,
              'cannot read kernel execution latch')
        _need(value[0] == 0, 'execution outside the admitted driver cgroup')
        _need(_prog(self.lib, self.program) == self.prog_id and self.last <= value[1] < 2**63,
              'kernel execution observation discontinuity')
        self.last = value[1]
        self.valid = True
        return self.last

    def checkpoint(self, cut):
        """After the manager's ordered drain, before returning its cut acknowledgement."""
        serial = self.check()
        self.valid = False
        _need(self.cut < len(CUTS) and cut == CUTS[self.cut], 'unexpected kernel observation cut')
        if cut.endswith(':enter'):
            self.enter = serial
        elif cut.endswith(':exit'):
            _need(self.enter is not None and serial > self.enter, 'no kernel exec activity in invocation')
            self.enter = None
        self.cut += 1
        self.valid = True


@contextmanager
def guest_exec_guard(boot):
    """Arm once under exclusive fresh-guest custody, never on import. No fallback."""
    from admission import require_guest
    require_guest()
    _boot(boot)
    with ExitStack() as fds:
        def keep(fd):
            _need(fd >= 0, 'unable to arm kernel execution observer')
            fds.callback(os.close, fd)
            _need(not os.get_inheritable(fd), 'inheritable kernel observer descriptor')
            return fd

        group = keep(os.open(_GROUP_DIR, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC))
        _scope(group)
        lib = _Lib()
        latch = keep(lib.bpf_map_create(2, b'exec1634', 4, 16, 1, None))  # BPF_MAP_TYPE_ARRAY
        _need(lib.bpf_map_freeze(latch) == 0, 'kernel latch not frozen to userspace')
        code = _program(os.fstat(group).st_ino, latch)
        program = keep(lib.bpf_prog_load(_RAW_PROGRAM, b'exec1634', b'GPL', code, len(code)//8, None))
        link = keep(lib.bpf_raw_tracepoint_open(_TRACE, program))
        guard = _Guard(boot, group, lib, latch, program, link)
        try:
            guard.check()
            yield guard
            guard.check()  # still attached, after caller cleanup; never erase a failed cut
            _need(guard.cut == len(CUTS), 'kernel execution observation never sealed')
        finally:
            guard.valid = False
