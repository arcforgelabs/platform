#!/usr/bin/env python3
"""Check the active voter's existing read-only Raft telemetry before a restart."""

import json
import re
import sys
import time
from urllib.parse import urlsplit
from urllib.request import urlopen


FOLLOWER_GAUGE = re.compile(
    r'vault_raft_storage_follower_(last_heartbeat_ms|applied_index_delta)'
    r'\{peer_id="([^"]+)"\} (\S+)'
)
HEALTH_PATH = "/v1/sys/health?standbyok=true"


def read(address, path):
    url = address + path
    with urlopen(url, timeout=5) as response:
        if response.geturl() != url:
            raise ValueError("OpenBao health or telemetry was redirected")
        return response.read().decode()


def follower_gauges(leader):
    text = read(leader, "/v1/sys/metrics?format=prometheus")
    if json.loads(read(leader, HEALTH_PATH)).get("standby") is not False:
        raise ValueError("OpenBao leadership changed while reading Raft telemetry")
    gauges = {}
    for line in text.splitlines():
        sample = FOLLOWER_GAUGE.fullmatch(line)
        if sample:
            metric, peer, value = sample.groups()
            gauges[peer, metric] = float(value)
    return gauges


def check(voters):
    active = []
    for name, address in voters.items():
        health = json.loads(read(address, HEALTH_PATH))
        if health.get("standby") is False:
            active.append(name)
        elif health.get("standby") is not True:
            raise ValueError(f"No standby state from {name}")
    if len(active) != 1:
        raise ValueError("Expected one active OpenBao voter")

    leader = voters[active[0]]
    followers = voters.keys() - set(active)
    before = follower_gauges(leader)
    observed = set()
    for _ in range(10):
        time.sleep(1)
        after = follower_gauges(leader)
        healthy = set()
        for peer in followers:
            heartbeat = (peer, "last_heartbeat_ms")
            age = after.get(heartbeat, -1)
            lag = after.get((peer, "applied_index_delta"), -1)
            # An aging or cached sample does not prove a new follower update.
            if 0 <= age < before.get(heartbeat, -1):
                observed.add(peer)
            # The OpenBao Raft Autopilot defaults for heartbeat age and log lag.
            if 0 <= age < 10_000 and 0 <= lag <= 1000:
                healthy.add(peer)
        if followers <= observed & healthy:
            return
        before = after
    raise ValueError("Active voter has no fresh, healthy Raft heartbeat and applied index for "
                     + ", ".join(sorted(followers - (observed & healthy))))


if __name__ == "__main__":
    try:
        check({urlsplit(address).hostname.split(".", 1)[0]: address for address in sys.argv[1:]})
    except (OSError, ValueError) as error:
        sys.exit(str(error))
