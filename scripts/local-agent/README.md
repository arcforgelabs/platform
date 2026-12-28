# Start a paired local agent automatically

Use this once per existing **Linux systemd and Podman** installation. The host starts the gateway, Cloudflare connector and signed readiness check. The Console shows **Open** once the checks pass. A network outage never creates a new pairing. An already approved browser can reconnect while its login and device approval remain valid.

## Check the host first

- Use the same system Podman store and the full ID of the stopped, dedicated container. Its normal command starts the OpenClaw gateway in the foreground. It must have a persistent private home, a non-root service user, loopback gateway port 18789, no published ports, and no other supervisor. Preserve that home when upgrading.
- Inside the container, put the verified connector in `/runtime/cloudflared` and the [readiness helper](../../ui/public/arcforge-local-ready.mjs) in `/runtime/arcforge-local-ready.mjs`. The existing service user needs `node` and `openclaw` on its PATH. Use `--connector NAME` for a different connector binary under `/runtime`.
- Use the existing pairing key in the service home's `.arcforge-local` directory. The enrolled tunnel's private `token` and `report.json` must already be in its `delivery` subdirectory. Keep those files owner-only. Check the account, enrollment and container match the original delivery. Never put their secrets in the units.
- Arrange startup for the existing model provider and any local adapters separately. Readiness checks the gateway and tunnel. Verify the model with a fresh reply.

## Install on Linux

From the repository root, set `CONTAINER_ID`, `ACCOUNT`, `ENROLLMENT` and `SERVICE_HOME` to the existing full container ID, account ID, pairing UUID and absolute home inside the container. Use a new private staging directory. Review the rendered commands before installing. Stop if another service already manages this pairing.

```sh
base="arcforge-local-$ENROLLMENT"
stage=$(mktemp -d)
python3 scripts/local-agent/render_units.py "$CONTAINER_ID" "$ACCOUNT" "$ENROLLMENT" "$SERVICE_HOME" "$stage/units"
systemd-analyze verify "$stage/units/"*
cat "$stage/units/"*
```

Install the reviewed units on the host as its administrator. Use a separate target and container for every pairing.

```sh
sudo install -m 0644 "$stage/units/"* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now "$base.target"
systemctl status "$base-gateway.service" "$base-tunnel.service" "$base-report.timer"
```

The gateway and connector retry five seconds after exit. The timer starts a new report about 13 seconds after the previous one finishes. A failed check never enables access. Inspect `systemctl show "$base-report.service" -p Result -p ExecMainStatus` and the card's last check-in. A successful report process alone cannot prove the owner granted access.

## Windows with WSL

Use a systemd-enabled distribution where the default WSL user can already start the target unattended. From the repository root in PowerShell, run `./scripts/local-agent/start-at-sign-in.ps1 -Distribution Ubuntu -Enrollment $Enrollment` with the actual distribution and pairing UUID. This opts the current Windows user into one limited interactive task. It holds WSL open while the target runs and needs no saved Windows password. Windows sign-in is required after a PC restart.

## Verify and retire

Check that a fresh message gets a reply. On an isolated test agent, stop the container once and watch it return without a manual start. Confirm that the same browser reconnects, retains the conversation and answers a different prompt.

For a temporary remote pause, use **Pause remote access**. For local maintenance, stop the target. To retire it, disable and stop the target with `sudo systemctl disable --now "$base.target"`. On Windows remove the corresponding **Arc Forge - Local agent** task in Task Scheduler. Remove only this target's installed unit files and reload systemd. Keep the service home.

**Remove from Console** revokes the pairing. It cannot stop software on the owner's computer. A paused and a revoked agent may receive the same report response, so the local services keep retrying until disabled. Never treat a timeout as removal.
