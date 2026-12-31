"""Private runtime data only. Never include a snapshot in a build or workflow."""
from dataclasses import dataclass
import hashlib
import re
import runpy

from console_route import ROOT, Refused, canonical, digest, require

# Only the installed engine interprets inventory, never the payload.
FORMS = runpy.run_path(str(ROOT / "scripts/customers/forms.py"))
REQUIRED = {"README.md", "support-ssh.json", "deny-terms.txt"}


def _oid(kind, raw):
    # Reproduce the repository's Git object identifiers.
    return hashlib.sha1(kind + b" " + str(len(raw)).encode() + b"\0" + raw).digest()


@dataclass(frozen=True)
class Snapshot:
    """The authenticated private reader independently supplies commit and tree."""
    commit: str
    tree: str

    def __post_init__(self):
        require(all(type(x) is str and re.fullmatch("[0-9a-f]{40}", x)
                    and x != "0" * 40 for x in (self.commit, self.tree)), "invalid inventory pin")

    def stage(self, folder, records):
        require(type(records) is dict and REQUIRED < records.keys()
                and all(type(k) is str and type(v) is bytes for k, v in records.items()),
                "incomplete inventory")
        records = records.copy()
        entries = bytearray()
        for name, raw in sorted(records.items()):
            if name not in REQUIRED:
                require(re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}\.yaml", name), "invalid inventory entry")
                try:
                    text = raw.decode()
                    FORMS["check"](text)
                    require(FORMS["parse"](text)["id"] + ".yaml" == name, "wrong record")
                except (ValueError, KeyError, TypeError, RecursionError):
                    raise Refused("invalid inventory record") from None
            entries.extend(b"100644 " + name.encode() + b"\0" + _oid(b"blob", raw))
        require(_oid(b"tree", bytes(entries)).hex() == self.tree, "inventory tree changed")
        folder.mkdir(mode=0o700)
        manifest = {}
        for name, raw in records.items():
            if name in REQUIRED:  # The Console only consumes YAML.
                continue
            path = folder / name
            with path.open("xb") as out:
                out.write(raw)
            path.chmod(0o400)
            manifest["customers/" + name] = digest(raw)
        return manifest

    def configuration(self, installed):
        return digest(canonical(["console-inventory-v1", installed, self.commit, self.tree]))
