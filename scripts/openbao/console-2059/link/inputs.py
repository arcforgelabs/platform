"""One sequential in-memory input stream from a verified Cut.stage workspace."""
from confinement import before_transfer, memory_only
import hashlib
import os
import json
from pathlib import Path
from channel import check, LIMIT
from console_executor import check_tree
from console_route import canonical,digest
import re

MAX=32*1024*1024
CHUNK=2*1024*1024
PREFIX=b"console-2059-inputs-v1|"
SOURCE="cb9a7e723877c238e6d3acc125f623a875baffc5"
PUBLIC_HASH="c510470398064ac977ee0876eb209a1c1e885e897a6aa951da6235d445670683"

def valid(files):
    check(type(files) is dict and 283<len(files)<=4096)
    public={}
    for name,sha in files.items():
        check(type(name) is str and len(name)<=512 and str(Path(name))==name
              and ".." not in Path(name).parts and "\\" not in name and "\x00" not in name
              and re.fullmatch("[0-9a-f]{64}",sha))
        if name.startswith(("tofu/console/","catalogue/")):
            public[name]=sha
        else:
            check(re.fullmatch(r"customers/c[0-9a-hjkmnp-tv-z]{5}\.yaml",name))
    check(len(public)==283 and digest(canonical(public))==PUBLIC_HASH)

def request(binding,n):
    check(re.fullmatch("[a-f0-9]{64}",binding) and type(n) is int and 0<=n<=16)
    return PREFIX+binding.encode()+b"|"+str(n).encode()

class Source:
    def __init__(self,root,files,binding,current):
        memory_only()
        valid(files)
        check(current() is True)
        check_tree(root,files)
        self.binding,self.current,self.index=binding,current,0
        self.buf=bytearray()
        rows=[]
        for name,sha in sorted(files.items()):
            data=(root.parents[1]/name).read_bytes()
            check(len(data)+len(self.buf)<=MAX and digest(data)==sha)
            self.buf.extend(data)
            rows.append([name,len(data),sha])
        check(self.buf)
        self.header=canonical([SOURCE,binding,rows])
        check(len(self.header)<=LIMIT)
        self.pin=digest(self.header)
        check(current() is True)

    def next(self,body):
        i=self.index
        self.index=-1
        check(body==request(self.binding,i) and self.current() is True)
        if i==0:
            self.index=1
            return self.header
        start=(i-1)*CHUNK
        check(start<len(self.buf))
        data=bytes(self.buf[start:start+CHUNK])
        if start+CHUNK<len(self.buf):
            self.index=i+1
        else:
            self.buf.clear()
        return data


def receive(base,binding,pin,call):
    before_transfer(base)
    check(base.resolve(strict=True)==base and not any(base.iterdir())
          and base.stat().st_uid==0 and base.stat().st_mode&0o077==0)
    header=call(request(binding,0))
    check(digest(header)==pin)
    source,peer,rows=json.loads(header)
    check(source==SOURCE and peer==binding and canonical([source,peer,rows])==header)
    files={name:sha for name,size,sha in rows}
    valid(files)
    check(len(files)==len(rows) and all(type(n) is int and n>=0 for _,n,_ in rows))
    total=sum(n for _,n,_ in rows)
    check(0<total<=MAX)
    buf=bytearray()
    for i in range(0,total,CHUNK):
        data=call(request(binding,i//CHUNK+1))
        check(len(data)==min(CHUNK,total-i))
        buf.extend(data)
    offset=0
    for name,size,sha in rows:
        path=base/name
        path.parent.mkdir(parents=True,exist_ok=True)
        block=memoryview(buf)[offset:offset+size]
        check(hashlib.sha256(block).hexdigest()==sha)
        with path.open("xb") as out:
            out.write(block)
        os.chown(path,0,65532)
        path.chmod(0o440)
        offset+=size
    root=base/"tofu/console"
    check_tree(root,files)
    for folder in [*filter(Path.is_dir,base.rglob("*")),base]:
        os.chown(folder,0,65532)
        folder.chmod(0o750)
    return files
