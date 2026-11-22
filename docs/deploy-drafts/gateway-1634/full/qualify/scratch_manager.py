"""Only a disposable, create-only transient oneshot. Observe it; do not intercept its client."""
from contextlib import closing
import subprocess
import time

from admission import require_guest
from manager_watch import JOB,UNIT,unit_path
from pid1_peer import ROOT,MANAGER,TYPE,PROPERTIES,guest_peer,receive,need,scalar,value

NAME='witness1634-scratch-restart.service'
PATH=unit_path(NAME)
CTL='/usr/bin/systemctl'
IO=dict(stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        env={'PATH':'/usr/bin:/bin','LC_ALL':'C','SYSTEMD_PAGER':'cat'})


class Scan:
    def __init__(self,peer):
        self.p=peer; self.end=time.monotonic()+20; self.frames=0
        self.open=False; self.ident=self.lookup=None; self.typed=self.done=False

    def read(self,reply=None):
        self.frames+=1
        need(self.frames<=2048,'noisy guest manager')
        m=receive(self.p.sock,self.end)
        if m.get_message_type()==TYPE.METHOD_RETURN:
            seq=m.get_reply_serial()
            if self.lookup is not None and seq==self.lookup:
                need(scalar(m,'s')=='restart','not a restart'); self.typed=True; self.lookup=None; return
            need(reply is not None and seq==reply,'uncorrelated reply'); return m
        need(m.get_message_type()==TYPE.SIGNAL,'manager error or vanished job')
        if m.get_interface()==PROPERTIES and m.get_member()=='PropertiesChanged': return
        need(m.get_interface()==MANAGER and m.get_path()==ROOT,'unexpected manager traffic')
        name=m.get_member()
        if name in ('UnitNew','UnitRemoved'):
            need(value(m,'so')[0]!=NAME,'scratch identity changed'); return
        need(self.open and name in ('JobNew','JobRemoved'),'unexpected manager effect')
        a=value(m,'uos' if name=='JobNew' else 'uoss')
        need(a[0]>0 and a[1]==ROOT+'/job/'+str(a[0]) and a[2]==NAME,'unrelated job')
        if name=='JobNew':
            need(self.ident is None,'multiple jobs'); self.ident=a[0]
            self.lookup=self.p.get(a[1],JOB,'JobType',self.end)
        else:
            need(self.ident==a[0] and not self.done and a[3]=='done','unmatched or unsuccessful job'); self.done=True

    def wait(self,seq):
        while True:
            m=self.read(seq)
            if m is not None: return m

    def prop(self,path,iface,key,typ):
        return scalar(self.wait(self.p.get(path,iface,key,self.end)),typ)

    def state(self):
        need(self.prop(PATH,UNIT,'Names','as')==[NAME] and self.prop(PATH,UNIT,'ActiveState','s')=='active',
             'ambiguous scratch identity or state')
        return self.prop(PATH,UNIT,'ActiveEnterTimestampMonotonic','t')

    def restart(self):
        value(self.wait(self.p.send(ROOT,MANAGER,'Subscribe',None,self.end)),'')
        old=self.state(); total=self.prop(ROOT,MANAGER,'NInstalledJobs','u'); self.open=True
        before=time.monotonic_ns()//1000
        proc=subprocess.Popen([CTL,'--no-ask-password','restart',NAME],**IO)
        try:
            while not (self.typed and self.done): self.read()
            need(proc.wait(timeout=max(0,self.end-time.monotonic()))==0,'control failed')
        finally:
            if proc.poll() is None: proc.kill(); proc.wait(timeout=2)
        after=time.monotonic_ns()//1000; self.open=False
        down=self.prop(PATH,UNIT,'ActiveExitTimestampMonotonic','t'); up=self.state()
        need(old<down and before<=down<=up<=after and self.prop(ROOT,MANAGER,'NInstalledJobs','u')==total+1,
             'no unambiguous scratch transition')


def exercise(boot):
    require_guest()
    # systemd-run refuses a name collision; do not use --replace or enable anything on disk.
    subprocess.run(['/usr/bin/systemd-run','--quiet','--unit='+NAME,'--service-type=oneshot',
                    '--remain-after-exit','--property=NoNewPrivileges=yes','/usr/bin/sleep','1'],
                   **IO,check=True,timeout=12)
    try:
        with closing(guest_peer(boot)) as peer: Scan(peer).restart()
    finally:
        subprocess.run([CTL,'--no-ask-password','stop',NAME],**IO,check=True,timeout=12)
