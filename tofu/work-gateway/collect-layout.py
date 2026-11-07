#!/usr/bin/env python3
"""Read-only G1 evidence. No layout selection or host/device arguments."""
import datetime
import glob
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def probe(argv, json_output=False):
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=30,
                                env={**os.environ, "LC_ALL": "C"})
    except FileNotFoundError:
        return {"status": "unavailable", "command": argv}
    except OSError as error:
        return {"status": "failed", "command": argv, "error": str(error)}
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "command": argv}
    if result.returncode:
        return {"status": "failed", "command": argv, "exit_code": result.returncode,
                "stderr": result.stderr.strip()}
    output = result.stdout
    if json_output:
        try:
            output = json.loads(output)
        except ValueError:
            return {"status": "invalid_output", "command": argv}
    return {"status": "ok", "command": argv, "output": output}


def collect():
    report = {"schema": 1, "collected_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "layout_decision": "not_selected", "evidence": {}}
    evidence = report["evidence"]
    evidence["block_devices"] = probe([
        "lsblk", "--json", "--bytes", "--paths", "--output",
        "NAME,TYPE,SIZE,LOG-SEC,PHY-SEC,PTTYPE,PARTTYPE,PARTUUID,START,FSTYPE,UUID,WWN,SERIAL,MOUNTPOINTS,FSSIZE,FSAVAIL"
    ], json_output=True)
    evidence["mounts"] = probe([
        "findmnt", "--json", "--bytes", "--real", "--output",
        "TARGET,SOURCE,FSTYPE,OPTIONS,SIZE,USED,AVAIL"
    ], json_output=True)
    evidence["firmware"] = {"status": "ok", "output": "uefi" if Path("/sys/firmware/efi").is_dir() else "bios_or_unavailable"}
    try:
        evidence["mdstat"] = {"status": "ok", "output": Path("/proc/mdstat").read_text()}
    except OSError as error:
        evidence["mdstat"] = {"status": "unavailable", "error": str(error)}
    evidence["stable_links"] = {"status": "ok", "output": {
        link: os.path.realpath(link) for link in sorted(glob.glob("/dev/disk/by-id/*"))
    }}
    devices = {}

    def visit(nodes):
        if not isinstance(nodes, list):
            raise ValueError("blockdevices must be a list")
        for node in nodes:
            name, kind = node["name"], node["type"]
            if not isinstance(name, str) or not re.fullmatch(r"/dev/[A-Za-z0-9_./+-]+", name) or ".." in name:
                raise ValueError("invalid device name")
            if kind == "disk" or kind.startswith("raid") or kind == "md":
                devices[name] = kind
            visit(node.get("children", []))
    block = evidence["block_devices"]
    if block["status"] == "ok":
        try:
            visit(block["output"]["blockdevices"])
            if not devices:
                raise ValueError("no disks or arrays reported")
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            block["status"] = "invalid_output"
            block["error"] = str(error)
            devices.clear()
    for name, kind in sorted(devices.items()):
        # print free includes partition-table usable boundaries, not filesystem free space.
        evidence["partition_table:" + name] = probe([
            "parted", "--machine", "--script", name, "unit", "B", "print", "free"
        ])
        if kind != "disk":
            evidence["md_detail:" + name] = probe(["mdadm", "--detail", "--export", name])
    report["collection_complete"] = all(item["status"] == "ok" for item in evidence.values())
    return report


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("No arguments accepted; run only on the reviewed target.")
    report = collect()
    print(json.dumps(report, indent=2, sort_keys=True))
    sys.exit(0 if report["collection_complete"] else 2)
