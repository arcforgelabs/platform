"""Nonroot read-only selector on disposable ext4 with local stock declarations, never real scripts."""
from pathlib import Path
import tempfile
import subprocess
import unittest

import original
from controls import declarations


def fixture(work, full):
    source=Path('/var/lib/dpkg'); info=source/'info'; reg=(source/'triggers/File').read_bytes()
    root=work/'src'; dst=root/'var/lib/dpkg/info'; dst.mkdir(parents=True)
    triggers=dst.parent/'triggers'; triggers.mkdir(); (triggers/'File').write_bytes(reg); (triggers/'Unincorp').touch()
    fileowners=original.file_owners(reg); wanted={'dpkg','libc6'}
    expected={}; eager={}; decls=0
    for p in sorted(info.glob('*.list')):
        name=p.name[:-5]; base=name.partition(':')[0]; selected=bool({name,base} & (wanted|fileowners))
        trig=info/(name+'.triggers'); body=trig.read_bytes() if trig.is_file() else None
        if body is None and not selected: continue
        has_interest=body is not None and any(a.startswith('interest') for a,t in list(declarations(body)))
        if not full and not selected and not has_interest and decls>=40: continue
        (dst/p.name).touch(); controls={}
        for member in original.MEMBERS:
            if (info/(name+'.'+member)).is_file():
                value=body if member=='triggers' else b'inert fixture only\n'
                (dst/(name+'.'+member)).write_bytes(value); controls[member]=value
        if body is not None: decls+=1
        if selected or has_interest: expected[name]=controls
        eager[name]=controls
    fs=work/'fs'
    with fs.open('wb') as f: f.truncate(24<<20)
    subprocess.run(['/usr/sbin/mke2fs','-Fqt','ext4','-d',root,fs],check=True)
    return fs,wanted,(expected,reg,b''),(eager,reg,b''),decls


class Stock(unittest.TestCase):
    def test_stock(self):
        for full in (False, True):
            with self.subTest(full=full), tempfile.TemporaryDirectory() as tmp:
                w=Path(tmp); fs,names,expected,_eager,_count=fixture(w,full)
                actual=original.collect(w,fs,names)
                self.assertEqual(actual,expected)
                # Dropped bodies must never contain a declared interest.
                for owner,bodies in _eager[0].items():
                    if owner not in actual[0]:
                        self.assertFalse(any(a.startswith('interest') for a,t in declarations(bodies['triggers'])))
