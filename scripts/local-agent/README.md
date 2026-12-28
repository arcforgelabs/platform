# Start a paired local agent automatically

Use this once per existing **Linux systemd and Podman** installation. The host starts the gateway, Cloudflare connector and signed readiness check. The Console shows **Open** once the checks pass. A network outage never creates a new pairing. An already approved browser can reconnect while its login and device approval remain valid.

## Check the host first

- Use the same system Podman store and the full ID of the stopped, dedicated container. Its normal command starts the OpenClaw gateway in the foreground. It must have a persistent private home, a non-root service user, loopback gateway port 18789, no published ports, and no other supervisor. Preserve that home when upgrading.
- Inside the container, put the verified connector in `/runtime/cloudflared` and the [readiness helper](../../ui/public/arcforge-local-ready.mjs) in `/runtime/arcforge-local-ready.mjs`. The existing service user needs `node` and `openclaw` on its PATH. Use `--connector NAME` for a different connector binary under `/runtime`.
- Use the existing pairing key in the service home's `.arcforge-local` directory. The enrolled tunnel's private `token` and `report.json` must already be in its `delivery` subdirectory. Keep those files owner-only. Check the account, enrollment and container match the original delivery. Never put their secrets in the units.
- Arrange startup for the existing model provider and any local adapters separately. Readiness checks the gateway and tunnel. Verify the model with a fresh reply.

## Rootless Docker on WSL2

For a Host-managed Docker container, use the same pairing, connector and check-in as Podman. Render a separate set of **user** units for each enrollment. Supply the full container ID and the private socket of its already provisioned engine. The system Podman installation steps below do not apply to these units.

~~~sh
python3 scripts/local-agent/render_units.py "$CONTAINER_ID" "$ACCOUNT" "$ENROLLMENT" "$SERVICE_HOME" "$stage/units" --rootless-docker-socket "$SLOT_HOME/docker.sock"
systemd-analyze --user verify "$stage/units/"*
~~~

The renderer only writes files. The Host must first confirm rootless mode, the expected engine storage, a non-root container user, a private home and a dedicated network namespace with no published ports. The path alone cannot prove any of these. Each connector and check-in runs inside its own Gateway container, so every Gateway can listen on its own loopback port 18789. Never share the Docker socket with the Gateway or a sandbox.

Keep the engine under the Host's resource limits. Start the user target after the engine and stop the target before stopping the engine. The Windows sign-in script below controls system units only. Creating a new Gateway, installing the units and enrolling its private route are separate steps.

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
