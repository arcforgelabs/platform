"""Test the client against the host targeted by the independent agent play."""

import re
from pathlib import Path

import yaml


def roboforge_host():
    playbook = Path(__file__).resolve().parents[4] / "playbooks/roboforge-agent.yml"
    play, = yaml.safe_load(playbook.read_text())
    host = play["hosts"]
    if not re.fullmatch(r"prod-gw-c[0-9a-hjkmnp-tv-z]{5}-01", host):
        raise ValueError("Expected one pinned team gateway")
    return host
