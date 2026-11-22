"""Independent raw-dirent oracle for a known 1 KiB, non-indexed synthetic ext4 directory."""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import original


class EmptySlot(unittest.TestCase):
    def test_budgets_and_failure_closed(self):
        dots=b'/2/040755/0/0/.//\n/2/040755/0/0/..//\n'
        empty=original.EMPTY+b'\n'
        for body in (empty,empty.replace(b'//0/',b'/name/0/'),empty.replace(b'000000',b'100644'),empty*32767):
            with self.assertRaises(ValueError): original.entries(dots+body+b'\n',2,2,lambda:b'wrong')
        # The input budget must reject the listing before any structured lookup.
        for raw in (dots+empty*32767+b'\n', dots+empty*300000+b'\n'):
            with self.assertRaisesRegex(ValueError,'oversized directory'):
                original.entries(raw,2,2,lambda:self.fail('checked after alleged budget refusal'))
        with patch.object(original,'MAX_DIR',len(dots)), self.assertRaises(ValueError):
            original.entries(dots+empty+b'\n',2,2)

    def test_independent_before_and_after(self):
        with tempfile.TemporaryDirectory() as t:
            work=Path(t); tree=work/'tree'; info=tree/'var/lib/dpkg/info'; info.mkdir(parents=True)
            tr=info.parent/'triggers'; tr.mkdir(); (tr/'File').touch(); (tr/'Unincorp').touch()
            names={f'fixture-{i:04}.list'.encode() for i in range(100)}
            for n in sorted(names): (info/n.decode()).touch()
            disk=work/'ext'; disk.touch()
            with disk.open('rb+') as f: f.truncate(12<<20)
            subprocess.run(['/usr/sbin/mke2fs','-qFt','ext4','-b','1024','-O','^dir_index,^metadata_csum','-d',tree,disk],check=True)
            def dbg(*args):
                return subprocess.check_output(['/usr/sbin/debugfs',*args,disk],stderr=subprocess.DEVNULL)
            di='/var/lib/dpkg/info'; ids=list(map(int,dbg('-R','blocks '+di).split())); self.assertGreater(len(ids),1)
            def raw_enum():
                live={}; unused=[]
                with disk.open('rb') as f:
                    for blk in ids:
                        f.seek(blk*1024); block=f.read(1024); pos=0
                        while pos<1024:
                            ino,rec,n,typ=struct.unpack_from('<IHBB',block,pos)
                            self.assertTrue(8+n<=rec<=1024-pos and rec%4==0)
                            name=block[pos+8:pos+8+n]
                            if ino: live[name]=ino
                            else: unused.append((blk*1024+pos,name))
                            pos+=rec
                return live,unused
            def compare(expected):
                snap=hashlib.sha256(disk.read_bytes()).digest(); live,_=raw_enum(); ino=live.pop(b'.'); parent=live.pop(b'..')
                listing=dbg('-R','ls -p '+di)
                parsed=original.entries(listing,ino,parent,lambda:original.slotcheck.proof(str(disk),ino))
                self.assertEqual({n:r[0] for n,r in parsed.items()},live); self.assertEqual(set(live),expected)
                self.assertEqual(original.collect(work,disk,{'fixture-0099'})[0],{'fixture-0099':{}})
                self.assertEqual(snap,hashlib.sha256(disk.read_bytes()).digest())
            compare(names)
            # Remove exactly the first record of block two with stock debugfs;
            # its unused slot retains a printable name. No other file changes.
            with disk.open('rb') as f:
                f.seek(ids[1]*1024); header=f.read(8); dead=f.read(header[6]); self.assertIn(dead,names)
            dbg('-w','-R','rm '+di+'/'+dead.decode()); live,unused=raw_enum(); self.assertEqual(set(live)-{b'.',b'..'},names-{dead}); self.assertEqual(len(unused),1)
            address,name=unused[0]; self.assertEqual(name,dead)
            with self.assertRaisesRegex(ValueError,'zero inode'): original.collect(work,disk,[])
            # Explicitly synthesize a canonical, nameless unused record; leave
            # rec_len and all live records intact. No change to real media.
            with disk.open('rb+') as f: f.seek(address+6); f.write(b'\0\0')
            self.assertIn(original.EMPTY+b'\n',dbg('-R','ls -p '+di)); compare(names-{dead})
            padded=work/'padded'
            with padded.open('wb') as out:
                out.write(bytes(4096)); out.write(disk.read_bytes())
            self.assertEqual(original.collect(work,str(padded)+'?offset=4096',{'fixture-0099'})[0],{'fixture-0099':{}})
            # A nonzero length starting with NUL has the SAME display. Even
            # this exact-looking text must not pass without the typed record.
            with disk.open('rb+') as f: f.seek(address+6); f.write(b'\1\0\0')
            self.assertIn(original.EMPTY+b'\n',dbg('-R','ls -p '+di))
            with self.assertRaises(ValueError): original.collect(work,disk,[])
