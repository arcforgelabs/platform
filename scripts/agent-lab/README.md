# Agents preview gateways

For local prepaid inference, start with the [ClawRouter handoff](clawrouter/START-HERE.md).

## Managed local computers

This workstation uses three persistent Ubuntu 24.04 KVM guests. The combined preview starts them via `bash scripts/agent-lab/lab` when the root-only /var/lib/arc-agent-vms/sealed marker exists. Scout and Pip have separate ClawRouter credentials. Luna and Nova share a third computer. Connect via the normal console launch links. Only the guest has Docker access. The host forwards each fixed gateway over a private SSH control socket and the matching router via a reverse loopback tunnel.

For a new installation, first prepare the synthetic gateways and both router bindings below. With /dev/kvm, qemu-system-x86, qemu-utils, libslirp0, cloud-image-utils, ansible-core and Podman installed, run `sudo bash scripts/agent-lab/prepare-computers` once from the repo root during a quiet period. It imports local identities into private overlays. Keep the base and its backing image immutable. No checkout, host Docker socket or AWS credentials are mounted in a guest. Use `bash scripts/agent-lab/computers stop bef456` and `bash scripts/agent-lab/computers start bef456` to cycle one computer. Never start the old synthetic unit alongside the VM.

The base applies the managed shell image, browser image, filtered bridge and Chrome tasks and renders the production recommended setup. The desktop role runs on each guest to generate independent VNC passwords. The gateway consumes the rendered sandbox, tool, browser, desktop and memory settings. Local identity, SSH transport, systemd launch, signed inventory broker, model URL and tenant keys remain lab bindings. Cloud access, offsite backups and production monitoring are excluded. Rebuild a new base to adopt provisioning changes. Package upgrades on the host do not modify a sealed guest.

Managed Scout and Pip use native Anthropic Messages through ClawRouter. Bedrock requests allow 1,536 output tokens with prompt caching off. A truncated tool call still counts towards usage and cannot run. Use public test files only.

## Scout and Pip inference in the combined console

Install the [sandbox billing service](../support-lab/billing.md), fund the test
account and prepare the combined preview dependencies once. For offline use only, keep Ollama running
on loopback port 11434 with `minicpm5-15b-a2.5b:q4_k_m`.
For the offline bundle, from the verified ClawRouter 0.6.0 replay kit's baseline-test directory run
`npm ci --ignore-scripts` and, on Node 24,
`node prepare.cjs 4d9f783f5370c52837085613b0de618f95f5d284 6b29d171c44194c653d1cf31a898fdcf70d9a14e280f773a921048554de83b27`.
Run `node staging.cjs`, then in WSL install the verified bundle with
`sudo install -D -m 644 candidate.mjs /opt/arc-router-lab/candidate.mjs`.
The router checks its SHA-256 at startup.

For the Australian provider, use a fresh disposable ClawRouter v0.6.0 checkout on Linux with Node 24. Run these commands inside that checkout with PLATFORM pointing to this repo. Keep dependencies under deps because esbuild embeds relative paths in the bundle.

```bash
mkdir deps
npm install --prefix deps --ignore-scripts @cfworker/json-schema@4.1.4 yaml@2.9.1 stream-chain@4.4.1 stream-json@3.8.0 esbuild@0.28.2
ln -s deps/node_modules node_modules
bash "$PLATFORM/scripts/agent-lab/build-native" "$PWD" &&
  sudo install -D -m 644 worker/generated/au.mjs /opt/arc-router-lab/native-au.mjs
```

The build checks the source revision, compiles the provider catalog, tests the model and rates and verifies the final digest. Hosted builds use the same provider installer with their own release pins. The lab buffers streamed replies until usage is recorded. When switching between offline and Bedrock modes, stop and start the managed computers to refresh their protocol settings.

Run `sudo bash ui/preview` from the repository. With both kits installed,
Scout uses ClawRouter on 127.0.0.1:32919 and Pip uses 127.0.0.1:32920. Local Ollama has no provider charge.
To enable persistent Australian Haiku for both synthetic accounts, pipe
a dedicated seven-day Bedrock key from a secret source into
`sudo bash scripts/agent-lab/bind-bedrock` at the repository root.
It encrypts the key with the systemd host key and restarts both routers.
The default launcher selects Bedrock whenever that binding exists.
Renew it the same way on expiry. An invalid key fails closed.
Messages, chat history and system instructions go to AWS. Use synthetic data only.

The shared [Bedrock meter](../billing/bedrock-meter.mjs) reserves per account
using a balance cached for up to 30 seconds and a default USD 0.225 ceiling per payer.
A completed turn queues the rated amount before returning. The writer
reuses its transaction ID after a restart and retains the debit until the
matched customer, event, draft invoice, applied credit and remaining funds
agree. A conflicting observation keeps the debit pending for investigation.
Scout uses North Shore's policy. Pip uses Studio's policy and requires a
funded Studio sandbox contract. Each process binds its own gateway secret,
policy, grant and billing route at startup. No agent can select a payer in chat.

Upgrade the private billing service and router together as described in the
[native connector guide](../billing/bedrock-meter.md#native-lab-connector).
The writer matches each native usage receipt to the returned tokens by request ID. Billing converts the exact USD
token cost using the wallet's daily FX module, rounds once to AUD 1e-8 and
submits shared_aud_usage. This is a list-price estimate until AWS settles.
The chart reads
the local submission receipts and the balance comes from Metronome.
Provider settlement can lag ingestion. Replaying the same receipt ID does
not debit twice. See [Bedrock AU](../clawrouter/bedrock-au.md)
for the separate one-request Scout test.

For the browser smoke test run `node /path/to/ui/e2e/automation-smoke.mjs
'["Reports","Latest inventory","Download CSV"]' '["H9","B3","A2","G5","Z1"]'`
in an empty directory with Chrome installed. Replace both JSON arrays with
model responses to verify a fresh run. The runner only follows visible
local links, verifies the downloaded bytes and checks every sorted SKU
before writing inventory-sorted.csv. It never calls a paid model.

## Gateway setup

For the [combined console](../../ui/README.md#combined-local-console), run
`sudo bash ui/preview` after installing both kits.
Use port 32886 for all console pages. Agent checks default to this port. Set `FULL_LAB=0` only for the standalone Agents preview.
The profile client runs through a private Unix socket restricted to the local
lab user. Only synthetic accounts belong here. Stop the combined setup with
`sudo bash scripts/support-lab/lab stop` and `sudo bash scripts/agent-lab/lab stop`.

Use only with the synthetic Agents preview on a trusted single-user workstation. Build the connector on Windows as the checkout owner before starting the lab.
Use a local Windows drive with Git, Python 3 and Node 26.13.1. Windows npm cannot build from a WSL network path. Run this from the repository root in PowerShell.

```powershell
./scripts/agent-lab/build-connector.ps1
```

The script loads pinned plugin files alongside the private connector sources,
then runs `npm ci` and `npm run build` in `extensions/connector`. Allow network
access for the first build. After a Core update, rebuild before restarting
the lab. The WSL installer uses the local build with the lab entry selecting
`withInventory`. Run from a root shell in Ubuntu WSL2 with systemd. The router uses the [Support Lab](../support-lab/README.md) Node 26.13.1 cache. `prepare-runtime` requires Podman, jq and network access on first build. It stages Node 24.24.0 and the locked OpenClaw 2026.12.17 release independently, checking the gateway role version. Restart the three units after changing the dependency lock or sandbox image. Set LAB_USER to the non-root Linux cache owner if different from arcforge-local-pilot. The launcher copies dependencies once into /opt/arc-agent-lab. No existing OpenClaw profile or credentials are reused.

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

The dedicated transient units arc-agent-lab-bbc123, arc-agent-lab-bef456 and arc-agent-lab-bst234 run under separate dynamic users. They bind loopback ports 18951 (Scout, main), 18952 (Luna, main and Nova, bnv789) and 18953 (Pip, main). Their generated token profiles live in private systemd state directories. External network access is denied by the units. Scout and Pip receive distinct local router credentials. Each unit uses a read-only root built from the managed sandbox Dockerfile. Startup checks for the connector, Knowledge, Lossless, Parallel and Skill Workshop. The avatar fixture seeds new profiles only.

The lightweight pre-migration units deny tools. Keep that restriction in place until the isolated guests are provisioned.

## Signed profile changes

The first profile change on each gateway enrols its provisioned Ed25519 public key through the Worker enrollmentStore with a signed roster challenge. Pins last 30 days. A changed or revoked pin requires explicit reprovisioning. The Worker authorizes the user, reads a signed profile, records the desired name, queues and claims the operation in local PostgreSQL, then dispatches the operation ID and enrolment revision through connectorTransport. The connector checks the exact agent and revision, writes the name and cursor together, and signs a receipt. The Worker verifies the receipt and issues another signed profile challenge before reporting success.

The gateway client uses a separate local device key and operator read/write scopes. A per-gateway file lock serializes the local broker. Its short-lived request file supplies the binding and approved operation outside the RPC. Only reads interrupted by plugin replacement may retry. If a receipt is lost, inspect the gateway change log and obtain fresh signed evidence before using reconcileExpired. Never replay an uncertain dispatch.

This is a single-user development environment. The directory, access lifetime, health checks, maintenance and private dispatch channel are local fixtures. The host trusts the private filesystem of the unit and does not implement production revocation or remote Access. Keep this entry out of production. The normal connector entry still disables inventory RPCs.

The Avatar picker uses the OpenClaw 2026.12.4 image limits for both Lobster Dex selections and local uploads. It sends one compact raster image. The Worker binds its SHA-256 digest to the approval and the plugin checks it before updating only identity.avatar. Only the digest is in the signed profile. The fixture stores the matching palette ID separately for high resolution display. The legacy pixel mascot picker is separate.

Run `node e2e/fixtures/agent-avatar-check.mjs --run` from ui with the seeded Nova and Luna. This changes Nova to Gold, tests an uploaded PNG, then selects Watermelon. Each step opens the real gateway and compares the displayed image with the saved data.

The client accepts one JSON request on stdin. An empty object reads all four names and supported avatars via agents.list for the directory. A single agent can be read with `{"agent":"bbc123"}`. Direct config.patch renames are disabled.

The preview's protected launch route may add `"launch":true` to a single-agent read. The result contains only the local OpenClaw chat URL with a one-time browser bootstrap fragment. Never log, store, or share that URL. The gateway authenticates the browser and removes the fragment. Only use trusted local browsers since the dashboard grants gateway control, including access to siblings on the same gateway.

Run `bash scripts/agent-lab/lab stop` to stop all three units. Local state persists across starts. The launcher leaves unrelated gateways alone.

## VM-only Console

Use the non-demo Console build in ui/dist-local with the installed guest connector and the isolated gateway socket described in scripts/support-lab/lab. Run the Console as the unprivileged pilot on loopback, port 32888, with `node e2e/fixtures/preview.cjs --agent-lab --vm-agents --persist` from ui. Protect .vm-pg-32888 as private local state outside source control. Set VM_OWNER_EMAIL and optionally VM_MEMBER_EMAIL for the local directory. These are local display identities. This lab has no login boundary and must never be exposed to other hosts.

Start observe.py as a separate supervisor service with access to the lab's pinned guest SSH transport. Provide a root-owned /run/arc-console-observations directory with group read and traverse for the pilot, umask 0027. Only resource counters, installed versions and hashed session identifiers with timestamps leave the guest. An absent session store yields no sessions. Unattributed sessions remain unknown. Stale observations expire after 125 seconds.

To read the installed sandbox, start scripts/support-lab/start-billing and set LOCAL_BILLING_SANDBOX=1 for the Console. The account aliases are local to the private service. Support requests stay in the local database. No external desk delivery, sign-in provider, hosted backup service or team invitations are configured by this mode.

### Local settings and release comparison

The loopback VM console stores member roles, per-computer grants and notification preferences in its private database. New local members start with explicit blocks. Unblocked members inherit Operator. Security settings simulate methods, provider links and sessions in memory until the console restarts. Never enter real credentials. The VM statement adds simulated compute and backup entries to the sandbox view without posting charges. Support requests and images stay in local storage.

To compare installed OpenClaw versions, run `scripts/agent-lab/openclaw-release.py` hourly as a separate unprivileged service with public npm access and a writable `/run/arc-console-release` directory. The console reads only latest.json and ignores results older than a day. Keep the VM observer and console loopback-only. This comparison cannot install packages or authorise updates.
