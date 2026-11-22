"""Guest-qualified fixed controls only. No root shell, arguments, external paths or restart/reload of real units."""
from pathlib import Path
import os
import re
import platform
import socket
import stat
import subprocess
import sys

ROOT=Path('/run/stock-witness-1634')
RUN='/usr/bin/systemd-run'
SCRATCH='witness1634-scratch-exec.service'
IO=dict(stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        env={'PATH':'/usr/bin:/bin','LC_ALL':'C','SYSTEMD_PAGER':'cat'})


class ExpectedLatch(Exception): pass


def exec_controls(boot):
    from kernel_exec import guest_exec_guard
    # Deliberate refusal escapes the real context manager; do not fake an 18-cut seal.
    try:
        with guest_exec_guard(boot) as g:
            start=g.check()
            subprocess.run(['/usr/bin/true'],**IO,check=True,timeout=5)
            if g.check()!=start+1: raise ValueError('uncertain positive activity')
            # systemd-run waits for this program's actual exit status. No payload or unit log exported.
            code=("import pathlib,sys; sys.exit(pathlib.Path('/proc/self/cgroup').read_bytes() != "
                  +repr(('0::/system.slice/'+SCRATCH+'\n').encode())+")")
            subprocess.run([RUN,'--quiet','--wait','--collect','--unit='+SCRATCH,'--service-type=exec',
                            '--property=NoNewPrivileges=yes','/usr/bin/python3','-IB','-c',code],
                           **IO,check=True,timeout=15)
            try: g.check()
            except ValueError as exc:
                if exc.args==('execution outside the admitted driver cgroup',): raise ExpectedLatch from None
                raise
            raise ValueError('no forbidden exec detected')
    except ExpectedLatch: return


def smoke_identity():
    # Early non-effectful dependency probes are meaningful only in the expected smoke envelope.
    # This is not full admission. No manager calls or BPF syscalls are made under this check.
    return (os.getuid()==os.geteuid()==0 and platform.machine()=='x86_64' and
            platform.freedesktop_os_release().get('VERSION_ID')=='26.04' and
            socket.gethostname()=='rehearsal-1634' and os.listdir('/sys/class/net')==['lo'] and
            Path('/sys/class/dmi/id/product_serial').read_text().strip()=='fixture-1634-no-network' and
            Path('/proc/1/comm').read_text().strip()=='systemd')


def local_hosts(raw):
    # Change just one database, retaining all other signed-image NSS lines and comments.
    lines=raw.splitlines(keepends=True)
    hits=[i for i,line in enumerate(lines) if re.match(rb'^\s*hosts\s*:',line)]
    if len(hits)!=1 or not raw.isascii(): raise ValueError('ambiguous NSS file')
    i=hits[0]; _,mark,comment=lines[i].partition(b'#')
    lines[i]=b'hosts: files'+(b' #'+comment if mark else b'\n')
    return b''.join(lines)


def admit_controls():
    from admission import AdmissionError,require_guest
    try: require_guest()
    except AdmissionError as exc:
        # The fixed guest check validates root, DMI, namespace, exact disks, mounts and no NIC
        # BEFORE this one refusal. No other failed predicate authorizes even the fixture edit.
        if exc.args!=('nonlocal NSS hosts policy',): raise
        fd=os.open('/etc/nsswitch.conf',os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        with os.fdopen(fd,'r+b') as f:
            st=os.fstat(fd)
            if not (stat.S_ISREG(st.st_mode) and st.st_uid==st.st_gid==0 and st.st_nlink==1 and
                    not st.st_mode&0o022 and 0<st.st_size<=8192): raise ValueError('unexpected NSS file')
            raw=f.read(8193)
            if len(raw)!=st.st_size: raise ValueError('changed NSS file')
            data=local_hosts(raw); f.seek(0); f.write(data); f.truncate(); f.flush()
        require_guest()  # all checks again, including resolv.conf; no substitution for admission


def controls():
    if not smoke_identity(): return 'refused.untested.untested.untested.untested'
    try:
        from gi.repository import Gio,GLib
        Gio.DBusMessage.new_method_call(None,'/','org.freedesktop.DBus.Peer','Ping').set_serial(1)
        GLib.Variant('(s)',('local',))
        gio='loaded'
    except Exception: gio='unavailable'
    try:
        from kernel_exec import _Lib
        _Lib()  # resolve stock libbpf symbols, no syscall, map or attach yet
        bpf='loaded'
    except Exception: bpf='unavailable'
    mgr=guard='untested'
    try:
        admit_controls()
        if (any(row.split(':',1)[0]=='arc-operator' for row in Path('/etc/passwd').read_text().splitlines())
                or any(Path('/etc/ssh').glob('ssh_host_*_key'))):
            raise ValueError('unexpected identity')
    except (OSError,ValueError): return '.'.join(('refused',gio,bpf,mgr,guard))
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip().replace('-','')
    if gio=='loaded':
        try:
            from scratch_manager import exercise
            exercise(boot); mgr='restart-seen'
        except Exception: mgr='ambiguous'
    if bpf=='loaded':
        try: exec_controls(boot); guard='controls-seen'
        except Exception: guard='ambiguous'
    return '.'.join(('ok',gio,bpf,mgr,guard))

def main():
    if (len(sys.argv)!=1 or Path(__file__)!=ROOT/'control.py' or not sys.flags.isolated or
        os.getuid()!=0 or os.geteuid()!=0): raise ValueError('not fixed guest entry')
    sys.path.insert(0,str(ROOT))  # only the root-owned seed directory; -I disables cwd/user packages
    import result
    nonce=(ROOT/'challenge').read_text(); status=controls(); result.verdict(status)
    if not re.fullmatch('[0-9a-f]{32}',nonce): raise ValueError('invalid challenge')
    # Direct serial only: do not rely on cloud-init forwarding stdout or logging a duplicate.
    fd=os.open('/dev/ttyS0',os.O_WRONLY|os.O_NOCTTY|os.O_CLOEXEC)
    try:
        line=b'\n'+result.PREFIX+nonce.encode()+b' '+status.encode()+b'\n'
        if os.write(fd,line)!=len(line): raise OSError('short serial write')
    finally: os.close(fd)


if __name__=='__main__': main()
