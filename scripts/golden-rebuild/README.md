# golden-rebuild

Rebuild the golden OpenClaw Gateway setup on one warm test Linode and time
it (platform#122). The non-wiping timing route uses the existing customer root command. Wipe
rebuilds are held until an approved installed root job owns them; no new
Linode is made by this script.

Linode bills by the hour, rounds a part hour up, and bills a powered-off
Linode too. A new `g6-standard-2` for each test costs at least one hour
(about US$0.036). The warm test host costs its monthly price (US$24) and
nothing more per rebuild.

| File | Runs on | What |
|---|---|---|
| `rebuild.sh` | prod-forge-gateway | Time the approved root apply with --no-wipe; default wipe held |
| `wipe-openclaw.sh` | Inactive #122 source; no approved installed root route | Remove the OpenClaw user and data, Node, the sandbox image, the cloudflared unit and token, the swap file |

The test host is client ID `c0test` (host `prod-gw-c0test-01`). The ID is
reserved: `scripts/customers/client-id new` never hands it out (platform#514).
Both scripts refuse every other host. prod-golden is never touched.

## Status and prerequisites

Wipe-based rebuilds are **held**. The old operator SSH wipe/sampler bypassed
the gateway's root-only customers-deploy key owner. No installed approved
root job owns that wipe or telemetry; this PR grants neither. A default
`rebuild.sh` run now stops before any wipe, host access or customer command.
`wipe-openclaw.sh` remains inactive source for #122, not an authorised entry
point. Do not pipe it through an operator/root shell.

For a non-wiping timing run, first merge `customers/c0test.yaml` and build
the host through the approved customer stack job. Its host-only backup key
must be minted to `/etc/arcforge/secrets/customers/c0test-backup.env`. The
existing root command alone joins it with the sensitive tunnel output,
creates the ephemeral 0600 JSON and removes it afterward. Never assemble or
provision a persistent customer JSON by hand.

## Authorised non-wiping run

Only on prod-forge-gateway, after the Deploy record, Samuel's typed go and
the coordinator slot:

```bash
scripts/golden-rebuild/rebuild.sh --no-wipe
```

This times exactly `sudo -n platform-customer-gateway apply c0test main`,
using the installed owner and its deploy key. The command is an apply, not
a read-only benchmark. Its exit status and 302 acceptance belong to that
owner; a failure is preserved without further host/network probes.

The private result/log is `~/golden-rebuild-results/<UTC time>.json/.log`.
`seconds.playbook` now measures the whole root command, including source
fetch and secret assembly, not Ansible alone. Unavailable SSH metrics and
per-task profiling are explicitly empty/not collected; the root command
correctly does not accept operator callback-environment injection. No
independent tunnel polling is claimed. Wipe time stays zero and
`tunnel_after_playbook` is null, not a fabricated measurement.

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
`openclaw gateway status --deep` over five runs. It is not called by `rebuild.sh`. Its SSH access needs a separately approved
owner/key route and host-specific authority; it is not granted by this
customer root-command change.

```bash
scripts/golden-rebuild/measure.sh prod-gw-c0test-01
scripts/golden-rebuild/measure.sh <legacy host> --user <admin> --port 22
```
