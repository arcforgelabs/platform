"""Attach the workstation's capped inference relay to one reviewed Boat job."""
import argparse
import base64
import hashlib
import importlib.util
import ipaddress
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time

REPO = "arcforgelabs/platform"
WORKFLOW = ".github/workflows/support-lab.yml"
WAIT = "Wait for the trusted Support Lab launcher"
# Boat reverses port roles in reverse mode. Use one port on both sides
# and leave the gateway's 32904 free for its systemd-managed proxy.
TUNNEL_PORT = 32905
spec = importlib.util.spec_from_file_location("inference", Path(__file__).with_name("inference.py"))
inference = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inference)


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def github(path):
    return json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{REPO}/{path}"], stdin=subprocess.DEVNULL, timeout=30))


def verify_run(run, run_id, sha):
    require(run["id"] == run_id and run["run_attempt"] == 1 and
            run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPO and
            run["path"] == WORKFLOW and run["event"] == "workflow_dispatch" and
            run["head_branch"] == "main" and run["head_sha"] == sha and
            run["status"] in ("queued", "in_progress", "requested", "pending"),
            "Expected a new Support Lab dispatch from the reviewed main commit")


def verify_job(job, provider, run_id, sha):
    require(job["run_id"] == run_id and job["run_attempt"] == 1 and
            job["head_sha"] == sha and job["name"] == "lab" and job["labels"] == ["boat-large"] and
            job["status"] == "in_progress" and
            any(s["name"] == WAIT and s["status"] == "in_progress" for s in job["steps"]),
            "Expected the waiting Large job on GitHub")
    require(provider["id"] == str(job["id"]) and provider["runId"] == str(run_id) and
            provider["repo"] == REPO and provider["headSha"] == sha and
            provider["headBranch"] == "main" and provider["state"] == "running" and
            provider["label"] == "boat-large" and provider["machineClass"] == "large" and
            re.fullmatch(r"bx_[a-zA-Z0-9_-]+", provider.get("sandboxId") or ""),
            "Boat did not confirm the same Large job and commit")
    return provider["sandboxId"]


def waiting_job(run_id, sha):
    path = f"actions/runs/{run_id}"
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        verify_run(github(path), run_id, sha)
        jobs = github(path + "/attempts/1/jobs")["jobs"]
        if len(jobs) == 1 and any(s["name"] == WAIT and s["status"] == "in_progress"
                                  for s in jobs[0].get("steps", [])):
            job = jobs[0]
            response = json.loads(subprocess.check_output(
                ["boat", "ci", "job", str(job["id"]), "--json"], stdin=subprocess.DEVNULL, timeout=30))
            return verify_job(job, response["job"], run_id, sha)
        time.sleep(5)
    raise SystemExit("No waiting Boat job appeared within five minutes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", type=int)
    parser.add_argument("sha")
    args = parser.parse_args()
    require(args.run_id > 0 and re.fullmatch("[0-9a-f]{40}", args.sha), "Invalid run or SHA")
    branch = github("branches/main")
    require(branch["protected"] and branch["commit"]["sha"] == args.sha,
            "Use the current protected main commit")
    sandbox = waiting_job(args.run_id, args.sha)
    # Read once, in memory. Neither the key nor the token goes in a command.
    key = sys.stdin.readline().strip()
    require(re.fullmatch(r"sk-[A-Za-z0-9_-]{20,}", key), "Expected the dedicated key on stdin")
    addresses = sorted({r[4][0] for r in socket.getaddrinfo(inference.HOST, 443, socket.AF_INET)})
    require(addresses and all(ipaddress.ip_address(ip).is_global for ip in addresses),
            "Unexpected API destination")
    request = f"/tmp/support-lab-{args.run_id}"
    result = f"/run/support-lab-{args.run_id}"
    source = github(f"contents/scripts/support-lab/boat-host?ref={args.sha}")
    digest = hashlib.sha256(base64.b64decode(source["content"])).hexdigest()
    host = f"sudo -n env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root bash {result}/host"
    ssh = ["boat", "ssh", sandbox]
    # Authenticate a root-owned copy before any privileged checkout code runs.
    subprocess.run(ssh + [f"timeout 90 bash -c 'until test -s {request}/context; do sleep 1; done'"],
                   stdin=subprocess.DEVNULL, timeout=110, check=True)
    claim = (f"sudo -n mkdir -m 755 {result} && "
             f"sudo -n install -m 500 {request}/host {result}/host && "
             f"echo '{digest}  {result}/host' | sudo -n sha256sum -c --quiet - && "
             f"{host} claim {args.run_id} {args.sha}")
    token = subprocess.check_output(ssh + [claim], stdin=subprocess.DEVNULL, timeout=45).strip()
    require(re.fullmatch(rb"[0-9a-f]{64}", token), "The Boat host did not issue a relay token")
    with inference.Relay(key, b"Bearer " + token, addresses, port=TUNNEL_PORT) as relay:
        thread = threading.Thread(target=relay.serve_forever, daemon=True)
        thread.start()
        tunnel = subprocess.Popen(
            ["boat", "forward", sandbox, "--reverse", "--bind", "127.0.0.1",
             "--local", str(TUNNEL_PORT), "--remote", str(TUNNEL_PORT)], stdin=subprocess.DEVNULL)
        try:
            subprocess.run(ssh + [f"{host} run {args.run_id} {args.sha}"],
                           stdin=subprocess.DEVNULL, check=True, timeout=3300)
            require(tunnel.poll() is None and 0 < relay.calls <= inference.MAX_REQUESTS,
                    "No live relay proof")
            subprocess.run(ssh + [f"sudo -n mv {result}/outcome {result}/status"],
                           stdin=subprocess.DEVNULL, check=True, timeout=30)
        finally:
            tunnel.terminate()
            try:
                tunnel.wait(timeout=5)
            except subprocess.TimeoutExpired:
                tunnel.kill()
                tunnel.wait()
            relay.shutdown()


if __name__ == "__main__":
    main()
