"""Fixed host worker. The installed gateway owner supplies only reviewed constants.

No CLI, stdin request, global repository, shell, apt update or automatic rollback.
The check reads stock Ubuntu apt evidence and fixed signed Git PPA metadata.
Only private temporary metadata files are written during a check.
"""
import base64
import contextlib
import selectors
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import fcntl
import gzip
import io
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import subprocess
import tempfile
import time
import urllib.request

ROOT = Path('/var/lib/platform-fixed-git-repair')
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/root', 'LANG': 'C',
       'DEBIAN_FRONTEND': 'noninteractive', 'NEEDRESTART_MODE': 'l'}
SHA = re.compile(r'[0-9a-f]{64}')
VERSION = re.compile(r'[0-9][A-Za-z0-9.+:~_-]{0,99}')
# Public Launchpad keys; custody and rotation: docs/support-access.md.
PPA = 'https://ppa.launchpadcontent.net/git-core/ppa/ubuntu/'
PPA_FINGERPRINT = 'F911AB184317630C59970973E363C90F8F1B6217'
PPA_KEYRING = base64.b64decode(
    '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'
    'yf8OvoneUv9z2b1xPl8WnE4iwXg='
)
INDEX = 'main/binary-amd64/Packages.gz'
MAX_DEB = 32 * 1024 * 1024

# Runs only as the existing service account, never as root. It resolves the
# service's normal PATH and actually invokes its normal Git wrapper.
USER_PROBE = r'''
import hashlib, json, os, shutil, subprocess
path = shutil.which('git')
if not path:
    raise SystemExit(1)
with open(path, 'rb') as stream:
    digest = hashlib.sha256(stream.read()).hexdigest()
result = subprocess.run(['git', '--no-lazy-fetch', '--version'], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
print(json.dumps({'path': path, 'sha256': digest, 'supports': result.returncode == 0}))
'''


def run(argv, *, cwd=None, timeout=45, check=True):
    result = subprocess.run(argv, cwd=cwd, env=ENV, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=timeout)
    if len(result.stdout) > 1024 * 1024 or (check and result.returncode):
        raise ValueError('fixed command failed')
    return result


def read(*argv, cwd=None):
    return run(list(argv), cwd=cwd).stdout.decode().strip()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def trusted_directory(path):
    for directory in reversed((path, *path.parents)):
        st = directory.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
            raise ValueError('unsafe repair custody')


def write_once(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
    directory = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def instance(server):
    if (os.geteuid() != 0 or socket.gethostname() != 'prod-gw-c235hc-01'
            or read('/usr/bin/cloud-init', 'query', 'instance_id') != server):
        raise ValueError('wrong pinned instance')


def managed_git():
    account = pwd.getpwnam('openclaw')
    if account.pw_dir != '/home/openclaw' or account.pw_uid == 0:
        raise ValueError('unexpected managed account')
    prefix = ['/usr/sbin/runuser', '-u', 'openclaw', '--', '/usr/bin/env', '-i',
              'HOME=/home/openclaw', 'XDG_RUNTIME_DIR=/run/user/' + str(account.pw_uid),
              'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/' + str(account.pw_uid) + '/bus']
    pid = read(*prefix, '/usr/bin/systemctl', '--user', 'show', 'openclaw-gateway.service',
               '--property=MainPID', '--value', cwd=account.pw_dir)
    if not re.fullmatch(r'[1-9][0-9]{0,8}', pid) or Path('/proc/' + pid).stat().st_uid != account.pw_uid:
        raise ValueError('managed service process unavailable')
    raw = Path('/proc/' + pid + '/environ').read_bytes()
    if len(raw) > 131072:
        raise ValueError('managed service environment exceeds bound')
    paths = [part[5:].decode() for part in raw.split(b'\0') if part.startswith(b'PATH=')]
    if len(paths) != 1 or not paths[0] or len(paths[0]) > 4096:
        raise ValueError('managed service PATH unavailable')
    state = json.loads(read(*prefix, 'PATH=' + paths[0], '/usr/bin/python3', '-I', '-c', USER_PROBE, cwd=account.pw_dir))
    if (set(state) != {'path', 'sha256', 'supports'} or not isinstance(state['path'], str)
            or not state['path'].startswith('/') or len(state['path']) > 512
            or not SHA.fullmatch(state['sha256']) or type(state['supports']) is not bool):
        raise ValueError('invalid managed Git observation')
    return {**state, 'path_sha256': hashlib.sha256(paths[0].encode()).hexdigest()}


class PackageEvidenceRefused(ValueError):
    """Only fixed check labels and public package versions may leave this error."""

    def __init__(self, reason, package, selection, codename, version):
        super().__init__('package evidence refused')
        self.evidence = {'reason': reason, 'package': package, 'selection': selection,
                         'os': codename, 'version': version}


PACKAGE_REASONS = frozenset({'version-unavailable', 'source-name', 'origin-missing',
    'origin-untrusted', 'origin-name', 'origin-label', 'origin-codename',
    'archive-uri', 'archive-host', 'archive-missing', 'archive-hash'})


def package_evidence(error):
    if type(error) is not PackageEvidenceRefused:
        return None
    value = error.evidence
    if (not isinstance(value, dict) or set(value) != {'reason', 'package', 'selection', 'os', 'version'}
            or not all(isinstance(item, str) for item in value.values())
            or value['reason'] not in PACKAGE_REASONS or value['package'] not in ('git', 'git-man')
            or value['selection'] not in ('candidate', 'rollback')
            or not isinstance(value['os'], str) or not re.fullmatch(r'[a-z]{1,32}', value['os'])
            or not isinstance(value['version'], str)
            or not (value['version'] == 'unavailable' or VERSION.fullmatch(value['version']))):
        return None
    return dict(value)


def archive_path(filename, package, architecture):
    # Metadata selects a filename, never a host or a URL.
    if not isinstance(filename, str) or not re.fullmatch(
            r'pool/main/g/git/' + re.escape(package) + r'_[A-Za-z0-9.+~_-]{1,120}_'
            + re.escape(architecture) + r'\.deb', filename):
        raise ValueError('invalid fixed archive filename')
    return filename


def fetch(url, limit, seconds=20):
    # No proxy, ambient credentials, redirects or unbounded response.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError('archive redirect refused')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    deadline, data = time.monotonic() + seconds, bytearray()
    with opener.open(url, timeout=min(seconds, 10)) as response:
        if response.status != 200 or response.headers.get('Content-Encoding', 'identity') != 'identity':
            raise ValueError('invalid archive response')
        while True:
            if time.monotonic() > deadline:
                raise ValueError('archive time bound exceeded')
            # One socket read per deadline check (read() can wait for a full block).
            block = response.read1(min(65536, limit + 1 - len(data)))
            data.extend(block)
            if len(data) > limit:
                raise ValueError('archive size bound exceeded')
            if not block:
                return bytes(data)


def paragraphs(data):
    import apt_pkg
    # Use the stock Debian control-file parser; reject duplicate fields.
    for paragraph in data.decode('utf-8').strip().split('\n\n'):
        keys = [line.split(':', 1)[0].lower() for line in paragraph.splitlines()
                if line and not line[0].isspace()]
        if len(keys) != len(set(keys)):
            raise ValueError('duplicate metadata field')
        yield apt_pkg.TagSection(paragraph + chr(10))


def ppa_candidates():
    import apt_pkg
    signed = fetch(PPA + 'dists/noble/InRelease', 128 * 1024)
    with tempfile.TemporaryDirectory(prefix='fixed-git-metadata-') as scratch:
        directory = Path(scratch)
        (directory / 'keys.gpg').write_bytes(PPA_KEYRING)
        (directory / 'InRelease').write_bytes(signed)
        # Launchpad dual-signs with the legacy key. Both are the same fixed PPA.
        # Require gpgv success AND a valid signature from the current pinned key.
        status = read('/usr/bin/gpgv', '--homedir', scratch, '--keyring', str(directory / 'keys.gpg'),
                      '--status-fd', '1', '--output', str(directory / 'Release'),
                      str(directory / 'InRelease'))
        if not any(line.startswith('[GNUPG:] VALIDSIG ' + PPA_FINGERPRINT + ' ')
                   and len(line.split()) >= 12 and line.split()[9] in ('8', '9', '10', '11')
                   for line in status.splitlines()):
            raise ValueError('fixed PPA signature missing')
        release = list(paragraphs((directory / 'Release').read_bytes()))
    if len(release) != 1:
        raise ValueError('invalid fixed PPA release')
    release = release[0]
    for field, expected in (('Origin', 'LP-PPA-git-core'), ('Label', 'Git stable releases'),
                            ('Suite', 'noble'), ('Codename', 'noble'), ('Components', 'main')):
        if release.get(field) != expected:
            raise ValueError('wrong fixed PPA release')
    if 'amd64' not in release.get('Architectures', '').split():
        raise ValueError('wrong fixed PPA architecture')
    date, now = parsedate_to_datetime(release['Date']), datetime.now(timezone.utc)
    if date.tzinfo is None or not now - timedelta(days=90) <= date <= now + timedelta(minutes=10):
        raise ValueError('fixed PPA metadata expired')
    if release.get('Valid-Until') and parsedate_to_datetime(release['Valid-Until']) < now:
        raise ValueError('fixed PPA metadata expired')
    entries = [line.split() for line in release.get('SHA256', '').splitlines() if line.strip()]
    matched = [row for row in entries if len(row) == 3 and row[2] == INDEX]
    if len(matched) != 1 or not SHA.fullmatch(matched[0][0]):
        raise ValueError('fixed PPA index hash missing')
    sha, size, _ = matched[0]
    if not size.isdecimal() or not 0 < int(size) <= 1024 * 1024:
        raise ValueError('fixed PPA index exceeds bound')
    compressed = fetch(PPA + 'dists/noble/' + INDEX, int(size))
    if len(compressed) != int(size) or hashlib.sha256(compressed).hexdigest() != sha:
        raise ValueError('fixed PPA index hash differs')
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        metadata = stream.read(4 * 1024 * 1024 + 1)
    if len(metadata) > 4 * 1024 * 1024:
        raise ValueError('fixed PPA decompression exceeds bound')
    choices = {'git': [], 'git-man': []}
    for record in paragraphs(metadata):
        name = record.get('Package')
        if name not in choices:
            continue
        version, architecture = record.get('Version', ''), record.get('Architecture', '')
        if (not VERSION.fullmatch(version) or record.get('Source', name).split()[0] != 'git'
                or architecture != ('amd64' if name == 'git' else 'all')
                or apt_pkg.version_compare(version.split(':')[-1], '2.45.0') < 0
                or not SHA.fullmatch(record.get('SHA256', ''))
                or not record.get('Size', '').isdecimal() or not 0 < int(record['Size']) <= MAX_DEB):
            raise ValueError('invalid fixed PPA package')
        choices[name].append({'version': version, 'sha256': record['SHA256'], 'architecture': architecture,
                              'filename': archive_path(record.get('Filename'), name, architecture),
                              'size': int(record['Size'])})
    common = {item['version'] for item in choices['git']} & {item['version'] for item in choices['git-man']}
    if not common:
        raise ValueError('Git candidate versions differ')
    from functools import cmp_to_key
    version = max(common, key=cmp_to_key(apt_pkg.version_compare))
    result = {}
    for name, items in choices.items():
        selected = [item for item in items if item['version'] == version]
        if len(selected) != 1:
            raise ValueError('duplicate fixed PPA package')
        result[name] = selected[0]
    return result


def official(version, codename, package='git', selection='candidate'):
    def refuse(reason):
        number = getattr(version, 'version', '')
        if not isinstance(number, str) or not VERSION.fullmatch(number):
            number = 'unavailable'
        raise PackageEvidenceRefused(reason, package, selection, codename, number)

    if version is None or not VERSION.fullmatch(version.version):
        refuse('version-unavailable')
    if version.source_name != 'git':
        refuse('source-name')
    # python3-apt also lists the unsigned dpkg status pseudo-origin for an
    # installed version. It is not a download source. Require real trusted
    # Ubuntu archive evidence independently; never accept status-only versions.
    origins = [origin for origin in version.origins if not (
        origin.archive == 'now' and not origin.origin and not origin.label
        and not origin.codename and not origin.site and not origin.trusted)]
    if not origins:
        refuse('origin-missing')
    for origin in origins:
        for reason, valid in (('origin-untrusted', origin.trusted),
                              ('origin-name', origin.origin == 'Ubuntu'),
                              ('origin-label', origin.label == 'Ubuntu'),
                              ('origin-codename', origin.codename == codename)):
            if not valid:
                refuse(reason)
    if not SHA.fullmatch(version.record.get('SHA256', '')):
        refuse('archive-hash')
    # Trusted Ubuntu metadata authorizes bytes, not the configured mirror host.
    filename = archive_path(version.record.get('Filename'), package, version.architecture)
    size = version.record.get('Size', '')
    if not size.isdecimal() or not 0 < int(size) <= MAX_DEB:
        refuse('archive-missing')
    return {'version': version.version, 'sha256': version.record['SHA256'], 'architecture': version.architecture,
            'filename': filename, 'size': int(size)}


def observe():
    import apt
    import apt_pkg
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    codename = release.get('VERSION_CODENAME', '').strip('"')
    if release.get('ID', '').strip('"') != 'ubuntu' or codename != 'noble':
        raise ValueError('only the installed Ubuntu archive is supported')
    if read('/usr/bin/dpkg', '--print-architecture') != 'amd64':
        raise ValueError('unqualified package architecture')
    cache = apt.Cache(memonly=True)
    candidates, packages = ppa_candidates(), {}
    for name in ('git', 'git-man'):
        package = cache[name]
        if not package.is_installed:
            raise ValueError('managed Git packages are not installed')
        candidate = candidates[name]
        if apt_pkg.version_compare(candidate['version'], package.installed.version) <= 0:
            raise ValueError('fixed candidate is not an upgrade')
        rollback = next((version for version in package.versions if version.version == package.installed.version), None)
        # Always retain a verified rollback package before installation. Never
        # automatically roll back an uncertain or failed package operation.
        packages[name] = {'candidate': candidate, 'rollback': official(rollback, codename, name, 'rollback')}
    if packages['git']['candidate']['version'] != packages['git-man']['candidate']['version']:
        raise ValueError('Git candidate versions differ')
    version = packages['git']['candidate']['version'].split(':')[-1]
    supported = apt_pkg.version_compare(version, '2.45.0') >= 0
    config = {}
    for path in sorted(Path('/etc/apt').rglob('*')):
        if path.is_symlink():
            raise ValueError('linked apt configuration is not qualified')
        if path.is_file():
            config[str(path.relative_to('/etc/apt'))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {'os': codename, 'packages': packages, 'apt_config': digest(config),
            'candidate_supports_feature': supported, 'managed_git': managed_git()}


def package_args(snapshot, directory):
    return [str(directory / Path(snapshot['packages'][name]['candidate']['filename']).name)
            for name in ('git', 'git-man')]


def simulate(snapshot, directory):
    result = read('/usr/bin/apt-get', '-s', '--no-download', '--no-remove', '--no-install-recommends', '--only-upgrade',
                  'install', *package_args(snapshot, directory))
    seen = {'Inst': set(), 'Conf': set()}
    for line in result.splitlines():
        if line.startswith(('Remv ', 'Purg ')):
            raise ValueError('package plan removes a package')
        if line.startswith(('Inst ', 'Conf ')):
            parts = line.split()
            if len(parts) < 3 or parts[1] not in ('git', 'git-man'):
                raise ValueError('package plan touches an unrelated package')
            candidate = snapshot['packages'][parts[1]]['candidate']['version']
            if '(' + candidate not in line or not re.search(r'\(' + re.escape(candidate) + r'(?:\s|\))', line):
                raise ValueError('package plan version differs')
            if parts[1] in seen[parts[0]]:
                raise ValueError('duplicate package plan action')
            seen[parts[0]].add(parts[1])
    if any(names != {'git', 'git-man'} for names in seen.values()):
        raise ValueError('package plan omits an approved upgrade')


def download(snapshot, directory, kind):
    directory.mkdir(mode=0o700)
    base = PPA if kind == 'candidate' else 'https://archive.ubuntu.com/ubuntu/'
    for name in ('git', 'git-man'):
        expected = snapshot['packages'][name][kind]
        filename = archive_path(expected['filename'], name, expected['architecture'])
        data = fetch(base + filename, expected['size'], seconds=90)
        if len(data) != expected['size'] or hashlib.sha256(data).hexdigest() != expected['sha256']:
            raise ValueError('downloaded package differs from approval')
        with (directory / Path(filename).name).open('xb') as stream:
            stream.write(data)
    files = list(directory.iterdir())
    if len(files) != 2:
        raise ValueError('unexpected downloaded package set')
    git, seen = None, set()
    for path in files:
        if path.is_symlink() or not path.is_file():
            raise ValueError('download is not a package file')
        fields = read('/usr/bin/dpkg-deb', '-f', str(path), 'Package', 'Version', 'Architecture')
        # dpkg-deb emits Field: value when several fields are requested.
        values = dict(line.split(': ', 1) for line in fields.splitlines())
        name = values.get('Package')
        if name not in ('git', 'git-man') or name in seen:
            raise ValueError('downloaded an unrelated package')
        seen.add(name)
        expected = snapshot['packages'][name][kind]
        if (values.get('Version') != expected['version'] or values.get('Architecture') != expected['architecture']
                or hashlib.sha256(path.read_bytes()).hexdigest() != expected['sha256']):
            raise ValueError('downloaded package differs from approval')
        if name == 'git':
            git = path
    if git is None or seen != {'git', 'git-man'}:
        raise ValueError('Git package missing')
    return git


def transaction_guard(snapshot, directory):
    """A self-contained stock apt v3 hook; the SSH worker has no script path."""
    expected = {}
    for name, archive in zip(('git', 'git-man'), package_args(snapshot, directory)):
        package = snapshot['packages'][name]
        expected[name] = {'old': package['rollback']['version'],
                          'new': package['candidate']['version'],
                          'architecture': package['candidate']['architecture'],
                          'archive': archive, 'sha256': package['candidate']['sha256']}
    return 'EXPECTED = ' + repr(expected) + chr(10) + TRANSACTION_GUARD


# apt 2.8's Go expands pending configure/removal calls before this hook.
# v3 includes architecture, unlike v2. A missing/older protocol fails closed.
# No pending sweep is permitted: v3 omits package-less trigger/pending items.
# --no-triggers on EVERY dpkg call prevents implicit unrelated trigger scripts.
TRANSACTION_GUARD = r'''
import hashlib, os, sys
from pathlib import Path

def validate():
    if os.environ.get('APT_HOOK_INFO_FD') != '0' or os.environ.get('DPKG_FRONTEND_LOCKED') != 'true':
        raise ValueError()
    data = sys.stdin.buffer.read(1024 * 1024 + 1)
    if len(data) > 1024 * 1024:
        raise ValueError()
    header, actions = data.decode('utf-8').split(chr(10) * 2, 1)
    if header.splitlines()[0] != 'VERSION 3':
        raise ValueError()
    seen = set()
    for line in actions.splitlines():
        fields = line.split()
        if len(fields) != 9:
            raise ValueError()
        name, old, old_arch, old_multi, direction, new, arch, multi, action = fields
        package = EXPECTED[name]
        if (old != package['old'] or new != package['new'] or direction != '<'
                or old_arch != package['architecture'] or arch != package['architecture']
                or old_multi not in ('none', 'no', 'foreign', 'allowed', 'same')
                or multi not in ('none', 'no', 'foreign', 'allowed', 'same')
                or action not in (package['archive'], '**CONFIGURE**')
                or (name, action) in seen):
            raise ValueError()
        seen.add((name, action))
    if seen != {(name, action) for name, package in EXPECTED.items()
                for action in (package['archive'], '**CONFIGURE**')}:
        raise ValueError()
    for package in EXPECTED.values():
        path = Path(package['archive'])
        if (path.is_symlink() or not path.is_file()
                or hashlib.sha256(path.read_bytes()).hexdigest() != package['sha256']):
            raise ValueError()

try:
    validate()
except Exception:
    sys.exit(1)
'''


def install(snapshot, directory):
    # The private hook remains with the one-use operation's recovery material.
    # apt owns its normal frontend/backend locks. Never emulate or disable them.
    # Selection::Remove::Approved=false retains the hook's explicit Configure
    # list; apt's default replaces it with the forbidden --configure --pending.
    hook = directory / 'transaction-guard'
    with hook.open('x') as stream:
        stream.write('#!/usr/bin/python3 -I' + chr(10) + transaction_guard(snapshot, directory))
    hook.chmod(0o700)
    run(['/usr/bin/apt-get', '-y', '--no-download', '--no-remove', '--no-install-recommends', '--only-upgrade',
         '-o', 'Dir::Cache::archives=' + str(directory), '-o', 'Dpkg::Options::=--force-confold',
         '-o', 'Dpkg::Options::=--no-triggers', '-o', 'DPkg::NoTriggers=true',
         '-o', 'DPkg::ConfigurePending=false', '-o', 'DPkg::TriggersPending=false',
         '-o', 'DPkg::Selection::Remove::Approved=false',
         '-o', 'DPkg::Pre-Install-Pkgs::=' + str(hook),
         '-o', 'DPkg::Tools::Options::' + str(hook) + '::Version=3',
         '-o', 'DPkg::Tools::Options::' + str(hook) + '::InfoFD=0',
         'install', *package_args(snapshot, directory)], timeout=600)


def repair(snapshot, operation):
    rollback = ROOT / (operation + '.rollback')
    candidate = ROOT / (operation + '.candidate')
    download(snapshot, rollback, 'rollback')
    git = download(snapshot, candidate, 'candidate')
    extracted = ROOT / (operation + '.extract')
    extracted.mkdir(mode=0o700)
    run(['/usr/bin/dpkg-deb', '-x', str(git), str(extracted)])
    run([str(extracted / 'usr/bin/git'), '--no-lazy-fetch', '--version'])
    # Recheck all choices and wrapper bytes after download, before apt can write.
    if observe() != snapshot:
        raise ValueError('package, configuration or wrapper choices changed')
    simulate(snapshot, candidate)
    (candidate / 'partial').mkdir(mode=0o700)
    install(snapshot, candidate)
    for name in ('git', 'git-man'):
        installed = read('/usr/bin/dpkg-query', '-W', '-f=${Version}', name)
        if installed != snapshot['packages'][name]['candidate']['version']:
            raise ValueError('installed package version differs from approval')
    if not managed_git()['supports']:
        raise ValueError('normal managed Git wrapper still rejects --no-lazy-fetch')
    return {'state': 'repaired', 'managed_git_pass': True, 'rollback_retained': True}


# Only static labels can leave a refused read-only check. Never serialize
# exception text, command output, local paths or authentication diagnostics.
CHECK_FAILURES = {
    "wrong pinned instance": "target-identity",
    "unexpected managed account": "managed-account",
    "managed service process unavailable": "managed-service",
    "managed service environment exceeds bound": "service-environment",
    "managed service PATH unavailable": "service-path",
    "invalid managed Git observation": "managed-git-observation",
    "package version unavailable": "package-version",
    "package is not from the configured official Ubuntu archive": "package-origin",
    "package archive URI is not official": "package-origin",
    "official package SHA256 unavailable": "package-hash",
    "only the installed Ubuntu archive is supported": "host-os",
    "unqualified package architecture": "host-architecture",
    "managed Git packages are not installed": "installed-packages",
    "Git candidate versions differ": "candidate-versions",
    "linked apt configuration is not qualified": "apt-configuration",
    "fixed command failed": "host-command",
}
CHECK_FAILURE_REASONS = frozenset(CHECK_FAILURES.values()) | {
    "apt-module", "required-host-file", "host-timeout", "unclassified",
}


def check_failure(error):
    if package_evidence(error) is not None:
        return 'package-origin'
    if type(error) is ValueError:
        return CHECK_FAILURES.get(str(error), "unclassified")
    if type(error) is ModuleNotFoundError and error.name in ("apt", "apt_pkg"):
        return "apt-module"
    if type(error) is FileNotFoundError:
        return "required-host-file"
    if type(error) is subprocess.TimeoutExpired:
        return "host-timeout"
    return "unclassified"


# Separate from the repair collector: bound both pipes during collection.
# No raw output is written to disk or returned in a diagnostic receipt.
def diagnostic_run(argv, *, pass_fds=(), limit=1024 * 1024, timeout=15):
    with subprocess.Popen(argv, env=ENV, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          pass_fds=pass_fds) as child:
        output, total = bytearray(), 0
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                selector.register(child.stderr, selectors.EVENT_READ)
                deadline = time.monotonic() + timeout
                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise ValueError('diagnostic command bound')
                    for key, _ in selector.select(remaining):
                        block = os.read(key.fd, min(65536, limit + 1 - total))
                        total += len(block)
                        if total > limit:
                            raise ValueError('diagnostic command bound')
                        if key.fileobj is child.stdout:
                            output.extend(block)
                        if not block:
                            selector.unregister(key.fileobj)
                code = child.wait(timeout=max(0.001, deadline - time.monotonic()))
                return code, output.decode('utf-8')
        except BaseException:
            child.kill()
            child.wait()
            raise


@contextlib.contextmanager
def diagnostic_file(path, limit):
    trusted_directory(path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_gid != 0
                or st.st_mode & 0o022 or st.st_nlink != 1 or not 0 < st.st_size <= limit):
            raise ValueError('unsafe diagnostic file')
        yield fd, st.st_size
    finally:
        os.close(fd)


def diagnostic_json(path):
    with diagnostic_file(path, 16384) as (fd, size):
        data = os.read(fd, size + 1)
        if len(data) != size:
            raise ValueError('changed diagnostic file')
        return json.loads(data)


DIAGNOSTIC_PACKAGES = ('git', 'git-man', 'libcurl3t64-gnutls')
ARTIFACT_LABELS = ('missing', 'unsafe-or-different', 'hash-verified', 'control-verified')
PACKAGE_STATES = ('not-installed', 'config-files', 'half-installed', 'unpacked',
                  'half-configured', 'triggers-awaited', 'triggers-pending', 'installed')


def diagnostic_valid(value, operation):
    if (not isinstance(value, dict) or set(value) != {'operation', 'intent', 'result', 'artifacts',
            'extracted', 'installed', 'unrelated_pending', 'curl_requirement', 'curl_relation', 'simulation'}
            or value['operation'] != operation
            or value['intent'] not in ('matched', 'unavailable')
            or value['result'] not in ('failed-or-uncertain', 'repaired', 'unavailable')
            or value['extracted'] not in ('present', 'missing', 'unsafe')
            or value['simulation'] != 'not-run'
            or value['curl_relation'] not in ('satisfied', 'below-required', 'not-installed', 'unavailable')
            or not isinstance(value['curl_requirement'], str)
            or not (value['curl_requirement'] == 'unavailable' or VERSION.fullmatch(value['curl_requirement']))):
        raise ValueError('invalid Git diagnostic receipt')
    artifacts, installed, counts = value['artifacts'], value['installed'], value['unrelated_pending']
    if (not isinstance(artifacts, dict) or set(artifacts) != {'candidate', 'rollback'}
            or not isinstance(installed, dict) or set(installed) != set(DIAGNOSTIC_PACKAGES)
            or not isinstance(counts, dict) or set(counts) != {'configure', 'triggers'}
            or any(type(n) is not int or not 0 <= n <= 100000 for n in counts.values())):
        raise ValueError('invalid Git diagnostic receipt')
    for records in artifacts.values():
        if (not isinstance(records, dict) or set(records) != {'git', 'git-man'}
                or any(label not in ARTIFACT_LABELS for label in records.values())):
            raise ValueError('invalid Git diagnostic receipt')
    for record in installed.values():
        if (not isinstance(record, dict) or set(record) != {'version', 'status', 'hold'}
                or record['status'] not in (*PACKAGE_STATES, 'unavailable')
                or type(record['hold']) is not bool or not isinstance(record['version'], str)
                or not (record['version'] == 'unavailable' or VERSION.fullmatch(record['version']))):
            raise ValueError('invalid Git diagnostic receipt')


def diagnostic_installed():
    code, output = diagnostic_run(['/usr/bin/dpkg-query', '-W',
        '-f=${binary:Package}\t${Version}\t${Status}\n'], limit=4 * 1024 * 1024)
    if code:
        raise ValueError('diagnostic package query')
    installed = {name: {'version': 'unavailable', 'status': 'not-installed', 'hold': False}
                 for name in DIAGNOSTIC_PACKAGES}
    counts, seen = {'configure': 0, 'triggers': 0}, set()
    for line in output.splitlines():
        name, version, status = line.split('\t')
        selection, error, state = status.split()
        if (selection not in ('unknown', 'install', 'hold', 'deinstall', 'purge')
                or error not in ('ok', 'reinstreq') or state not in PACKAGE_STATES):
            raise ValueError('invalid diagnostic package status')
        fixed = name.split(':')[0]
        if fixed in installed:
            if fixed in seen or (version and not VERSION.fullmatch(version)):
                raise ValueError('invalid diagnostic package version')
            seen.add(fixed)
            installed[fixed] = {'version': version or 'unavailable', 'status': state, 'hold': selection == 'hold'}
        elif state in ('half-installed', 'unpacked', 'half-configured') or error == 'reinstreq':
            counts['configure'] += 1
        elif state in ('triggers-awaited', 'triggers-pending'):
            counts['triggers'] += 1
    return installed, counts


def diagnose(snapshot, operation):
    # Only the controller's original hash-bound plan supplies archive metadata.
    if not isinstance(operation, str) or not SHA.fullmatch(operation):
        raise ValueError('invalid diagnostic operation')
    value = {'operation': operation, 'intent': 'unavailable', 'result': 'unavailable',
             'artifacts': {kind: {name: 'missing' for name in ('git', 'git-man')}
                           for kind in ('candidate', 'rollback')},
             'extracted': 'missing', 'installed': {}, 'unrelated_pending': {},
             'curl_requirement': 'unavailable', 'curl_relation': 'unavailable', 'simulation': 'not-run'}
    value['installed'], value['unrelated_pending'] = diagnostic_installed()
    try:
        intent = {'operation': operation, 'state': 'consumed'}
        if (diagnostic_json(ROOT / 'action.intent') != intent
                or diagnostic_json(ROOT / (operation + '.intent')) != intent):
            raise ValueError('diagnostic operation mismatch')
        value['intent'] = 'matched'
    except (OSError, ValueError):
        return value
    try:
        terminal = diagnostic_json(ROOT / (operation + '.result'))
        if terminal == {'state': 'failed-or-uncertain', 'replay': 'blocked'}:
            value['result'] = 'failed-or-uncertain'
        elif terminal == {'state': 'repaired', 'managed_git_pass': True, 'rollback_retained': True}:
            value['result'] = 'repaired'
    except (OSError, ValueError):
        pass
    try:
        trusted_directory(ROOT / (operation + '.extract'))
        value['extracted'] = 'present'
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        value['extracted'] = 'unsafe'
    # Keep descriptors open through control inspection; four 32 MiB
    # files maximum. Never execute anything from an archive or extraction.
    with contextlib.ExitStack() as stack:
        for kind in ('rollback', 'candidate'):
            directory = ROOT / (operation + '.' + kind)
            for name in ('git', 'git-man'):
                expected = snapshot['packages'][name][kind]
                filename = archive_path(expected['filename'], name, expected['architecture'])
                path = directory / Path(filename).name
                try:
                    fd, size = stack.enter_context(diagnostic_file(path, MAX_DEB))
                    value['artifacts'][kind][name] = 'unsafe-or-different'
                    if size != expected['size']:
                        continue
                    hashed, remaining = hashlib.sha256(), size
                    while remaining:
                        block = os.read(fd, min(65536, remaining))
                        if not block:
                            raise ValueError('short diagnostic archive')
                        hashed.update(block)
                        remaining -= len(block)
                    if os.read(fd, 1) or hashed.hexdigest() != expected['sha256']:
                        continue
                    value['artifacts'][kind][name] = 'hash-verified'
                    archive = '/proc/self/fd/' + str(fd)
                    code, output = diagnostic_run(['/usr/bin/dpkg-deb', '-f', archive,
                        'Package', 'Version', 'Architecture', 'Depends'], pass_fds=(fd,), limit=16384)
                    fields = dict(line.split(': ', 1) for line in output.splitlines())
                    if (code or fields.get('Package') != name or fields.get('Version') != expected['version']
                            or fields.get('Architecture') != expected['architecture']):
                        continue
                    value['artifacts'][kind][name] = 'control-verified'
                    if kind == 'candidate':
                        if name == 'git':
                            requirements = [part.strip() for part in fields.get('Depends', '').split(',')
                                            if 'libcurl3t64-gnutls' in part]
                            match = re.fullmatch(r'libcurl3t64-gnutls \(>= ([0-9][A-Za-z0-9.+:~_-]{0,99})\)',
                                                 requirements[0]) if len(requirements) == 1 else None
                            if match:
                                value['curl_requirement'] = match[1]
                except FileNotFoundError:
                    pass
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    value['artifacts'][kind][name] = 'unsafe-or-different'
        requirement = value['curl_requirement']
        installed = value['installed']['libcurl3t64-gnutls']
        if requirement != 'unavailable':
            if installed['status'] != 'installed':
                value['curl_relation'] = 'not-installed'
            elif installed['version'] != 'unavailable':
                import apt_pkg
                apt_pkg.init_system()
                value['curl_relation'] = ('satisfied' if apt_pkg.version_compare(installed['version'], requirement) >= 0
                                          else 'below-required')
    diagnostic_valid(value, operation)
    return value


def main(mode, server, expected=None, operation=None, diagnostic=None):
    instance(server)
    if mode == 'check':
        # No package/config writes, lock creation, apt update or installation.
        # Only signed network metadata and automatically removed private scratch.
        if diagnostic is not None:
            if (expected is not None or operation is not None or not isinstance(diagnostic, dict)
                    or set(diagnostic) != {'snapshot', 'operation'}):
                raise ValueError('invalid diagnostic request')
            evidence = diagnose(diagnostic['snapshot'], diagnostic['operation'])
            try:
                snapshot = observe()
            except Exception as error:
                # Retained evidence does not depend on current metadata. Never
                # return raw errors or a stale/current plan on this path.
                return {'diagnostic': evidence, 'observation_failure': check_failure(error)}
            return {'snapshot': snapshot, 'diagnostic': evidence}
        return observe()
    if diagnostic is not None:
        raise ValueError('diagnostics are read-only')
    if mode != 'repair' or expected is None or not isinstance(operation, str) or not SHA.fullmatch(operation):
        raise ValueError('invalid fixed action')
    if not expected['candidate_supports_feature'] or expected['managed_git']['supports']:
        raise ValueError('no supported repair is required')
    ROOT.mkdir(mode=0o700, exist_ok=True)
    trusted_directory(ROOT)
    guard = os.open(ROOT / 'lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if observe() != expected:
            raise ValueError('approved package choices changed')
        write_once(ROOT / 'action.intent', {'operation': operation, 'state': 'consumed'})
        write_once(ROOT / (operation + '.intent'), {'operation': operation, 'state': 'consumed'})
        try:
            result = repair(expected, operation)
        except BaseException:
            write_once(ROOT / (operation + '.result'), {'state': 'failed-or-uncertain', 'replay': 'blocked'})
            raise
        write_once(ROOT / (operation + '.result'), result)
        return result
    finally:
        os.close(guard)
