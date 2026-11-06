"""Installer early-command: no writable storage except the approved root disk.

Embedded by make-autoinstall. Run only in the installer, before storage actions.
Read-only optical/USB media is permitted; ordinary writable USB disks are not.
"""
import json
from pathlib import Path
import subprocess
import sys

import yaml

serial = sys.argv[1]
probe = subprocess.run(["lsblk", "--json", "--nodeps", "--output", "TYPE,RO,SERIAL,PATH"],
                       check=True, capture_output=True, text=True)
devices = json.loads(probe.stdout)["blockdevices"]
roots = [d for d in devices if d.get("type") == "disk" and d.get("serial") == serial]
if len(roots) != 1 or roots[0].get("ro") not in (False, 0):
    raise SystemExit("Recovery blocked: expected exactly one writable Linux root disk by serial.")
for disk in devices:
    if disk is roots[0]:
        continue
    if disk.get("ro") not in (True, 1):
        raise SystemExit("Recovery blocked: disconnect all other writable storage, including USB data disks. "
                         "Use read-only installer/CIDATA media; preserve Windows, its EFI and shared data.")

# Subiquity matches udev ID_SERIAL, not lsblk SERIAL (ID_SERIAL_SHORT).
# Resolve the exact physical identity, never guess a vendor prefix or use a
# path/glob as the installer selector. Subiquity re-reads /autoinstall.yaml
# after early-commands, which is its maintained configuration mechanism.
properties = subprocess.run(["udevadm", "info", "--query=property",
                             "--name", roots[0]["path"]],
                            check=True, capture_output=True, text=True)
udev = dict(line.split("=", 1) for line in properties.stdout.splitlines() if "=" in line)
installer_serial = udev.get("ID_SERIAL", "")
if (udev.get("ID_SERIAL_SHORT") != serial or not installer_serial
        or any(c in installer_serial for c in "*?[]")):
    raise SystemExit("Recovery blocked: exact udev serial identity could not be verified.")
config = Path(sys.argv[2])
document = yaml.safe_load(config.read_text())
# NoCloud extraction supplies an unwrapped mapping; direct input can retain the wrapper.
autoinstall = document.get("autoinstall", document)
autoinstall["storage"]["layout"]["match"] = {"serial": installer_serial}
prefix = "#cloud-config\n" if "autoinstall" in document else ""
config.write_text(prefix + yaml.safe_dump(document, sort_keys=False))
