#!/usr/bin/env python3
"""Read-only Tailworm exposure check for one tailnet host (arcforgelabs/security#11).

Run it on prod-forge-gateway as the operator account. It needs no root, no
credentials and no arguments, and it changes nothing:

    ssh prod-forge-gateway python3 -I - < scripts/tailscale/tailworm_host_check.py

It reads only the local tailscaled through the tailscale CLI:
  - tailscale version
  - tailscale debug prefs   (RunSSH: this host runs Tailscale SSH)
  - tailscale serve status  (Serve or Funnel config on this host)
  - tailscale lock status   (tailnet lock on or off)
  - tailscale status        (each peer that advertises a Tailscale SSH host
                             key, which means that peer runs Tailscale SSH)

The peer list shows only the peers this host can see under the policy.

Output: one JSON object on stdout. No key, token or host key value is printed;
host keys are counted only.

Exit codes:
  0  no finding on this host or its visible peers
  1  a finding (Tailscale SSH on, Funnel on, or a peer runs Tailscale SSH)
  2  the tailscale CLI is missing or tailscaled does not answer
"""
from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys

TIMEOUT = 20


def run(args: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(
            ["tailscale", *args],
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, p.stdout if p.returncode == 0 else (p.stderr or p.stdout)


def run_json(args: list[str]):
    code, out = run(args)
    if code != 0:
        return None, out.strip()[:200]
    try:
        return json.loads(out), None
    except json.JSONDecodeError as e:
        return None, f"not JSON: {e}"


def serve_summary(cfg) -> dict:
    """Name the Serve and Funnel entries. Backend targets are left out."""
    if not isinstance(cfg, dict) or not cfg:
        return {"serve": False, "funnel": False, "entries": []}
    funnel = cfg.get("AllowFunnel") or {}
    web = cfg.get("Web") or {}
    tcp = cfg.get("TCP") or {}
    entries = sorted(set(list(web.keys()) + [f"tcp:{p}" for p in tcp.keys()]))
    return {
        "serve": bool(web or tcp),
        "funnel": any(bool(v) for v in funnel.values()) if isinstance(funnel, dict) else bool(funnel),
        "entries": entries,
    }


def main() -> int:
    if shutil.which("tailscale") is None:
        print(json.dumps({"host": socket.gethostname(), "error": "tailscale CLI not found"}))
        return 2

    report: dict = {"host": socket.gethostname(), "findings": [], "unknown": []}

    code, out = run(["version"])
    report["tailscale_version"] = out.splitlines()[0].strip() if code == 0 and out else None

    status, err = run_json(["status", "--json"])
    if status is None:
        report["error"] = f"tailscale status failed: {err}"
        print(json.dumps(report, indent=2))
        return 2

    prefs, err = run_json(["debug", "prefs"])
    if prefs is None:
        report["run_ssh"] = None
        report["unknown"].append(f"debug prefs: {err}")
    else:
        report["run_ssh"] = bool(prefs.get("RunSSH"))
        if report["run_ssh"]:
            report["findings"].append("this host runs Tailscale SSH (RunSSH true)")

    serve, err = run_json(["serve", "status", "--json"])
    if serve is None:
        report["serve"] = None
        report["unknown"].append(f"serve status: {err}")
    else:
        report["serve"] = serve_summary(serve)
        if report["serve"]["funnel"]:
            report["findings"].append("Funnel is on for this host")

    lock, err = run_json(["lock", "status", "--json"])
    if lock is None:
        report["tailnet_lock"] = None
        report["unknown"].append(f"lock status: {err}")
    else:
        report["tailnet_lock"] = bool(lock.get("Enabled"))

    self_node = status.get("Self") or {}
    # getfqdn() can return "localhost" on a host with no FQDN in /etc/hosts;
    # the tailnet name is the one that matches the peer list.
    report["host"] = (self_node.get("DNSName") or "").rstrip(".") or socket.gethostname()
    report["self_advertises_ssh"] = bool(self_node.get("sshHostKeys"))
    if report["self_advertises_ssh"] and not report.get("run_ssh"):
        report["findings"].append("this host advertises a Tailscale SSH host key")

    peers = []
    for peer in (status.get("Peer") or {}).values():
        keys = peer.get("sshHostKeys") or []
        peers.append({
            "name": (peer.get("DNSName") or peer.get("HostName") or "").rstrip("."),
            "os": peer.get("OS"),
            "tags": sorted(peer.get("Tags") or []),
            "online": bool(peer.get("Online")),
            "tailscale_ssh": bool(keys),
            "ssh_host_key_count": len(keys),
        })
    peers.sort(key=lambda p: p["name"])
    report["peers"] = peers
    ssh_peers = [p["name"] for p in peers if p["tailscale_ssh"]]
    report["peers_with_tailscale_ssh"] = ssh_peers
    for name in ssh_peers:
        report["findings"].append(f"peer {name} runs Tailscale SSH")

    print(json.dumps(report, indent=2))
    return 1 if report["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
