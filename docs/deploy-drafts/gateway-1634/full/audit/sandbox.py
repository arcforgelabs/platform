"""Hosted OCI configuration. Synthetic policy tests do not launch runc or fetch packages."""
import errno
import json
import os
import re
from pathlib import Path
import shutil
import stat
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import control_schema

M = 1 << 20
G = 1 << 30
KEYS = '/run/gateway-1634-keyrings'
ENTRY = '/src/docs/deploy-drafts/gateway-1634/full/audit/hosted_verify.py'
INPUTS = {'candidate.zip', 'ubuntu-26.04-server-cloudimg-amd64.img', 'SHA256SUMS', 'SHA256SUMS.gpg'}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def check(scratch):
    fs = os.statvfs(scratch)
    need(scratch.is_mount() and 0 < fs.f_blocks * fs.f_frsize <= 7680*M, 'need capped scratch mount')
    need((scratch/'inputs').resolve(strict=True) == scratch/'inputs', 'indirect input directory')
    files = list((scratch/'inputs').iterdir())
    need({p.name for p in files} == INPUTS, 'unexpected input inventory')
    for p in files:
        st = p.lstat()
        need(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_dev == scratch.stat().st_dev,
             'unsafe input file')
    # Called again AFTER removing all APT archives and lists. Allow the worst
    # case fully allocated fixed raw + image.run(3 x 32 MiB status cap),
    # rounding/metadata, and the 2 GiB floor. Never count sparse savings.
    need(shutil.disk_usage(scratch).free >= 3584*M + 100*M + 2*G, 'insufficient reader reserve')


def config(scratch, uid, gid):
    need(uid > 0 and gid > 0, 'root reader forbidden')

    def bind(src, dst, mode):
        # Non-recursive: no incidental submounts. Parsers cannot execute input
        # or workspace binaries (or use setuid/device nodes on these mounts).
        return dict(source=str(src), destination=dst, type='bind', options=['bind', mode, 'nosuid', 'nodev', 'noexec'])

    mounts = [dict(source='proc', type='proc', destination='/proc', options=['ro', 'nosuid', 'nodev', 'noexec', 'subset=pid']),
              dict(source='tmpfs', type='tmpfs', destination='/dev', options=['nosuid', 'noexec', 'mode=755', 'size=64k']),
              bind(scratch/'inputs', '/input', 'ro'), bind(scratch/'reader', '/src', 'ro'),
              bind(KEYS, KEYS, 'ro'), bind(scratch/'work', '/work', 'rw')]
    # No socket creation (including AF_VSOCK/netlink), no io_uring alternate
    # socket API. APT may use anonymous AF_UNIX socketpairs for local helpers.
    def deny(names, args=None, code=errno.EPERM):
        return dict(names=names.split(), action='SCMP_ACT_ERRNO', errnoRet=code, args=args or [])

    rules = [deny('socket io_uring_setup io_uring_enter io_uring_register unshare setns mount umount2 ptrace bpf '
                  'keyctl add_key request_key open_by_handle_at perf_event_open userfaultfd'),
             deny('socketpair', [dict(index=0, op='SCMP_CMP_NE', value=1)]),
             deny('clone3', code=errno.ENOSYS)]
    # Thread/process creation remains available, but no new namespaces.
    for flag in (0x80, 0x20000, 0x02000000, 0x04000000, 0x08000000, 0x10000000, 0x20000000, 0x40000000):
        rules.append(deny('clone', [dict(index=0, op='SCMP_CMP_MASKED_EQ', value=flag, valueTwo=flag)]))
    return dict(ociVersion='1.0.2', root=dict(path='rootfs', readonly=True), hostname='offline-reader', mounts=mounts,
                process=dict(terminal=False, cwd='/work', user=dict(uid=uid, gid=gid, additionalGids=[]),
                             args=['/usr/bin/python3', '-B', ENTRY], noNewPrivileges=True,
                             env=['PATH=/usr/bin:/bin', 'HOME=/nonexistent', 'LC_ALL=C', 'TMPDIR=/work'],
                             capabilities={k: [] for k in ('bounding', 'effective', 'permitted', 'ambient', 'inheritable')},
                             rlimits=[dict(type='RLIMIT_CORE', soft=0, hard=0)]),
                linux=dict(rootfsPropagation='private', namespaces=[dict(type=t) for t in
                           ('mount', 'pid', 'network', 'ipc', 'uts', 'cgroup')],
                           resources=dict(pids=dict(limit=128), memory=dict(limit=3*G),
                                          devices=[dict(allow=False, access='rwm')] + [dict(allow=True, type='c',
                                                  major=1, minor=n, access='rw') for n in (3, 5, 7, 8, 9)]),
                           seccomp=dict(defaultAction='SCMP_ACT_ALLOW', architectures=['SCMP_ARCH_X86_64'], syscalls=rules)))


def receipt(raw):
    need(0 < len(raw) <= 16384, 'invalid receipt size')
    data = json.loads(raw)
    # Input bytes never control the host command stream. Print only the expected,
    # typed evidence fields; this is an outer transport check, not a second audit.
    hashes = {'lock_sha256', 'source_plan_sha256', 'image_sha256', 'status_sha256', 'artifact_sha256',
              'archive_keyring_sha256', 'image_keyring_sha256'}
    counts = {'artifact_bytes', 'artifact_id', 'stage_run', 'locked_ubuntu_debs', 'release_files'}
    strings = {'stage_commit': '[0-9a-f]{40}', 'image_signer': '[0-9A-F]{40}', 'snapshot_utc': '[0-9]{8}T[0-9]{6}Z',
               'apt_version': '[A-Za-z0-9.+:~_-]{1,64}'}
    def matches(pattern, value):
        return isinstance(value, str) and re.fullmatch(pattern, value)
    need(isinstance(data, dict) and set(data) == hashes | counts | strings.keys() | {'inrelease_sha256', 'independent_extraction','control_inventory'}
         and all(matches('[0-9a-f]{64}', data[k]) for k in hashes)
         and all(type(data[k]) is int and 0 <= data[k] < 2**63 for k in counts)
         and all(matches(p, data[k]) for k, p in strings.items()), 'not an audit receipt')
    control_schema.validate(data['control_inventory'])
    releases = data['inrelease_sha256']
    need(isinstance(releases, dict) and set(releases) == {'resolute','resolute-updates','resolute-security'} and
         all(matches('[0-9a-f]{64}', v) for v in releases.values()), 'wrong snapshot receipt')
    proof = data['independent_extraction']
    need(isinstance(proof, dict) and set(proof) == {'partition_start','partition_sectors','inode','virtual_bytes','raw_allocated_bytes'}
         and matches('[1-9][0-9]{0,19}', proof['inode']) and all(type(v) is int and 0 < v < 2**63 for k,v in proof.items()
                                                                  if k != 'inode'), 'wrong original status proof')
    line = json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False)
    need('::' not in line and '##[' not in line, 'unsafe receipt')
    return line


# Static, ordered stdout protocol. Do not quote any sandbox-controlled bytes,
# even on invalid UTF-8/JSON, a killed reader, or a truncated/oversized reply.
PHASES = ('keys', 'plan', 'image-signature', 'image-extract', 'raw-reserve', 'qemu-convert',
          'gpt', 'partition', 'debugfs-stat', 'debugfs-read', 'original-controls', 'zip', 'inventory',
          'release', 'indexes', 'apt-index', 'apt-local', 'provenance', 'deb-check', 'incoming-controls', 'receipt')


def finish(raw, complete):
    last = 'entry'
    for phase in PHASES:
        marker = ('audit:' + phase + '\n').encode('ascii')
        if not raw.startswith(marker):
            break
        raw = raw[len(marker):]
        last = phase
    else:
        if complete:
            try:
                return receipt(raw)
            except (ValueError, TypeError, RecursionError):
                pass
    if last == 'original-controls' and not complete:
        for code in control_schema.ORIGINAL_REASONS:
            if raw == ('audit:refused-' + code + '\n').encode('ascii'):
                last += '/' + code
                break
    raise SystemExit('Offline audit failed at ' + last + '; no receipt.')


if __name__ == '__main__':
    if sys.argv[1:] in (['complete'], ['failed']):
        raw = sys.stdin.buffer.read(16385)
        print(finish(raw, sys.argv[1] == 'complete' and len(raw) <= 16384))
    else:
        action, path = sys.argv[1:]
        path = Path(path)
        check(path)
        if action in ('probe', 'config'):
            policy = config(path, os.getuid(), os.getgid())
            if action == 'probe':
                # Fixed local probe, not read from the sandbox source or inputs.
                probe = Path(__file__).with_name('sandbox_probe.py').read_text()
                policy['process']['args'] = ['/usr/bin/python3', '-IB', '-c', probe]
            print(json.dumps(policy))
        else:
            need(action == 'check', 'unknown operation')
