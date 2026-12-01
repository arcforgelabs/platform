#!/usr/bin/env python3
"""Emit a self-contained ClawHub/native OpenClaw package; never copy a whole repo."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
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

def _leak_guard():
    # Trusted repository tooling only: no plugin/npm code runs with the key.
    spec = importlib.util.spec_from_file_location(
        'fergus_release_leak_guard',
        ROOT.parents[1] / 'scripts' / 'leak-guard' / 'leak-guard.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their owning module.
    spec.loader.exec_module(module)
    return module

def validate(root, deny=None):
    deny = deny or _deny_matcher()
    for path in root.rglob('*'):
        rel = path.relative_to(root)
        if path.is_symlink():
            raise ValueError('Symlink forbidden; path withheld')
        if any(p in {'sub-accounts', 'private-profiles', '.git', 'node_modules'} for p in rel.parts):
            raise ValueError('Private/development path forbidden; path withheld')
        if path.is_file():
            if path.name.lower() in {'account.md', '.env', 'config.local.json'}:
                raise ValueError('Account/config payload forbidden; path withheld')
    guard = _leak_guard()
    class PayloadScanner(guard.Scanner):
        def blob(self, where, data, depth=0):
            # The shared scanner calls this boundary for decompressed members too.
            if len(data) <= guard.MAX_FILE_BYTES and deny.hit(
                    data.decode('utf-8', errors='replace')):
                raise ValueError('Denied name in payload')
            return super().blob(where, data, depth)

    scanner = PayloadScanner(guard.load_rules(), guard.Names(deny))
    try:
        scanner.path(root, 'payload')
    except Exception:
        # Refusals/read errors can contain an unsafe path or archive member.
        raise ValueError('Payload leak check could not complete; details withheld') from None
    if scanner.findings:
        # Never report findings: even their locations can contain private names.
        raise ValueError('Unsafe or unchecked payload; paths and content withheld')

def stage(output):
    if output.exists():
        raise ValueError('Output must be new; never overwrite a checkout or private profile')
    dirty = subprocess.check_output(
        ['git', 'status', '--porcelain', '--untracked-files=all', '--', '.'],
        cwd=ROOT, text=True).strip()
    if dirty:
        raise ValueError('Commit package source and generated build changes before staging')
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
        'sourcePath': 'extensions/fergus',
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
