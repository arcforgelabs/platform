#!/usr/bin/python3
"""Kernel network guard only; does not implement provider or plan semantics."""
import ctypes, errno, os, socket, sys
class Cmp(ctypes.Structure):
    _fields_ = [('arg',ctypes.c_uint),('op',ctypes.c_uint),('a',ctypes.c_uint64),('b',ctypes.c_uint64)]
lib = ctypes.CDLL('/lib/x86_64-linux-gnu/libseccomp.so.2',use_errno=True)
lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
lib.seccomp_rule_add_array.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint,ctypes.POINTER(Cmp)]
lib.seccomp_load.argtypes=[ctypes.c_void_p];lib.seccomp_release.argtypes=[ctypes.c_void_p]
ctx=lib.seccomp_init(0x7fff0000)
assert ctx
nr=lib.seccomp_syscall_resolve_name(b'socket');assert nr>=0
for family in [socket.AF_INET,socket.AF_INET6]:
    comparison=Cmp(0,4,family,0) # SCMP_CMP_EQ
    assert lib.seccomp_rule_add_array(ctx,0x00050000|errno.EPERM,nr,1,ctypes.byref(comparison))==0
assert lib.seccomp_load(ctx)==0
lib.seccomp_release(ctx)
for family in [socket.AF_INET,socket.AF_INET6]:
    try: socket.socket(family,socket.SOCK_STREAM)
    except OSError as exc: assert exc.errno==errno.EPERM
    else: raise RuntimeError('IP socket not blocked')
print('C0TEST kernel guard: AF_INET and AF_INET6 socket denied (EPERM), inherited across exec',file=sys.stderr,flush=True)
os.execv(sys.argv[1],sys.argv[1:])
