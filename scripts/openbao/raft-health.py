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
    before = follower_gauges(leader)
    # The tracker updates once a second. An unchanged heartbeat age can be a
    # gauge retained from a prior term, even if this node is active again.
    time.sleep(2)
    after = follower_gauges(leader)

    # The same defaults as OpenBao Raft Autopilot for heartbeat age and log lag.
    for peer in voters.keys() - set(active):
        heartbeat = (peer, "last_heartbeat_ms")
        age = after.get(heartbeat, -1)
        lag = after.get((peer, "applied_index_delta"), -1)
        if not (0 <= age < 10_000 and 0 <= lag <= 1000 and age != before.get(heartbeat)):
            raise ValueError(f"Active voter has no healthy Raft heartbeat and applied index for {peer}")


if __name__ == "__main__":
    try:
        check({urlsplit(address).hostname.split(".", 1)[0]: address for address in sys.argv[1:]})
    except (OSError, ValueError) as error:
        sys.exit(str(error))
