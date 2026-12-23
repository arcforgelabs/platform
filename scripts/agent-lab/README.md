# Agents preview gateways

For the [combined console](../../ui/README.md#combined-local-console), run
`sudo bash ui/preview` after installing both kits.
Use port 32886 for all console pages. Agent checks default to this port. Set `FULL_LAB=0` only for the standalone Agents preview.
The profile client runs through a private Unix socket restricted to the local
lab user. Only synthetic accounts belong here. Stop the combined setup with
`sudo bash scripts/support-lab/lab stop` and `sudo bash scripts/agent-lab/lab stop`.

Use only with the synthetic Agents preview on a trusted single-user workstation. Build the connector first with `npm ci` and `npm run build` from `extensions/connector` on Windows. The launcher installs the build with the lab entry selecting `withInventory`. Run from a root shell in Ubuntu WSL2 with systemd. The launcher uses the pinned Node 26.13.1 and OpenClaw 2026.12.4 dependency caches described in [Support Lab](../support-lab/README.md). Set LAB_USER to the non-root Linux cache owner if different from arcforge-local-pilot. The launcher copies dependencies once into /opt/arc-agent-lab. No existing OpenClaw profile or credentials are reused.

```sh
bash scripts/agent-lab/lab
echo '{}' | bash scripts/agent-lab/client
```

In the Windows ui directory with dependencies installed, build and start the separate preview.

```powershell
wsl -d Ubuntu -- bash preview --export
node e2e/fixtures/preview.cjs --agent-lab --persist
```

For the optional standalone server only, set `FULL_LAB=0`. Open [Agents](http://127.0.0.1:32888/agents) in the synthetic owner view. Primary choices are stored by viewer and organisation in the preview database. Run `node e2e/fixtures/agent-lab-check.mjs --run` from ui to temporarily rename the seeded Nova, verify the OpenClaw chat and restore the name. Use an idle lab with the original seed names. Nova and Luna share a gateway and have distinct upstream agent IDs.

The dedicated transient units arc-agent-lab-bbc123 and arc-agent-lab-bef456 run under separate dynamic users. They bind loopback ports 18951 (Scout, main) and 18952 (Luna, main and Nova, bnv789). Their generated token profiles live in private systemd state directories. External network access is denied by the units. No model credentials or channels are configured and agent tools are denied. This tests profile changes, listing, browser pairing and opening the right chat. Sending model messages requires a separate setup.

## Signed profile changes

The first profile change on each gateway enrols its provisioned Ed25519 public key through the Worker enrollmentStore with a signed roster challenge. Pins last 30 days. A changed or revoked pin requires explicit reprovisioning. The Worker authorizes the user, reads a signed profile, records the desired name, queues and claims the operation in local PostgreSQL, then dispatches the operation ID and enrolment revision through connectorTransport. The connector checks the exact agent and revision, writes the name and cursor together, and signs a receipt. The Worker verifies the receipt and issues another signed profile challenge before reporting success.

The gateway client uses a separate local device key and operator read/write scopes. A per-gateway file lock serializes the local broker. Its short-lived request file supplies the binding and approved operation outside the RPC. Only reads interrupted by plugin replacement may retry. If a receipt is lost, inspect the gateway change log and obtain fresh signed evidence before using reconcileExpired. Never replay an uncertain dispatch.

This is a single-user development environment. The directory, access lifetime, health checks, maintenance and private dispatch channel are local fixtures. The host trusts the private filesystem of the unit and does not implement production revocation or remote Access. Keep this entry out of production. The normal connector entry still disables inventory RPCs.

The Avatar picker uses the OpenClaw 2026.12.4 image limits for both Lobster Dex selections and local uploads. It sends one compact raster image. The Worker binds its SHA-256 digest to the approval and the plugin checks it before updating only identity.avatar. Only the digest is in the signed profile. The fixture stores the matching palette ID separately for high resolution display. The legacy pixel mascot picker is separate.

Run `node e2e/fixtures/agent-avatar-check.mjs --run` from ui with the seeded Nova and Luna. This changes Nova to Gold, tests an uploaded PNG, then selects Watermelon. Each step opens the real gateway and compares the displayed image with the saved data.

The client accepts one JSON request on stdin. An empty object reads all three names and supported avatars via agents.list for the directory. A single agent can be read with `{"agent":"bbc123"}`. Direct config.patch renames are disabled.

The preview's protected launch route may add `"launch":true` to a single-agent read. The result contains only the local OpenClaw chat URL with a one-time browser bootstrap fragment. Never log, store, or share that URL. The gateway authenticates the browser and removes the fragment. Only use trusted local browsers since the dashboard grants gateway control, including access to siblings on the same gateway.

Run `bash scripts/agent-lab/lab stop` to stop both units. Local state persists across starts. The launcher leaves unrelated gateways alone.
