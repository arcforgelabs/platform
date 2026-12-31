"""Test the client against the host targeted by the independent agent play."""

import re
import runpy
from pathlib import Path

import yaml


def roboforge_host():
    playbook = Path(__file__).resolve().parents[4] / "playbooks/roboforge-agent.yml"
    play, = yaml.safe_load(playbook.read_text())
    host = play["hosts"]
    if not re.fullmatch(r"prod-gw-c[0-9a-hjkmnp-tv-z]{5}-01", host):
        raise ValueError("Expected one pinned team gateway")
    return host


def roboforge_box():
    """Use the exact box ID of the team gateway targeted by the agent play."""
    return roboforge_host().split("-")[2]


def rehearsal_box():
    """Use the box selected by the independent monitoring play."""
    playbook = Path(__file__).resolve().parents[4] / "playbooks/rehearsal-monitoring.yml"
    setup, monitor = yaml.safe_load(playbook.read_text())
    box = setup["vars"]["customer"]
    if not re.fullmatch(r"b[0-9a-hjkmnp-tv-z]{5}", box) or monitor["hosts"] != f"prod-gw-{box}-01":
        raise ValueError("Expected one pinned rehearsal gateway")
    return box


def reef_box():
    """Check plan and gateway selection against the native approval target."""
    approval = Path(__file__).resolve().parents[2] / "files/platform-reef-native-approval"
    box = runpy.run_path(str(approval))["BOX"]
    if not re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}", box):
        raise ValueError("Expected one pinned Reef gateway")
    return box
