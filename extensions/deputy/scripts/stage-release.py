#!/usr/bin/env python3
"""Emit a self-contained ClawHub/native OpenClaw package; never copy a whole repo."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ('package.json', 'openclaw.plugin.json', 'README.md', 'LICENSE',
           'lib', 'skills')

def _deny_matcher():
    """The keyed-hash deny list (scripts/public-guard/denylist.py). No names here."""
    spec = importlib.util.spec_from_file_location(
        'denylist', ROOT.parents[1] / 'scripts' / 'public-guard' / 'denylist.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        return module.Matcher.ready()
    except module.NotReady as exc:
        raise ValueError(f'Deny list not ready, refusing to stage: {exc}') from None

def validate(root, deny=None):
    deny = deny or _deny_matcher()
    for path in root.rglob('*'):
        rel = path.relative_to(root)
        if path.is_symlink():
            raise ValueError(f'Symlink forbidden: {rel}')
        if any(p in {'sub-accounts', 'private-profiles', '.git', 'node_modules'} for p in rel.parts):
            raise ValueError(f'Private/development path forbidden: {rel}')
        if path.is_file():
            if path.name.lower() in {'account.md', '.env', 'config.local.json'}:
                raise ValueError(f'Account/config payload forbidden: {rel}')
            text = path.read_text()
            if deny.hit(text) or re.search(r'BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9_]{30,}', text):
                raise ValueError(f'Client/credential marker in {rel}; content withheld')

SOURCE_FILES = (
    '.gitignore',
    'LICENSE',
    'openclaw.plugin.json',
    'package-lock.json',
    'package.json',
    'scripts/augment-manifest.mjs',
    'skills/deputy/ACCOUNT.template.md',
    'skills/deputy/SKILL.md',
    'src/cli.ts',
    'src/client.ts',
    'src/config.ts',
    'src/index.ts',
    'src/operations.ts',
    'tsconfig.json',
)

# SHA-256 of git ls-tree -rz for the reviewed Platform inputs.
# Refresh only after reviewing the corresponding source and mode changes.
REVIEWED_INPUTS = '7652534761251be766055208811f1c161e912fea473269c42cdf14d6a468500c'


def require_clean_source():
    """Accept only the reviewed tracked inputs. Never fetch during packaging."""
    repo = ROOT.parents[1]
    relative = ROOT.relative_to(repo)
    dirty = subprocess.check_output(
        ['git', 'status', '--porcelain', '-z', '--untracked-files=all', '--', str(relative)], cwd=repo)
    if dirty:
        raise ValueError('Commit package source changes before staging')
    # Match the reviewed tsconfig include and exclusion, including nested
    # directories. Check both Git and disk so ignored files cannot join a build.
    def compiled(name):
        return name.startswith('src/') and name.endswith('.ts') and not name.endswith('.test.ts')

    expected = {name for name in SOURCE_FILES if compiled(name)}
    tracked = subprocess.check_output(
        ['git', 'ls-tree', '-rz', '--name-only', 'HEAD', '--', 'src'], cwd=ROOT)
    names = {name.decode() for name in tracked.split(b'\0') if name}
    sources = list((ROOT / 'src').rglob('*'))
    present = {path.relative_to(ROOT).as_posix() for path in sources if path.is_file()}
    if (any(path.is_symlink() for path in sources)
            or set(filter(compiled, names)) != expected or set(filter(compiled, present)) != expected):
        raise ValueError('Deputy build inputs differ from the reviewed source manifest')
    paths = [(relative / name).as_posix() for name in SOURCE_FILES]
    entries = subprocess.check_output(
        ['git', '--literal-pathspecs', 'ls-tree', '-rz', 'HEAD', '--', *paths], cwd=repo)
    if hashlib.sha256(entries).hexdigest() != REVIEWED_INPUTS:
        raise ValueError('Deputy inputs differ from the reviewed source manifest')
    for entry in entries.rstrip(b'\0').split(b'\0'):
        meta, name = entry.split(b'\t', 1)
        source = repo / name.decode()
        if (source.is_symlink() or any(p.is_symlink() for p in source.parents if p != repo)
                or not source.is_file() or source.stat().st_mode & 0o111
                or source.read_bytes() != subprocess.check_output(
                    ['git', 'cat-file', 'blob', meta.split()[2]], cwd=repo)):
            raise ValueError('Deputy checkout differs from the reviewed source')


def stage(output):
    if output.exists():
        raise ValueError('Output must be new; never overwrite a checkout or private profile')
    require_clean_source()
    output.mkdir(parents=True)
    for relative in PAYLOAD:
        source = ROOT / relative
        # Check before copying: copytree otherwise dereferences source symlinks.
        candidates = [source, *source.rglob('*')] if source.is_dir() else [source]
        if any(p.is_symlink() for p in candidates):
            raise ValueError(f'Symlink source forbidden: {relative}')
        dest = output / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir(): shutil.copytree(source, dest)
        else: shutil.copy2(source, dest)
    validate(output)
    (output / 'lib/cli.js').chmod(0o755)
    package = json.loads((output / 'package.json').read_text())
    # The assembler itself is source-repo tooling, not a runtime dependency.
    package['files'] = ['lib', 'skills', 'openclaw.plugin.json',
                        'README.md', 'LICENSE', 'PROVENANCE.json']
    (output / 'package.json').write_text(json.dumps(package, indent=2) + '\n')
    provenance = {
        'sourceCommit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'sourcePath': 'extensions/deputy',
        'files': {str(p.relative_to(output)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in sorted(output.rglob('*')) if p.is_file()},
    }
    (output / 'PROVENANCE.json').write_text(json.dumps(provenance, indent=2) + '\n')
    print(output)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    stage(args.output.resolve())
