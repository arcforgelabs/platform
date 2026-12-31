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
import tempfile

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

def require_clean_source():
    """Only pristine inputs assembled from the committed Core pin may be untracked."""
    repo = ROOT.parents[1]
    relative = ROOT.relative_to(repo)
    importer = 'scripts/platform-core.py'
    dirty = subprocess.check_output(
        ['git', 'status', '--porcelain', '-z', '--untracked-files=all', '--',
         str(relative), importer, 'platform-core.lock'], cwd=repo).split(b'\0')[:-1]
    if any(not row.startswith(b'?? ') for row in dirty):
        raise ValueError('Commit package source, importer and pin changes before staging')
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, '-BI', importer, 'materialize', 'plugins', '--dest', tmp],
                       cwd=repo, check=True)
        pinned = Path(tmp) / relative
        expected = {p.relative_to(tmp) for p in pinned.rglob('*') if p.is_file()}
        if not expected or {Path(row[3:].decode()) for row in dirty} != expected:
            raise ValueError('Expected only the complete Core inputs. Run scripts/platform-core.py materialize plugins')
        for path in expected:
            source = repo / path
            if (source.is_symlink() or any(p.is_symlink() for p in source.parents if p != repo)
                    or not source.is_file() or source.stat().st_mode & 0o111
                    or source.read_bytes() != (Path(tmp) / path).read_bytes()):
                raise ValueError('Deputy inputs differ from the committed Core pin')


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
