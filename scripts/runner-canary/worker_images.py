"""Build-side only. Render immutable worker contexts, never run or upload."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
from typing import NamedTuple

import cloud_images
import cloud_jobs
from install_service import require
from supervised_install import digest
import writer_release


class Reviewed(NamedTuple):
    identity: cloud_jobs.Identity
    qualification: str
    owner: bytes
    github: bytes


# One separate reviewed source change. Only public fingerprints and keys.
# No job UIDs or image digests here. These are generated after publication.
APPROVED = None


def _validated():
    record = APPROVED
    require(type(record) is Reviewed and type(record.identity) is cloud_jobs.Identity)
    trust = record.identity
    require(trust.inventory == cloud_jobs.APPROVED_INVENTORY
            and trust.delegation == writer_release.DELEGATION_SHA256
            and record.qualification == writer_release.ISSUER_QUALIFICATION
            and writer_release.RELEASES == writer_release.VERIFY_LOGINS == ()
            and writer_release.REMOVAL_DATABASE_SHA256 is writer_release.REMOVAL_OBSERVATION_SHA256 is None
            and cloud_jobs.IDENTITY is None)
    hashes = (trust.inventory, trust.network, trust.certificate, trust.delegation, record.qualification)
    keys = (trust.dispatch, trust.observer, record.owner, record.github)
    require(all(type(h) is str and re.fullmatch("[0-9a-f]{64}",h) and h != "0"*64 for h in hashes)
            and len(set(hashes)) == len(hashes)
            and all(type(key) is bytes and len(key) == 32 and any(key) for key in keys)
            and len(set(keys)) == len(keys))
    return record


def _only(path, original, assignment):
    body = path.read_bytes()
    require(body == (cloud_images.ROOT / path.name).read_bytes())
    marker = ("\n"+original+"\n").encode("ascii")
    require(body.count(marker) == 1)
    path.write_bytes(body.replace(marker, ("\n"+assignment+"\n").encode("ascii")))


def render(out, mapping):
    """Only complete sets with a returned manifest are eligible for separate review."""
    record = _validated()
    trust = record.identity
    cloud_images.render(out, mapping, cloud_images.UBUNTU, cloud_images.TAILSCALE,
                        cloud_images.SNAPSHOT, trust.network)
    manifest = {}
    for lane in cloud_jobs.LANES:
        root = out / ("writer-" + lane)
        files = root / "modules"
        require(not any(path.is_symlink() for path in root.rglob("*")))
        require((files/"writer_release.py").read_bytes() == (cloud_images.ROOT/"writer_release.py").read_bytes())
        _only(files/"cloud_jobs.py", "IDENTITY = None", "IDENTITY = Identity(*"+repr(tuple(trust))+")")
        _only(files/"cloud_proof.py", "OWNER_KEY = GITHUB_KEY = None",
              "OWNER_KEY, GITHUB_KEY = "+repr((record.owner, record.github)))
        recipe = root / "Dockerfile"
        body = recipe.read_text(encoding="ascii")
        admission = 'entry["DISPATCH_KEY"] is None or '
        require(body == cloud_images.recipe(lane, cloud_images.UBUNTU, cloud_images.TAILSCALE,
                                            cloud_images.SNAPSHOT, trust.network)
                and body.count(admission) == 1)
        recipe.write_text(body.replace(admission,""),encoding="ascii",newline="\n")
        manifest[lane] = digest({p.relative_to(root).as_posix():sha256(p.read_bytes()).hexdigest()
                                 for p in root.rglob("*") if p.is_file()})
    require(record is _validated() and len(set(manifest.values())) == 5)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mapping", type=Path, required=True)
    args = parser.parse_args()
    print("WORKER_CONTEXTS_SHA256="+digest(render(args.out,args.mapping)))
