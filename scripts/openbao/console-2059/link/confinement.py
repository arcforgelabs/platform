"""Linux-only proof before private input or temporary credentials are issued."""
import resource
from pathlib import Path

import stat
from channel import check

FLAGS = ("CapInh","CapPrm","CapEff","CapBnd","CapAmb")


def verify(status,swaps,mounts,source,scratch):
    status = dict(row.split(":",1) for row in status.splitlines() if ":" in row)
    check(all(int(status[k],16)==0 for k in FLAGS) and int(status["NoNewPrivs"])==1)
    check(all(status[k].split()==["65532"]*4 for k in ("Uid","Gid")))
    check(len(swaps.splitlines())==1 and swaps.startswith("Filename"))
    mounts_only(mounts,((source,"ro"),(scratch,"rw")))


def mounts_only(mounts,targets):
    seen = set()
    for row in mounts.splitlines():
        left,right = row.split(" - ",1)
        fields = left.split()
        path = fields[4]
        for target,mode in targets:
            check(not path.startswith(target+"/"))
            if path==target:
                check(path not in seen and fields[3]=="/" and right.split()[0]=="tmpfs")
                flags = set(fields[5].split(","))
                check({"nodev","nosuid","noexec",mode}<=flags and not {"ro","rw"}<=flags)
                seen.add(path)
    check(len(seen)==len(targets))


def memory_only():
    check(resource.getrlimit(resource.RLIMIT_CORE)==(0,0))
    rows=Path("/proc/swaps").read_text().splitlines()
    check(len(rows)==1 and rows[0].split()==["Filename","Type","Size","Used","Priority"])


def before_transfer(base):
    memory_only()
    check(base==Path("/run/console-2059/inputs"))
    mounts_only(Path("/proc/self/mountinfo").read_text(),((str(base),"rw"),))


def current():
    root=Path("/run/console-2059")
    src,tmp=root/"inputs",root/"private"
    check(resource.getrlimit(resource.RLIMIT_CORE)==(0,0))
    for folder in (root,src,tmp):
        check(folder.resolve(strict=True)==folder and folder.is_dir())
    check(src.stat().st_uid==0 and not src.stat().st_mode&0o022)
    check(tmp.stat().st_uid==65532 and stat.S_IMODE(tmp.stat().st_mode)==0o700)
    verify(Path("/proc/self/status").read_text(),Path("/proc/swaps").read_text(),
           Path("/proc/self/mountinfo").read_text(),str(src),str(tmp))
    return True
