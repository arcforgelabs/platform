"""Prove both customer Keycloak connectors using public discovery requests."""

import concurrent.futures
import fcntl
import json
import re
import subprocess
import sys
import threading
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


PRIMARY = "cloudflared.service"
REPLICA = "cloudflared-replica.service"
ISSUER = "https://accounts.arcforge.au/realms/arcforge"
DISCOVERY = ISSUER + "/.well-known/openid-configuration"


def command(*argv):
    return subprocess.run(argv, text=True, capture_output=True, check=True, timeout=55).stdout.strip()


def public_discovery():
    request = Request(f"{DISCOVERY}?connector-check={time.monotonic_ns()}",
                      headers={"Cache-Control": "no-cache"})
    with urlopen(request, timeout=4) as response:
        body = json.load(response)
        return response.status == 200 and isinstance(body, dict) and body.get("issuer") == ISSUER


def primary_ready_url():
    pid = command("/usr/bin/systemctl", "show", "--property=MainPID", "--value", PRIMARY)
    if not pid.isdecimal() or pid == "0":
        raise RuntimeError("Original connector has no running process")
    matches = []
    for line in command("/usr/bin/ss", "-Hltnp").splitlines():
        if not re.search(rf"\bpid={pid}(?:,|\))", line):
            continue
        matches.append(line.split()[3])
    if len(matches) != 1 or not re.fullmatch(r"(?:127\.0\.0\.1|\[::1\]):[1-9][0-9]{0,4}", matches[0]):
        raise RuntimeError("Cannot identify the original connector's local readiness port")
    return f"http://{matches[0]}/ready"


def wait_ready(unit):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            command("/usr/bin/systemctl", "is-active", "--quiet", unit)
            url = primary_ready_url() if unit == PRIMARY else "http://127.0.0.1:42021/ready"
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except (URLError, RuntimeError, subprocess.SubprocessError):
            pass
        time.sleep(1)
    raise RuntimeError(f"{unit} did not become ready")


def sample_until_stopped(stop):
    successes, failures = 0, 0
    while not stop.is_set():
        try:
            if public_discovery():
                successes += 1
            else:
                failures += 1
        except (OSError, ValueError):
            failures += 1
        stop.wait(1)
    return successes, failures


def test_one_connector(paused, remaining):
    wait_ready(paused)
    wait_ready(remaining)
    if not public_discovery():
        raise RuntimeError("Public discovery failed before the drill")

    restore = f"keycloak-test-restore-{paused.removesuffix('.service')}"
    # systemd restores the paused unit even if the SSH session or script stops.
    command("/usr/bin/systemd-run", "--quiet", f"--unit={restore}", "--on-active=120s",
            "--timer-property=AccuracySec=1s", "/usr/bin/systemctl", "start", paused)
    stop = threading.Event()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        monitor = pool.submit(sample_until_stopped, stop)
        try:
            command("/usr/bin/systemctl", "stop", paused)
            if command("/usr/bin/systemctl", "show", "--property=ActiveState", "--value", paused) != "inactive":
                raise RuntimeError(f"{paused} did not stop")
            wait_ready(remaining)
            if not public_discovery():
                raise RuntimeError(f"Public discovery failed with only {remaining} active")
            if command("/usr/bin/systemctl", "show", "--property=ActiveState", "--value", paused) != "inactive":
                raise RuntimeError(f"{paused} returned during the drill")
            print(f"Public discovery passed with only {remaining} active", flush=True)
        finally:
            try:
                command("/usr/bin/systemctl", "start", paused)
                wait_ready(paused)
                command("/usr/bin/systemctl", "stop", restore + ".timer")
            finally:
                stop.set()
        successes, failures = monitor.result()
    if failures or not successes:
        raise RuntimeError(f"Public discovery samples passed={successes}, failed={failures}")
    print(f"Public discovery samples passed={successes}, failed=0", flush=True)


def main():
    with open("/run/keycloak-connector-failover.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        test_one_connector(PRIMARY, REPLICA)
        test_one_connector(REPLICA, PRIMARY)
    print("Both Keycloak tunnel connectors are ready", flush=True)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--primary-ready"]:
            wait_ready(PRIMARY)
        elif len(sys.argv) == 1:
            main()
        else:
            raise ValueError("Unknown connector check")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Connector test stopped: {error}", file=sys.stderr)
        sys.exit(1)
