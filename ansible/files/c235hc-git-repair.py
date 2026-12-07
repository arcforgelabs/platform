"""Fixed host worker. The installed gateway owner supplies only reviewed constants.

No CLI, stdin request, new repository, shell, apt update or automatic rollback.
The check reads the stock python3-apt cache; missing evidence is a refusal.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import subprocess
import urllib.parse

ROOT = Path('/var/lib/platform-fixed-git-repair')
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/root', 'LANG': 'C',
       'DEBIAN_FRONTEND': 'noninteractive', 'NEEDRESTART_MODE': 'l'}
SHA = re.compile(r'[0-9a-f]{64}')
VERSION = re.compile(r'[0-9][A-Za-z0-9.+:~_-]{0,99}')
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
    for uri in version.uris:
        host = urllib.parse.urlsplit(uri)
        if host.scheme not in ('https', 'http') or host.username or host.password or host.port:
            refuse('archive-uri')
        if not (host.hostname in ('archive.ubuntu.com', 'security.ubuntu.com', 'ports.ubuntu.com',
                                          'mirrors.linode.com', 'mirrors.vultr.com')
                        or (host.hostname or '').endswith('.archive.ubuntu.com')):
            refuse('archive-host')
    if not version.uris:
        refuse('archive-missing')
    if not SHA.fullmatch(version.record.get('SHA256', '')):
        refuse('archive-hash')
    return {'version': version.version, 'sha256': version.record['SHA256'], 'architecture': version.architecture}


def observe():
    import apt
    import apt_pkg
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    codename = release.get('VERSION_CODENAME', '').strip('"')
    if release.get('ID', '').strip('"') != 'ubuntu' or not re.fullmatch(r'[a-z]+', codename):
        raise ValueError('only the installed Ubuntu archive is supported')
    if read('/usr/bin/dpkg', '--print-architecture') != 'amd64':
        raise ValueError('unqualified package architecture')
    cache = apt.Cache(memonly=True)
    packages = {}
    for name in ('git', 'git-man'):
        package = cache[name]
        if not package.is_installed or package.candidate is None:
            raise ValueError('managed Git packages are not installed')
        candidate = official(package.candidate, codename, name, 'candidate')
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


def package_args(snapshot):
    return [name + '=' + snapshot['packages'][name]['candidate']['version'] for name in ('git', 'git-man')]


def simulate(snapshot):
    result = read('/usr/bin/apt-get', '-s', '--no-remove', '--no-install-recommends', '--only-upgrade',
                  'install', *package_args(snapshot))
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


def download(snapshot, directory, kind):
    directory.mkdir(mode=0o700)
    args = [name + '=' + snapshot['packages'][name][kind]['version'] for name in ('git', 'git-man')]
    run(['/usr/bin/apt-get', '-o', 'APT::Get::AllowUnauthenticated=false', 'download', *args],
        cwd=directory, timeout=300)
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


def repair(snapshot, operation):
    simulate(snapshot)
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
    simulate(snapshot)
    (candidate / 'partial').mkdir(mode=0o700)
    run(['/usr/bin/apt-get', '-y', '--no-download', '--no-remove', '--no-install-recommends', '--only-upgrade',
         '-o', 'Dir::Cache::archives=' + str(candidate), '-o', 'Dpkg::Options::=--force-confold',
         'install', *package_args(snapshot)], timeout=600)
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


def main(mode, server, expected=None, operation=None):
    instance(server)
    if mode == 'check':
        # No mkdir, lock creation, download, apt update or installation on this path.
        return observe()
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
