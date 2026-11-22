#!/usr/bin/python
"""Recognize CPython runtime artifacts on the active shelf, read-only."""
from importlib.util import MAGIC_NUMBER, cache_from_source
import marshal
from pathlib import Path
import stat
import struct

from ansible.module_utils.basic import AnsibleModule


# Sources imported by #1607's SourceFileLoaders. Most have no .py suffix:
# cache_from_source, not a guessed filename pattern, owns the actual spelling.
IMPORTS = {
    'sbin': ('platform-role-self', 'platform-customer-gateway', 'place-key', 'mint-token'),
    'libexec/platform-runner': ('platform-github-token', 'platform-plan-source', 'platform-box-users-sync',
                                'platform-order-runner', 'platform-clawrouter', 'staff-login.py'),
}


def verified_paths(shelf):
    paths = []
    for sub, tools in IMPORTS.items():
        directory = shelf / sub / '__pycache__'
        try:
            info = directory.lstat()
        except FileNotFoundError:
            continue
        if (info.st_uid, info.st_gid) != (0, 0) or info.st_mode not in (stat.S_IFDIR | 0o700, stat.S_IFDIR | 0o755):
            raise ValueError(f'Unexpected runtime cache directory: {directory}')
        paths.append(str(directory))
        sources = {Path(cache_from_source(str(shelf / sub / tool), optimization='')): shelf / sub / tool for tool in tools}
        for path in directory.iterdir():
            source = sources.get(path)
            info = path.lstat()
            if source is None or not stat.S_ISREG(info.st_mode) or (info.st_uid, info.st_gid, info.st_nlink) != (0, 0, 1):
                raise ValueError(f'Unexpected runtime cache entry: {path}')
            # Source bytes and installed modes have already passed the shelf
            # check. A pyc must not expose more than its source or be executable.
            src = source.stat()
            mode = stat.S_IMODE(info.st_mode)
            if mode not in (0o600, 0o640, 0o644) or mode & ~src.st_mode:
                raise ValueError(f'Unexpected runtime cache mode: {path}')
            # #1607 uses the default, unoptimized timestamp cache. Compile the
            # verified source in memory. Never import or unmarshal cache input.
            code = compile(source.read_bytes(), str(source), 'exec', dont_inherit=True, optimize=0)
            expected = MAGIC_NUMBER + struct.pack('<III', 0, int(src.st_mtime) & 0xffffffff, src.st_size) + marshal.dumps(code)
            with path.open('rb') as stream:
                if stream.read(len(expected) + 1) != expected:
                    raise ValueError(f'Unexpected runtime cache bytes: {path}')
    return paths


def main():
    module = AnsibleModule(argument_spec={'shelf': {'type': 'path', 'required': True}}, supports_check_mode=True)
    try:
        paths = verified_paths(Path(module.params['shelf']))
    except (OSError, ValueError) as error:
        module.fail_json(msg=str(error))
    module.exit_json(changed=False, paths=paths)


if __name__ == '__main__':
    main()
