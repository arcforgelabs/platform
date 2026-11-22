"""Prepare the host reader before intake. Private signed Noble fallback; never install."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import stat
import subprocess
import tempfile
import time

import keyrings
from image import QEMU_IMG
from refusal import stage
from safeio import ENV, G, M, need, room

APT = '/usr/bin/apt-get'
DPKG_DEB = '/usr/bin/dpkg-deb'
STATUS = Path('/var/lib/dpkg/status')


def _run(cmd, work, deadline, cap, *, apt=False, capture=False):
    seconds = min(120, int(deadline - time.monotonic()))
    need(seconds > 0, 'private reader deadline')
    env = dict(ENV, TMPDIR=str(work))
    if apt:
        env['APT_CONFIG'] = str(work/'apt.conf')

    def limits():
        for key, value in ((resource.RLIMIT_FSIZE, cap), (resource.RLIMIT_CPU, seconds),
                           (resource.RLIMIT_AS, 1536*M), (resource.RLIMIT_CORE, 0)):
            resource.setrlimit(key, (value, value))

    with tempfile.TemporaryFile(dir=work) as out:
        with subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                              stdout=out if capture else subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              preexec_fn=limits, start_new_session=True) as proc:
            try:
                need(proc.wait(timeout=seconds) == 0, 'reader command failed')
            except BaseException:
                # APT and dpkg-deb spawn acquisition/decompression helpers.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                raise
        out.seek(0)
        data = out.read(64*1024 + 1)
        need(len(data) <= 64*1024, 'reader output too large')
        return data


def _repository(apt):
    # APT_CONFIG is read first: do not load runner fragments, hooks, extra
    # sources, preferences, credentials, status overlays or cache contents.
    need(apt.resolve() == apt and re.fullmatch(r'/[A-Za-z0-9/_.-]+', str(apt)), 'unsafe config path')
    keyrings.checked_bytes(Path(keyrings.ARCHIVE), anchor=True)
    for name in ('empty', 'lists/partial', 'archives/partial', 'dpkg/updates'):
        (apt/name).mkdir(parents=True)
    with STATUS.open('rb') as src:
        data = src.read(32*M+1)
    need(0 < len(data) <= 32*M, 'host status size')
    (apt/'dpkg/status').write_bytes(data)
    sources = (('archive', 'noble'), ('archive', 'noble-updates'), ('security', 'noble-security'))
    (apt/'sources.list').write_text(''.join(
        f'deb [arch=amd64 signed-by={keyrings.ARCHIVE}] https://{host}.ubuntu.com/ubuntu {suite} main universe\n'
        for host, suite in sources))
    (apt/'apt.conf').write_text(f'''Dir::Etc "{apt}"; Dir::Etc::parts "empty"; Dir::Etc::main "/dev/null";
Dir::State "{apt}"; Dir::State::status "{apt}/dpkg/status";
Dir::Cache "{apt}"; Dir::Log "{apt}";
Dir::Cache::pkgcache ""; Dir::Cache::srcpkgcache "";
APT::Architecture "amd64"; Acquire::Languages "none"; Acquire::Retries "0";
Acquire::PDiffs "false"; Acquire::GzipIndexes "true"; Acquire::https::AllowRedirect "false";
APT::Update::Error-Mode "any"; Acquire::AllowInsecureRepositories "false";
Acquire::AllowDowngradeToInsecureRepositories "false"; APT::Get::AllowUnauthenticated "false";
''')


def _download(apt, deadline):
    args = ['-y', '--download-only', '--no-install-recommends', '--no-remove', '--reinstall', 'install', 'qemu-utils']
    # Use the resolver plan only to budget. APT itself checks package hashes
    # against its signed indexes; never fetch a URI from this output ourselves.
    plan = _run([APT, '-qq', '--print-uris', *args], apt, deadline, M, apt=True, capture=True)
    sizes = []
    for line in plan.splitlines():
        row = line.split()
        need(len(row) == 4 and row[0].startswith((b"'https://archive.ubuntu.com/ubuntu/",
             b"'https://security.ubuntu.com/ubuntu/")) and row[1].endswith(b'.deb') and row[2].isdigit(), 'bad plan')
        sizes.append(int(row[2]))
    need(0 < len(sizes) <= 64 and min(sizes) > 0 and sum(sizes) <= 128*M, 'package budget')
    room(apt, sum(sizes))
    _run([APT, '-qq', *args], apt, deadline, 128*M, apt=True)
    debs = sorted((apt/'archives').glob('*.deb'))
    need(all(stat.S_ISREG(d.lstat().st_mode) and d.stat().st_nlink == 1 for d in debs)
         and sorted(d.stat().st_size for d in debs) == sorted(sizes), 'incomplete package set')
    return debs


def _extract(root, apt, debs, deadline):
    # Installed-Size is authenticated control metadata in each downloaded deb.
    kib = 0
    for deb in debs:
        field = _run([DPKG_DEB, '-f', deb, 'Installed-Size'], apt, deadline, M, capture=True).strip()
        need(field.isdigit() and 0 < int(field) <= 512*1024, 'bad package size')
        kib += int(field)
    need(kib <= 512*1024, 'extraction budget')
    room(apt, 2*kib*1024 + 32*M)  # filesystem blocks and metadata headroom
    root.mkdir()
    for deb in debs:
        _run([DPKG_DEB, '-x', deb, root], apt, deadline, 256*M)


def _executable(path):
    need(path.resolve(strict=True) == path and stat.S_ISREG(path.lstat().st_mode)
         and os.access(path, os.X_OK), 'not the requested executable')


def _check(tool, work, deadline):
    _executable(tool)
    version = _run([tool, '--version'], work, min(deadline, time.monotonic() + 10), 64*1024, capture=True)
    need(re.match(rb'qemu-img version [0-9]+\.', version), 'wrong reader')


@contextmanager
def prepared(work):
    deadline = time.monotonic() + 300
    native = Path(QEMU_IMG)
    if os.path.lexists(native):
        with stage('converter-check'):
            _check(native, work, deadline)
        yield str(native)
        return

    with tempfile.TemporaryDirectory(dir=work, prefix='converter-') as tmp:
        base = Path(tmp)
        root, apt, tool = base/'root', base/'apt', base/'qemu-img'
        with stage('converter-repository'):
            room(base, 2*G)  # three fixed suites, two components, amd64 indexes only
            _repository(apt)
            _run([APT, '-qq', 'update'], apt, deadline, 128*M, apt=True)
        with stage('converter-download'):
            debs = _download(apt, deadline)
        with stage('converter-extract'):
            _extract(root, apt, debs, deadline)
            shutil.rmtree(apt)
        with stage('converter-check'):
            binary = root/'usr/bin/qemu-img'
            _executable(binary)
            # The path alphabet was checked before generating APT config. Only
            # this process's helper gets private libraries; no caller env edits.
            tool.write_text(f'#!/bin/sh\nexport LD_LIBRARY_PATH={root}/usr/lib/x86_64-linux-gnu:{root}/lib/x86_64-linux-gnu\n'
                            f'exec {binary} "$@"\n')
            tool.chmod(0o700)
            _check(tool, base, deadline)
        yield str(tool)
