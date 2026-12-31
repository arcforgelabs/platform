#!/usr/bin/env python3
"""Stage the tracked JavaScript package through the Platform leak checks."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = 'extensions/model-instructions'
PAYLOAD = ('assets/icon.png', 'package.json', 'index.mjs', 'picker.mjs', 'cli-input.mjs', 'openclaw.plugin.json', 'README.md', 'LICENSE')
spec = importlib.util.spec_from_file_location(
    'platform_plugin_stage', ROOT.parent / 'fergus/scripts/stage-release.py')
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
shared.ROOT = ROOT


def stage(output):
    commit = shared._commit()
    hashes = shared._hashes(ROOT, PAYLOAD)
    payload = {}
    for relative in PAYLOAD:
        tracked = subprocess.check_output(
            ['git', 'show', f'{commit}:{SOURCE_PATH}/{relative}'], cwd=ROOT)
        if (ROOT / relative).read_bytes() != tracked:
            raise ValueError('The release file differs from its source commit')
        payload[relative] = tracked

    package = json.loads(payload['package.json'])
    manifest = json.loads(payload['openclaw.plugin.json'])
    if (package['name'] != '@arcforgelabs/model-notes'
            or manifest['id'] != 'model-instructions'
            or package['version'] != manifest['version']
            or package['openclaw']['extensions'] != ['./index.mjs']
            or manifest.get('contracts') != {'conversationAccess': ['read']}):
        raise ValueError('Unexpected package identity or entry point')

    output.mkdir(parents=True)
    for relative, data in payload.items():
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    if shared._hashes(output, PAYLOAD) != hashes:
        raise ValueError('Staged package differs from the tracked source')
    # The private release adds the tile to the pinned Core package allowlist.
    package['files'].append('assets/icon.png')
    (output / 'package.json').write_text(json.dumps(package, indent=2) + '\n')
    (output / 'PROVENANCE.json').write_text(json.dumps({
        'sourceCommit': commit, 'sourcePath': SOURCE_PATH, 'files': shared._hashes(output, PAYLOAD),
    }, indent=2) + '\n')
    shared.validate(output)
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    shared.qualify_key()
    stage(args.output.resolve())
