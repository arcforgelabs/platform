# Internal test boxes

One file here is one provider plan that we test the Recommended setup on
(platform#804). Test boxes are group **Internal**, type **test**: synthetic
data only, no customer, no secret, no model key. Each box lives for one run
and is deleted.

```
testboxes/<provider>-<plan>.yaml ──> scripts/testbox/testbox ──> sudo -n platform-testbox sweep <record> main
                                                                   │  on prod-forge-gateway, as root
                                                                   v
                                     Crabbox, our fork build (--provider vultr|linode, key from apply/testbox.env)
                                                                   │  makes the box, syncs scripts/testbox/suite
                                                                   v
                         run.sh: setup ─> machine ─> recommended-setup ─> openclaw (Kova, mock auth) ─> manifest
                                                                   │  box deleted (--stop-after always, --ttl 120m)
                                                                   v
                         /var/lib/arcforge/testbox/<run>/<plan>.json, .tgz, .log, .after.txt
```

## Commands

| Where | Command | What it does |
|---|---|---|
| Any checkout | `python3 -I scripts/testbox/testbox check` | Checks every plan file. CI runs it |
| Any checkout | `python3 -I scripts/testbox/testbox plan` | Lists the enabled plans and the cost of one sweep |
| Gateway | `sudo -n platform-testbox plan main` | The same from main's code, with the Crabbox commands. Calls no provider |
| Gateway | `sudo -n platform-testbox sweep <deploy record> main [<plan id> ...]` | Makes, tests and deletes one box per plan. Costs money: it needs a Deploy record |
| Gateway | `sudo -n platform-testbox show <run id>` | Prints that run's manifests and the Crabbox machines left after each plan (empty means none left over). The results folder is root's |

## A plan file

Flat `key: value` lines. `testbox check` refuses a file that breaks a rule.

| Key | Rule |
|---|---|
| `id` | `<provider>-<plan>`, the same as the file name |
| `group`, `type` | `internal`, `test` |
| `provider`, `plan`, `region` | The provider's own plan and region ids |
| `route` | `crabbox` for a cloud plan. `opentofu` for bare metal: Crabbox's Vultr provider makes instances only, and the sweep refuses this route |
| `cpus`, `ram_gb` | What the plan sells. The machine layer fails the box if it gets less |
| `hourly_usd`, `monthly_usd`, `billed_hours` | Price list values. Vultr and Linode bill each started hour, with a 1-hour minimum, and a stopped box still bills |
| `baseline` | `true` on exactly one plan: the plan the others compare to |
| `enabled`, `disabled_reason` | A plan that is off says why |

## The suite

| Layer | What it measures | Source |
|---|---|---|
| machine | vCPU and RAM against the plan; sysbench CPU (1 thread, all threads) and memory; fio 4k fsync writes and random reads; `7zz b` | Fixed settings, so two runs of one plan compare |
| recommended-setup | `openclaw config validate` and `sandbox explain` on the rendered Recommended setup; the Recommended sandbox image build, and 20 container starts with `--network none` | `ansible/roles/openclaw-gateway` |
| openclaw | Kova v0.2.2 scenarios in `scripts/testbox/suite/kova-cases.txt`, mock auth, 3 repeats on the pinned release and 1 on the newest; upstream's `pnpm test:sqlite:perf:smoke` from the pinned tag | Upstream OpenClaw and Kova (what upstream's nightly `openclaw-performance.yml` runs) |

The Kova state `arcforge-recommended-setup` adds the recommended runtime settings (sandbox,
tools, session, Skill Workshop, memory-core) to a fresh OpenClaw home. It
leaves out Gateway auth, bind, secrets and storage: they need Cloudflare
Access and R2, and Kova's own Gateway checks need its settings.

## Bare metal

The two `vbm-` plans are off. Vultr's plan list marks bare metal
`invoice_type: monthly`, so one short test may cost a full month (US$185 or
US$295). They stay off until Vultr confirms hourly billing in writing; then
OpenTofu makes the box and Crabbox's `static` provider runs the suite on it.

## Keys

`apply/testbox.env` holds `VULTR_API_KEY` (service user `svc-testbox` in
`tofu/vultr-identities`) and `LINODE_TOKEN` (a `linode-mint-token` child with
`linodes:read_write` and `account:read_only`; Crabbox reads `GET /account`). The sweep gives each Crabbox run only its own
provider's key, in its environment. Row `testbox-provider-keys` in
`docs/secrets/register.toml`.
