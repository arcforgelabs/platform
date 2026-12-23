import os, time
from contextlib import ExitStack
from dataclasses import replace
from subprocess import Popen
from unittest.mock import patch
from stage_custody import Window
from stage_owner import Attempt, delivery
from stage_ipc import Pins, Party
import stage_owner_entry as e

with ExitStack() as guard:
    pid=os.getpid()
    parties=[]
    for role in e.launch.ROLES:
        if role != "owner":
            child=guard.enter_context(Popen(["sleep","15"]))
            guard.callback(child.terminate)
            pid=child.pid
        fd=os.pidfd_open(pid)
        guard.callback(os.close,fd)
        parties.append(Party(pid,e.IDS[role],e.IDS[role],fd))
    s,b="1"*40,"2"*64
    w=int(time.time())
    a=Attempt(s,b,delivery.HOST,delivery.PREFIX+b+".json","3"*64)
    p=Pins(*parties,Window(s,b,722,w,w+1199),a,time.monotonic_ns()+1198*10**9)
    def reject(call):
        try: call()
        except RuntimeError: return
        raise AssertionError("expected refusal")
    reject(lambda:e.worker("owner"))
    guard.enter_context(patch.object(e,"_process"))
    reject(lambda:e.worker("owner"))
    e.SOURCE,e.BUNDLE,e.PRINCIPAL=s,b,"4"*32
    reject(lambda:e.worker("watch"))
    inst=e.worker("owner")
    with inst.open(p) as owner:
        assert owner.principal==e.PRINCIPAL
        assert inst.current(p)
        reject(lambda:inst.current(replace(p,watch=replace(p.watch,gid=721))))
        reject(lambda:inst.current(replace(p,deadline_ns=1)))
        reject(lambda:inst.current(replace(p,window=replace(p.window,source="9"*40),attempt=replace(a,source="9"*40))))
        child.terminate()
        child.wait()
        reject(lambda:inst.current(p))
print("PASS owner role, source, UID/GID, deadline, absent pins and actual peer exit")
