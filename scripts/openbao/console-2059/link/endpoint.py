"""Create a disposable TLS identity without writing a key to the image or volume."""
from contextlib import contextmanager,ExitStack
import fcntl
import os
from confinement import memory_only
import subprocess
from bootstrap import Exchange
from channel import HOST,check

SEALS=fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_GROW|fcntl.F_SEAL_WRITE|fcntl.F_SEAL_SEAL

@contextmanager
def local_identity(snapshot,server):
    memory_only()
    check(type(server) is bool)
    name=HOST if server else "runner.invalid"
    with ExitStack() as close:
        fds=[]
        for _ in range(2):
            fd=os.memfd_create("console-link",os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
            close.callback(os.close,fd)
            os.fchmod(fd,0o600)
            fds.append(fd)
        cert,key=[f"/proc/self/fd/{fd}" for fd in fds]
        subprocess.run(["/usr/bin/openssl","req","-x509","-newkey","ec","-pkeyopt",
            "ec_paramgen_curve:prime256v1","-noenc","-keyout",key,"-out",cert,"-days","1",
            "-subj","/CN="+name,"-addext","subjectAltName=DNS:"+name,
            "-addext","extendedKeyUsage="+("serverAuth" if server else "clientAuth")],
            env={"PATH":"/usr/bin:/bin"},cwd="/",pass_fds=tuple(fds),timeout=8,check=True,
            stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for fd in fds:
            check(0<os.fstat(fd).st_size<=3072)
            fcntl.fcntl(fd,fcntl.F_ADD_SEALS,SEALS)
            check(fcntl.fcntl(fd,fcntl.F_GET_SEALS)==SEALS)
        public=os.pread(fds[0],3072,0).decode("ascii")
        endpoint=Exchange(snapshot,public,server)
        def connect(trusted):
            channel=endpoint.connect(trusted,snapshot,cert,key)
            return channel,endpoint.binding
        yield public,connect
