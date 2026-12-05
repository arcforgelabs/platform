# Retired c0test target

Samuel retired `c0test` on 5 December 2026.
Its customer file is removed; `rebuild.sh` refuses without it.
Do not restore that file or recreate the test VPS.
The instructions below are historical, not a current deployment procedure.

# recommended-setup-rebuild

Rebuild the recommended OpenClaw Gateway setup on one warm test Linode and time
it. Each run removes the OpenClaw layer and installs it again
with the `openclaw-gateway` role, so no new Linode is made and no new Linode
hour is billed.

Linode bills by the hour, rounds a part hour up, and bills a powered-off
Linode too. A new `g6-standard-2` for each test costs at least one hour
(about US$0.036). The warm test host costs its monthly price (US$24) and
nothing more per rebuild.

| File | Runs on | What |
|---|---|---|
| `rebuild.sh` | prod-forge-gateway | Wipe, playbook, wait for the 302 to Access, write a JSON result |
| `wipe-openclaw.sh` | the test host, as root (piped by `rebuild.sh`) | Remove the OpenClaw user and data, Node, the sandbox image, the swap file. cloudflared stays: the run comes through its tunnel |

The test host is client ID `c0test` (host `prod-gw-c0test-01`). The ID is
reserved: `scripts/customers/client-id new` never hands it out.
Both scripts refuse every other host. prod-golden is never touched.

## Before the first run

1. `customers/c0test.yaml` merged, and the customers stack applied from
   the gateway under a Deploy record: it makes `prod-gw-c0test-01`, its tunnel,
   Access app and R2 bucket.
2. `/etc/arcforge/secrets/customers/c0test.json` on the gateway (see the
   role's README).
3. The build service token in `TUNNEL_SERVICE_TOKEN_ID` and
   `TUNNEL_SERVICE_TOKEN_SECRET`. The host is not on the tailnet:
  SSH and the playbook reach it through its own tunnel at
   `c0test-ssh.arcforge.space`.

## Run

```bash
scripts/recommended-setup-rebuild/rebuild.sh                 # wipe, then rebuild
scripts/recommended-setup-rebuild/rebuild.sh --no-wipe       # rerun on what is there
```

The result is `~/recommended-setup-rebuild-results/<UTC time>.json`:

- `seconds`: `wipe`, `playbook`, `tunnel_after_playbook`, `total`
- `slowest_tasks`: the ten slowest role tasks (Ansible `profile_tasks`)
- `host_metrics`: peak load, peak memory used, memory total, disk used at
  start and end (sampled every 5 s over SSH)

The exit code is 0 only when the playbook passed and the address answered
302 to Cloudflare Access.

## Crabbox

Crabbox's Linode provider is direct-only: the coordinator does not broker
it, so the machine that runs `crabbox` must hold the Linode token. Our rule
keeps provider tokens on prod-forge-gateway. Crabbox's static SSH provider
can point at `prod-gw-c0test-01` for ad hoc runs and its telemetry, but it does
not make or delete the Linode.

## Compare with a legacy Gateway

`measure.sh <host>` takes a read-only snapshot: memory, swap, load, disk,
the size and file count of `~/.openclaw`, the Gateway's memory, process and
container counts, and the median time of `openclaw --version` and
`openclaw gateway status --deep` over five runs. `rebuild.sh` runs it after
each passing rebuild, so the fresh control box and a legacy host (for
example prod-arc-haven, with its owner's yes) give the same numbers.

```bash
scripts/recommended-setup-rebuild/measure.sh c0test-ssh.arcforge.space --tunnel
scripts/recommended-setup-rebuild/measure.sh <legacy host> --user <admin> --port 22
```
