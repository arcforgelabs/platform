"""Confirm an apparent nameless slot using length-delimited libext2fs records.

Read-only helper on the existing vetted image/offset, run with image.run's
private limits. Emit only a fixed-size digest, never guest bytes. ABI: Noble
amd64 ext2fs.h (ext2fs_open2, ext2fs_dir_iterate2), unix_io_manager.
"""
import ctypes as c
import hashlib
import os
import struct
import sys


def add(digest, inode, name):
    digest.update(struct.pack('<IB', inode,len(name)) + name)


def proof(part, directory):
    lib = c.CDLL('/usr/lib/x86_64-linux-gnu/libext2fs.so.2')
    ptr, uint, sint = c.c_void_p, c.c_uint32, c.c_int
    cb = c.CFUNCTYPE(sint, uint, sint, ptr, sint, sint, ptr, ptr)
    def bind(name, args):
        fun = getattr(lib, name)
        fun.argtypes, fun.restype = args, c.c_long
        return fun
    op = bind('ext2fs_open2',[c.c_char_p,c.c_char_p,sint,sint,uint,ptr,c.POINTER(ptr)])
    scan = bind('ext2fs_dir_iterate2',[ptr,uint,sint,ptr,cb,ptr])
    close = bind('ext2fs_close',[ptr])
    fs = ptr()
    filename,_,opts = part.partition('?')
    if op(os.fsencode(filename),opts.encode() or None,0x20000,0,0,ptr.in_dll(lib,'unix_io_manager'),c.byref(fs)):
        raise ValueError('ext open')
    h = hashlib.sha256(); count = total = 0; failed = False
    @cb
    def visit(owner,entry,de,offset,blocksize,buf,context):
        nonlocal count,total,failed
        try:
            if owner!=directory or entry not in (1,2,3) or not 0<=offset<=blocksize-8:
                raise ValueError
            ino,rec,n,typ = struct.unpack('<IHBB',c.string_at(de,8))
            if not 8+n<=rec<=blocksize-offset or (not ino and (n or typ)) or (ino and not n):
                raise ValueError
            name = c.string_at(de+8,n); count+=1; total+=rec
            if count>32768 or total>4<<20 or any(k in name for k in (b'\0',b'/',b'\n')):
                raise ValueError
            add(h,ino,name)
            return 0
        except BaseException:
            failed=True
            return 2  # DIRENT_ABORT, never DIRENT_CHANGED
    try:
        # INCLUDE_EMPTY only. No removed entries, hidden slack or checksum tails.
        if scan(fs,directory,1,None,visit,None) or failed:
            raise ValueError('ext directory')
    finally:
        if close(fs): raise ValueError('ext close')
    return h.digest()


if __name__=='__main__':
    sys.stdout.buffer.write(proof(sys.argv[1],int(sys.argv[2])))
