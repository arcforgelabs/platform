"""Observe only: no NSS change, unit operation, libbpf/manager connection or control invocation."""
from fnmatch import fnmatchcase
import os
from pathlib import Path
import re
import stat
import sys

ROOT = Path('/run/admission-diagnostic-1634')
if __name__=='__main__':
    if (not sys.flags.isolated or len(sys.argv)!=1 or Path(__file__)!=ROOT/'probe.py' or
            os.getuid()!=os.geteuid() or os.getuid()!=0): raise SystemExit(1)
    sys.path.insert(0,str(ROOT))
import admission
import codes


def identity():
    # Observe only names/presence. Never open key files (even in the error path).
    try:
        if any(r.partition(':')[0]=='arc-operator' for r in Path('/etc/passwd').read_text().splitlines()):
            return 'operator-present'
        if any(fnmatchcase(name,'ssh_host_*_key') for name in os.listdir('/etc/ssh')):
            return 'host-key-present'
    except (ValueError,OSError): return 'identity-unavailable'
    return 'no-refusal'


def nss_observation():
    # This path is reachable ONLY after the exact admission checker refused the NSS policy.
    # No edit, simulated admission, file substitution or authorization. Test the remaining
    # resolver predicate on its original input, isolating only the local-hosts prerequisite.
    try:
        fd=os.open('/etc/nsswitch.conf',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
        with os.fdopen(fd,'rb') as f:
            st=os.fstat(fd)
            if not (stat.S_ISREG(st.st_mode) and st.st_uid==st.st_gid==0 and st.st_nlink==1 and
                    not st.st_mode&0o022 and 0<st.st_size<=8192): return 'nss-file'
            raw=f.read(8193)
            if len(raw)!=st.st_size: return 'nss-file'
        if not raw.isascii() or sum(bool(re.match(rb'^\s*hosts\s*:',x)) for x in raw.splitlines())!=1:
            return 'nss-format'
    except (ValueError,OSError): return 'nss-unreadable'
    try:
        admission._resolver('hosts: files',Path('/etc/resolv.conf').read_text())
    except admission.AdmissionError as exc:
        code=codes.MESSAGES.get(exc.args[0]) if len(exc.args)==1 else None
        if code in ('resolver-address','resolver-policy'): return 'nss-and-'+code
        return 'unclassified'
    except (ValueError,OSError): return 'nss-and-resolver-unavailable'
    extra=identity()
    return 'nss-preparation-not-run' if extra=='no-refusal' else 'nss-and-'+extra


def observe():
    try: admission.require_guest()
    except admission.AdmissionError as exc:
        code=codes.MESSAGES.get(exc.args[0],'unclassified') if len(exc.args)==1 else 'unclassified'
        if code=='evidence-unavailable':
            # `from None` suppresses display, not __context__. Never format either exception.
            cause=exc.__context__
            if type(cause) is admission._InputFailure and len(cause.args)==1 and cause.args[0] in codes.INPUTS:
                return 'input-'+cause.args[0]
            raise ValueError('unmapped diagnostic failure') from None  # no generic receipt
        return nss_observation() if code=='nss-policy' else code
    return identity()


def main():
    packet=b'\n'+codes.line((ROOT/'challenge').read_text(),observe())+b'\n'
    fd=os.open('/dev/ttyS0',os.O_WRONLY|os.O_NOCTTY|os.O_CLOEXEC)
    try:
        if os.write(fd,packet)!=len(packet): raise OSError('incomplete receipt')
    finally: os.close(fd)


if __name__=='__main__':
    try: main()
    except Exception: raise SystemExit(1) from None  # no guest exception or filename in serial output
