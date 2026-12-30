"""Read only. Verify a local dir: export against the approved local image."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys


def verify(folder, local_id):
    def check(ok):
        if not ok:
            raise ValueError("Unexpected image")

    def digest(data):
        return "sha256:" + hashlib.sha256(data).hexdigest()

    data = (folder / "manifest.json").read_bytes()
    manifest = json.loads(data)
    check(manifest["schemaVersion"] == 2 and
          manifest["mediaType"] == "application/vnd.docker.distribution.manifest.v2+json")
    check(manifest["config"]["digest"] == local_id)
    check(len(manifest["layers"]) > 0)
    total = len(data)
    for entry in [manifest["config"], *manifest["layers"]]:
        check(re.fullmatch("sha256:[a-f0-9]{64}", entry["digest"]))
        path = folder / entry["digest"][7:]
        check(path.is_file() and not path.is_symlink())
        check(total + path.stat().st_size <= 100_000_000)
        blob = path.read_bytes()
        check(len(blob) == entry["size"] and digest(blob) == entry["digest"])
        total += len(blob)
    config = json.loads((folder / local_id[7:]).read_bytes())
    check(config["architecture"] == "amd64" and config["os"] == "linux")
    unpacked = 0
    for layer, expected in zip(manifest["layers"], config["rootfs"]["diff_ids"], strict=True):
        check(layer["mediaType"] == "application/vnd.docker.image.rootfs.diff.tar.gzip")
        value = hashlib.sha256()
        with gzip.open(folder / layer["digest"][7:]) as stream:
            while chunk := stream.read(1024 * 1024):
                unpacked += len(chunk)
                check(unpacked <= 300_000_000)
                value.update(chunk)
        check("sha256:" + value.hexdigest() == expected)
    return {"manifest": digest(data), "bytes": total}


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]), sys.argv[2])))
