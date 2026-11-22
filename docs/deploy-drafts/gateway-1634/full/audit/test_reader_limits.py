"""Exact caps, zero-byte values, overflow and EOF are different contracts."""
import os
import tempfile
from pathlib import Path
import unittest
import incoming
import original

class Limits(unittest.TestCase):
    def test_pipe_zero_exact_overflow(self):
        for content in (b'',b'x',b'xy'):
            r,w=os.pipe()
            with os.fdopen(r,'rb') as src:
                p=incoming._Pipe(src,1,incoming.monotonic()+1)
                self.assertEqual(p.readinto(bytearray()),0)  # writer still open and idle
                os.write(w,content); os.close(w)
                b=bytearray(1); self.assertEqual(p.readinto(b),min(1,len(content)))
                if len(content)>1:
                    with self.assertRaisesRegex(ValueError,'exceeds bound'): p.readinto(b)
                else: self.assertEqual(p.readinto(b),0)

    def test_file_stdout_even_if_writer_exits_zero_after_short_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            for lim in (0,4096):
                for n in (lim,lim+1):
                    cmd=['/usr/bin/python3','-IB','-c',f'import os; os.write(1,bytes({n}))']
                    if n==lim: self.assertEqual(len(original.run(cmd,Path(tmp),lim)),lim)
                    else:
                        with self.assertRaisesRegex(ValueError,'exceeded cap'): original.run(cmd,Path(tmp),lim)
