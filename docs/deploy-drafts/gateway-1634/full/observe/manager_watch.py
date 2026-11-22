"""Manager half of the guest observer. No counters, no success marker, no alternate peer route."""
from contextlib import contextmanager
from dataclasses import dataclass
from queue import Empty, Full, Queue
import re
import select
import threading
import time

from pid1_peer import MANAGER, ROOT, TYPE, PROPERTIES, guest_peer, need, receive, scalar, value
from systemd_events import CUTS, REGISTER, SYNC, WORKLOADS

UNIT = 'org.freedesktop.systemd1.Unit'
JOB = 'org.freedesktop.systemd1.Job'
NAMES = {REGISTER, SYNC} | WORKLOADS


def clock():
    return time.monotonic_ns()//1000


def unit_path(name):
    return ROOT+'/unit/'+''.join(c if c.isalnum() else '_%02x'%ord(c) for c in name)


@dataclass(frozen=True)
class ManagerCut:
    cut: str
    nonce: str
    # On apply:exit only: actual PID 1 job ID plus active-exit/enter monotonic timestamps.
    restart: tuple | None


class _Session:
    """Single owner of this FD and all serial correlation. Any exception ends the worker."""
    def __init__(self,peer):
        self.peer = peer
        self.job = self.typed = self.done = self.type_serial = None
        self.installed = self.generator = self.stamp = None
        self.idx = self.lower = self.frames = 0
        self.nonces = set()

    def read(self,awaited,end):
        m = receive(self.peer.sock,end)
        self.frames += 1
        need(self.frames <= 32768, 'frame budget exceeded between cuts')
        if m.get_message_type() == TYPE.METHOD_RETURN:
            serial = m.get_reply_serial()
            if self.type_serial is not None and serial == self.type_serial:
                need(scalar(m,'s') == 'restart', 'job type was not restart')
                self.typed, self.type_serial = self.job,None
                return
            need(awaited is not None and serial == awaited, 'unmatched PID 1 reply')
            return m
        need(m.get_message_type() == TYPE.SIGNAL, 'PID 1 error, unsupported call or lost job object')
        iface,path,member = m.get_interface(),m.get_path(),m.get_member()
        if iface == PROPERTIES and member == 'PropertiesChanged':
            return  # not the source for jobs, type, ordering, or workload execution
        need((iface,path) == (MANAGER,ROOT), 'unknown manager traffic')
        if member in ('UnitNew','UnitRemoved'):
            name,path = value(m,'so')
            need(name not in NAMES, 'observed unit identity changed')
            return
        if member == 'UnitFilesChanged':
            value(m,''); return  # independently checked by role/disk observation
        if member == 'Reloading':
            raise ValueError('manager reload boundary observed')  # either edge suffices to refuse
        need(member in ('JobNew','JobRemoved'), 'unknown manager signal')
        args = value(m,'uos' if member == 'JobNew' else 'uoss')
        ident,jpath,name = args[:3]
        need(ident > 0 and jpath == ROOT+f'/job/{ident}' and name == REGISTER and
             self.idx < len(CUTS) and CUTS[self.idx] == 'apply:exit', 'unexpected manager job')
        if member == 'JobNew':
            need(self.job is None, 'second or overlapping job')
            self.job = ident
            self.type_serial = self.peer.get(jpath,JOB,'JobType',end)
        else:
            need(self.job == ident and self.done is None and args[3] == 'done','unmatched or unsuccessful job')
            self.done = ident

    def wait(self,serial,end):
        while True:
            msg = self.read(serial,end)
            if msg is not None:
                return msg

    def prop(self,path,iface,name,typ,end):
        return scalar(self.wait(self.peer.get(path,iface,name,end),end),typ)

    def method(self,name,sig,end):
        return value(self.wait(self.peer.send(ROOT,MANAGER,name,None,end),end),sig)

    def empty(self,end):
        need(self.method('ListJobs','a(usssoo)',end) == ([],), 'pending PID 1 jobs')

    def arm(self,end):
        self.installed = self.prop(ROOT,MANAGER,'NInstalledJobs','u',end)
        self.method('Subscribe','',end)
        self.empty(end)
        self.generator = self.prop(ROOT,MANAGER,'GeneratorsStartTimestampMonotonic','t',end)
        self.stamp = self.timers(end)
        need(self.installed == self.prop(ROOT,MANAGER,'NInstalledJobs','u',end), 'jobs while arming')

    def timers(self,end):
        states = []
        for name in (REGISTER,SYNC):
            path = unit_path(name)
            need(self.prop(path,UNIT,'Id','s',end) == name and self.prop(path,UNIT,'Names','as',end) == [name]
                 and self.prop(path,UNIT,'ActiveState','s',end) == 'active', 'timer absent, alias or not active')
            down = self.prop(path,UNIT,'ActiveExitTimestampMonotonic','t',end)
            up = self.prop(path,UNIT,'ActiveEnterTimestampMonotonic','t',end)
            need(down <= up and up > 0, 'invalid timer transitions')
            states.append((down,up))
        return tuple(states)

    def cut(self,cut,nonce,request_us,end):
        need(self.idx < len(CUTS) and cut == CUTS[self.idx] and re.fullmatch('[a-f0-9]{32}',nonce)
             and nonce not in self.nonces, 'missing, stale or reordered cut')
        self.empty(end)
        stamp = self.timers(end)
        gen = self.prop(ROOT,MANAGER,'GeneratorsStartTimestampMonotonic','t',end)
        total = self.prop(ROOT,MANAGER,'NInstalledJobs','u',end)
        self.empty(end)  # explicit RPC fence, not a journal tail or a socket-empty test
        expected = cut == 'apply:exit'
        need(gen == self.generator and total == self.installed + int(expected),'missing job or changed manager epoch')
        proof = None
        if expected:
            down,up = stamp[0]
            need(self.job and self.typed == self.done == self.job and self.type_serial is None and
                 self.stamp[0][1] < down and self.lower <= down <= up <= request_us and self.stamp[1] == stamp[1],
                 'no completed typed restart and timer transition inside apply interval')
            proof = (self.job,down,up)
        else:
            need(self.job is None and stamp == self.stamp,'unexpected job or timer transition')
        self.job = self.typed = self.done = self.type_serial = None
        self.stamp,self.installed = stamp,total
        self.idx += 1; self.nonces.add(nonce); self.frames = 0
        self.lower = clock()
        return ManagerCut(cut,nonce,proof)


class _Worker:
    """In-process queues, no socket pathname for third parties to answer the driver's challenge."""
    def __init__(self,peer):
        self.peer = peer
        self.req,self.ack = Queue(1),Queue(1)
        self.stop = threading.Event()
        self.error = False
        self.thread = threading.Thread(target=self.loop,daemon=True)
        self.finished = False

    def loop(self):
        try:
            s = _Session(self.peer)
            s.arm(time.monotonic()+4)
            self.ack.put_nowait('armed')
            while not self.stop.is_set():
                try:
                    cut,nonce,at,end = self.req.get_nowait()
                except Empty:
                    if select.select([self.peer.sock],[],[],0.025)[0]:
                        s.read(None,time.monotonic()+2)
                else:
                    result = s.cut(cut,nonce,at,end)
                    self.ack.put_nowait(result)
                    if cut == 'seal':
                        self.finished = True
                        return
        except BaseException:
            self.error = True
            try: self.ack.put_nowait(None)
            except Full: pass
        finally:
            self.peer.close()

    def checkpoint(self,cut,nonce):
        try:
            need(not self.error and not self.stop.is_set() and not self.finished,'invalidated manager observer')
            self.req.put_nowait((cut,nonce,clock(),time.monotonic()+4))
            r = self.ack.get(timeout=4.5)
            need(isinstance(r,ManagerCut) and (r.cut,r.nonce) == (cut,nonce) and not self.error,'missing manager proof')
            return r
        except BaseException:
            self.stop.set(); raise


@contextmanager
def manager_window(boot):
    """Partial witness only. Never sufficient to enable driver.run(). No reconnect/retry."""
    w = _Worker(guest_peer(boot))
    w.thread.start()
    try:
        need(w.ack.get(timeout=4.5) == 'armed' and not w.error,'manager failed to arm')
        yield w
    finally:
        w.stop.set(); w.thread.join(5)
        need(not w.thread.is_alive() and not w.error and w.finished, 'unsealed or unhealthy manager window')
