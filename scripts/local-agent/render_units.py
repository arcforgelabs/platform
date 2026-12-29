"""Render an opt-in systemd target for an already enrolled local gateway."""

import argparse
from pathlib import Path
import re
from uuid import UUID


def units(container, account, enrollment, home, connector="cloudflared", *,
          docker_socket=None):
    # None of these values may add systemd directives, specifiers or arguments.
    if not re.fullmatch(r"[0-9a-f]{64}", container):
        raise ValueError("Use the full container ID")
    if not re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}", account):
        raise ValueError("Invalid account")
    if str(UUID(enrollment)) != enrollment:
        raise ValueError("Use the canonical pairing UUID")
    if not re.fullmatch(r"[a-z][a-z0-9.-]*", connector):
        raise ValueError("Use a connector binary name")
    # WSL Host stores each engine and gateway under the user's XDG data root.
    # Permit that literal prefix without accepting arbitrary hidden segments.
    xdg = r"/home/[a-z_][a-z0-9_-]*/[.]local/share"
    segment = r"/[A-Za-z0-9_][A-Za-z0-9_.-]*"
    if not re.fullmatch(rf"(?:{xdg})?(?:{segment})+", home):
        raise ValueError("Use the absolute service home inside the container")

    name = f"arcforge-local-{enrollment}"
    gateway = f"{name}-gateway.service"
    # Run in the existing container as its configured service user. The
    # connector and reporter can restart without interrupting the gateway.
    engine = "/usr/bin/podman"
    install = "multi-user.target"
    if docker_socket is not None:
        # An operator-supplied socket, never an order field or a default context.
        # Each already provisioned engine has its own root and service account.
        if not re.fullmatch(
            rf"(?:{xdg}|/home/[a-z_][a-z0-9_-]*|/run/user/[1-9][0-9]*)"
            rf"(?:{segment})*/docker[.]sock", docker_socket
        ):
            raise ValueError("Expected an absolute path to the private Docker socket")
        engine = f"/usr/bin/docker --host unix://{docker_socket}"
        install = "default.target"
    execute = f"{engine} exec {container}"
    private = f"{home}/.arcforge-local/delivery"
    commands = {
        "gateway": f"{engine} start --attach {container}",
        "tunnel": (
            f"{execute} /runtime/{connector} tunnel --no-autoupdate "
            f"--protocol quic run --token-file {private}/token"
        ),
        "report": (
            f"{execute} node /runtime/arcforge-local-ready.mjs "
            f"{account} {enrollment} {private}/report.json"
        ),
    }
    result = {}
    wants = []
    for role, command in commands.items():
        after = "network.target" if role == "gateway" else gateway
        if role == "report":
            wants.append(f"{name}-report.timer")
            result[f"{name}-report.timer"] = f"""[Unit]
Description=Check the existing local agent pairing
PartOf={name}.target

[Timer]
OnActiveSec=2s
OnUnitInactiveSec=13s
AccuracySec=1s
"""
            policy = "Type=oneshot\nTimeoutStartSec=25"
        else:
            wants.append(f"{name}-{role}.service")
            policy = "Type=exec\nRestart=always\nRestartSec=5"
            if role == "gateway":
                policy += f"\nExecStop={engine} stop --time 20 {container}"
        result[f"{name}-{role}.service"] = f"""[Unit]
Description=Arc Forge local agent {role}
PartOf={name}.target
After={after}
StartLimitIntervalSec=0

[Service]
{policy}
ExecStart={command}
TimeoutStopSec=35
StandardOutput=null
StandardError=null
"""
    result[f"{name}.target"] = f"""[Unit]
Description=Arc Forge paired local agent
Wants={' '.join(wants)}

[Install]
WantedBy={install}
"""
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("container")
    parser.add_argument("account")
    parser.add_argument("enrollment")
    parser.add_argument("home")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--connector", default="cloudflared")
    parser.add_argument("--rootless-docker-socket", metavar="PATH",
                        help="Render user units for a dedicated rootless Docker engine")
    args = parser.parse_args()
    files = units(args.container, args.account, args.enrollment, args.home, args.connector,
                  docker_socket=args.rootless_docker_socket)
    args.directory.mkdir(mode=0o700)
    for filename, text in files.items():
        (args.directory / filename).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
