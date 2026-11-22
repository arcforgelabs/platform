#!/usr/bin/env python3
"""Reconstitute the fixed offline reader from reviewed files, without a source .git."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

FULL = Path(__file__).resolve().parent.parent
LAYOUT = Path('docs/deploy-drafts/gateway-1634/full')
WITNESS = FULL / 'audit/source-witness.json'
# Only the reader entry and its local imports. In particular, no online intake,
# producer entry, arbitrary files from the checkout, .git/config or alternates.
READER = ('audit/hosted_verify.py', 'audit/job.py', 'audit/verify.py', 'audit/signed.py',
          'audit/closure.py', 'audit/controls.py', 'audit/control_schema.py', 'audit/original.py', 'audit/slotcheck.py', 'audit/incoming.py', 'deps/inputs.py', 'stage/image.py', 'stage/keyrings.py', 'stage/safeio.py')
PRE = 'aba85749b4943efe44e22c89d4331be5f578fefd'
TARGET = 'd7a53f63c0195b6c3664eefe75a95d10f0317705'
CANDIDATE = '8eb82f0fc924db040ef45c303c9ad2c05cb044ca'
PINS = ('versions.yaml', 'scripts/install-ansible')
TASKS = tuple('ansible/roles/gateway-runner/tasks/' + p for p in ('main.yml', 'operators.yml'))
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'HOME': '/nonexistent', 'GIT_CONFIG_NOSYSTEM': '1',
       'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_ALLOW_PROTOCOL': '', 'GIT_NO_LAZY_FETCH': '1',
       'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_TERMINAL_PROMPT': '0'}


def git(repo, *args, data=b''):
    return subprocess.check_output(['git', '--git-dir=.git', *args], cwd=repo, env=ENV, input=data)


def records(repo):
    """Walk only the ten named commit:path proofs. Do not walk history or siblings."""
    specs = {}
    for rev in (PRE, TARGET, CANDIDATE):
        specs[rev] = 'commit'
        specs[rev + '^{tree}'] = 'tree'
        for name in PINS + (() if rev == TARGET else TASKS):
            path = Path(name)
            for parent in path.parents:
                if parent != Path('.'):
                    specs[f'{rev}:{parent}'] = 'tree'
            specs[f'{rev}:{name}'] = 'blob'
    objects = {}
    for spec, kind in specs.items():
        oid = git(repo, 'rev-parse', '--verify', spec).decode().strip()
        if oid not in objects:
            if git(repo, 'cat-file', '-t', oid).strip() != kind.encode():
                raise ValueError(f'wrong object type for {spec}')
            # cat-file -p prints a tree as canonical ls-tree records, including
            # sibling names/modes/hashes, NOT their bytes. Other bodies are exact UTF-8.
            body = git(repo, 'cat-file', '-p', oid).decode().split('\n')
            objects[oid] = {'type': kind, 'lines': body}
    return objects


def encode(objects):
    return (json.dumps(objects, indent=2, sort_keys=True) + '\n').encode()


def read_regular(path):
    if not stat.S_ISREG(path.lstat().st_mode) or path.resolve() != path:
        raise ValueError(f'not a regular, symlink-free source: {path}')
    return path.read_bytes()


def prepare(root):
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or any(root.iterdir()):
        raise ValueError('prepare requires an existing empty directory owned by the caller')
    git(root, 'init', '--quiet', '--template=', '--initial-branch=unused', '--object-format=sha1')
    raw = read_regular(WITNESS)
    for oid, record in json.loads(raw).items():
        kind = record['type']
        if not re.fullmatch('[a-f0-9]{40}', oid) or kind not in ('tree', 'commit', 'blob'):
            raise ValueError('invalid witness object')
        body = '\n'.join(record['lines']).encode()
        cmd = ('mktree', '--missing') if kind == 'tree' else ('hash-object', '-w', '-t', kind, '--stdin')
        if git(root, *cmd, data=body).strip() != oid.encode():
            raise ValueError(f'object hash mismatch: {oid}')
    # Reject missing, unrelated, duplicate, or noncanonical records. This
    # reads back from the fresh repository, never from the original checkout.
    if encode(records(root)) != raw:
        raise ValueError('witness differs from canonical path proof')
    for name in READER:
        target = root / LAYOUT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read_regular(FULL / name))
    # A private host parent and read-only bind at /src are caller requirements.
    # A different UID in the reader must be able to traverse and read even if
    # the preparing host process inherited umask 077.
    for path in root.rglob('*'):
        path.chmod(0o755 if path.is_dir() else 0o644)
    root.chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('prepare').add_argument('reader_source', type=Path)
    sub.add_parser('export', help='emit reproducible witness from held local Git objects').add_argument('repo', type=Path)
    args = parser.parse_args()
    if args.action == 'export':
        sys.stdout.buffer.write(encode(records(args.repo)))
    else:
        prepare(args.reader_source)


if __name__ == '__main__':
    try:
        main()
    except (OSError, KeyError, ValueError, TypeError, subprocess.SubprocessError) as e:
        sys.exit(str(e))
