# Crabbox coordinator stack

The stock Crabbox coordinator (upstream calls it the broker) at
`crabbox.arcforge.au` (platform#504). It knows which test machines are
online and hands out leases. X Forge offers its spare capacity to it with
`crabbox serve`. It runs on Cloudflare, so it stays up when X Forge is down.
A caller then gets a clear `serve_capacity_unavailable` error instead of a
hang. Explainer: https://claude.ai/artifact/BPKLSiiQxQM2CNSobKUaSr.

```text
gateway or agent (crabbox CLI)
  -> Access app "Crabbox coordinator" (non_identity: the CLI service token only)
  -> Worker arcforge-crabbox-coordinator (shared bearer token, owner agents@arcforge.au)
  -> Durable Objects FLEET, SERVE_RELAY (SQLite): leases, serve machines
X Forge: crabbox serve -> same route, a heartbeat every 2 s
caller -> test container on X Forge: SSH, direct (never through the Worker)
```

Stock configuration only (Samuel, 1 November 2026): the Worker is upstream
`openclaw/crabbox` `worker/` at the tag in `bundle/RELEASE`. It keeps its
upstream bindings, Durable Object classes and cron schedule. We set only
documented variables. There is no GitHub sign-in. Access lets in only our
service token, and the Worker checks the shared token
(upstream `docs/features/broker-auth-routing.md`).

| Resource | What it is |
|---|---|
| `random_password.shared_token`, `.admin_token`, `.session_secret` | The coordinator's bearer tokens and session secret. They live in this stack's encrypted state, so only reviewed code is planned with this stack's keys. |
| `cloudflare_zero_trust_access_service_token.cli` | The one service token that callers and the serve agent send. It lasts 90 days. |
| `cloudflare_zero_trust_access_service_token.caller["<host>"]` | One Access service token per caller in `callers` (default `haven`, and `x-forge-tests` for desktop app tests that run from X Forge), so one caller can be cut off at Access alone. It lasts 90 days. Output `caller_access`. The coordinator token stays shared: stock Crabbox has one. |
| `cloudflare_zero_trust_access_policy.cli`, `..._application.coordinator` | `crabbox.arcforge.au` lets in only that service token. The app exists before the address, so the coordinator is never open. |
| `cloudflare_workers_script.coordinator` | `arcforge-crabbox-coordinator`, from `bundle/` (`bundle_dir`, default `bundle`). |
| `cloudflare_workers_cron_trigger.coordinator` | Upstream's `*/15 * * * *` maintenance. |
| `cloudflare_workers_script_subdomain.coordinator` | No `workers.dev` route. |
| `cloudflare_workers_custom_domain.coordinator` | The address (`serve_hostname`, default `true`). It depends on the Access app, so the address is never open. |

## Settings (upstream names)

| Name | Value | Why |
|---|---|---|
| `CRABBOX_SHARED_OWNER`, `CRABBOX_SERVE_ALLOWED_OWNERS` | `agents@arcforge.au` | Serve places a lease only on a machine of the same owner. Every shared-token caller is this owner. |
| `CRABBOX_ACCESS_TEAM_DOMAIN`, `CRABBOX_ACCESS_AUD` | our team, the app's aud | The Worker checks the Access token. |
| `CRABBOX_MAX_ACTIVE_LEASES` (and `_PER_ORG`) | 8 | Above X Forge's serve capacity. |
| `CRABBOX_MAX_MONTHLY_USD` (and `_PER_ORG`) | 20 | No cloud provider is set up. Serve leases cost 0. |

No cloud provider key is set. `serve.fallback` (a cloud retry) is a later
decision with its own pull request.

## The bundle

```text
openclaw/crabbox, tag in bundle/RELEASE
  -> worker/: npm ci --ignore-scripts; npx wrangler deploy --dry-run --outdir out
     (wrangler from upstream's package-lock.json)
  -> bundle/index.js (that build) and bundle/public/ (upstream worker/public)
  -> CI: scripts/crabbox/check-bundle.sh clones the tag, checks the commit,
     builds again and requires the same files
  -> merge: the gateway applies main (bundle_dir defaults to "bundle")
```

The build is byte-reproducible, so CI proves that the bundle is the stock
upstream code. npm never runs on the gateway. To take a new upstream release,
build it the same way, replace `bundle/`, update `RELEASE` and open a pull
request.

## Order (Deploy record)

1. `tofu/bootstrap` apply: makes the bucket `arcforge-platform-tfstate-crabbox-coordinator`.
2. `platform-tofu new-state-key tofu/crabbox-coordinator`.
3. Mint the plan and apply tokens (below), with `--ttl 90d` and the gateway's addresses only.
4. Plan it on the gateway: `sudo -n platform-tofu plan tofu/crabbox-coordinator`.
5. `platform-tofu apply tofu/crabbox-coordinator` from a copy of merged main: the Access app, then the Worker, then the address.
6. Check: `/v1/health` through Access with the service token gives 200, and without it Access refuses.
7. `platform-workstation apply workstation-01-x-forge <main commit> crabbox-serve`: places the serve key, starts serve, checks `/v1/health` from X Forge with the placed key, and takes one stock test lease (`crabbox run --provider serve`) through the coordinator.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/crabbox-coordinator.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Read, Access Service Tokens Read, Workers Scripts Read, Zone Read for arcforge.au. `AWS_*`: Item Read on `arcforge-platform-tfstate-crabbox-coordinator` only. |
| `apply/crabbox-coordinator.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Write, Access Service Tokens Write, Workers Scripts Write, Workers Routes Write, Zone Read and DNS Write for arcforge.au. `AWS_*`: Item Write on the state bucket only. |

Callers get the shared token and the Access service token from the stack's
outputs. For X Forge, `platform-workstation` reads them as root on the
gateway and the `crabbox-serve` job writes them into a root-only env file
(platform#541). They never go into chat, argv or git.

## X Forge serve agent

The workstation job `crabbox-serve` (`ansible/roles/workstation/tasks/crabbox-serve-linux.yml`)
installs the pinned upstream release in `/opt/crabbox/<version>/` and Docker
from Ubuntu, and runs `crabbox serve` as the system user `crabbox-serve`
(group `docker`, so root-equivalent on X Forge). It offers 8 CPUs, 16 GiB
memory and 4 leases on the tailnet address only (`--no-lan-candidates`). The
service starts only once `/etc/arc-forge/crabbox-serve.env` exists
(root, 0600). Each `platform-workstation` run of the job writes it again from
the stack's outputs, so a rotated token reaches X Forge on the next run. That
run reads state as root, so it needs a terminal (an operator's `ssh -t`):

```text
CRABBOX_COORDINATOR=https://crabbox.arcforge.au
CRABBOX_COORDINATOR_TOKEN=<output shared_token>
CRABBOX_ACCESS_CLIENT_ID=<output access_client_id>
CRABBOX_ACCESS_CLIENT_SECRET=<output access_client_secret>
```

A remote caller reaches a lease over SSH on X Forge's tailnet address, port
2222. The tailnet policy (`tofu/tailscale/policy.hujson`) lets operators and
`tag:openclaw-gateway` (Haven) reach that port, and no other workstation port
for Haven.
