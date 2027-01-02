"""Fingerprint the complete normalized Auto Review package without following links."""

import hashlib
import json
from pathlib import Path
import stat
import sys


def fingerprint(root, uid, gid):
    digest = hashlib.sha256()

    def visit(path, name):
        info = path.lstat()
        mode = stat.S_IMODE(info.st_mode)
        if (info.st_uid, info.st_gid) != (uid, gid):
            raise ValueError(f"Unexpected ownership: {path}")
        if stat.S_ISDIR(info.st_mode) and mode == 0o755:
            content = None
        elif stat.S_ISREG(info.st_mode) and mode in (0o644, 0o755) and info.st_nlink == 1:
            content = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            raise ValueError(f"Unexpected type, mode or link count: {path}")
        digest.update(json.dumps([name, mode, content], ensure_ascii=True).encode() + b"\n")
        if content is None:
            for child in sorted(path.iterdir()):
                visit(child, f"{name}/{child.name}")

    visit(root, ".")
    return digest.hexdigest()


if __name__ == "__main__":
    try:
        print(fingerprint(Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
