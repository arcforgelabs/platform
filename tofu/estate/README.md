# estate

The check below describes the current Git-backed inventory. Before enabling
[server retirement](../../docs/operations/server-retirement.md), teach this
reader to verify registry-owned instances by provider account and immutable ID.
Keep rejecting unknown servers and flag a deleted ID that reappears. A missing
or stale registry cannot prove ownership. Never add a per-deletion Git exception.

The estate check: **no hand-built deployments**. It reads
every server in the Linode account and the main Vultr account, and sorts each
one by [`register.yaml`](register.yaml):

```text
Linode API ─┐                         ┌─ code    built by a stack: the goal
            ├─> classify (register) ──┼─ hand    live, built by hand: gate red
Vultr API ──┘   + customers/*.yaml    ├─ retire  live, to delete: gate red
                                      └─ unknown in no code: the plan FAILS
```

It has data sources and no resource. An apply changes nothing.

## Rules it enforces (Samuel, 26 Oct 2026)

1. A hand-built server is a red flag. Every deployment goes into code, so
   that we can audit the estate like an application written in HTML.
2. An item that is not in the current plan and has no known purpose is
   deleted and shredded. Only what is needed is built again, from code.

So a server that no file names fails the plan. To make the plan pass, add it
to `register.yaml` with its path into code, or with `state: retire`.

## Outputs

| Output | What it says |
|---|---|
| `gate` | `true` when every live server is in code. The server part of the #199 gate |
| `work` | Hand builds and deletes still live, highest risk first, with path and issue |
| `hand_built`, `to_retire`, `in_code` | Live servers by state |
| `gone` | Register entries with no live server. Delete them from the register |

## Order of the work

The `risk` field sets it. The plan, with why, is
[docs/plans/hand-built-migration.md](../../docs/plans/hand-built-migration.md).

## Class

`main`. The state holds only what the clouds report, but the plan keys can
read every server in both accounts, so no pull request's code gets them (the
gateway-runner README, Which job may plan which stack). A pull request gets
the offline tests (`.github/workflows/estate-test.yml`); the live plan runs on
each push to main.

## Before an operator can plan it

1. Done in this pull request: `estate` is in `state_stacks` in
   `tofu/bootstrap`. Apply
   `tofu/bootstrap` from a root shell on prod-forge-gateway to make the bucket.
2. `platform-tofu new-state-key tofu/estate` on prod-forge-gateway, and merge
   `secrets/tofu-state/estate.sops.yaml`.
3. Write `plan/estate.env` on prod-forge-gateway: `TF_VAR_linode_token` (a
   personal access token, Linodes read only, nothing else) and
   `TF_VAR_vultr_api_key`, the key of the `estate-read` service user
   (ACL `subscriptions_view` only), which `sudo vultr-place-keys --commit <main
   commit> --only estate-read` writes after `tofu/vultr-identities` is applied. Never put
   either value in git or a log.
4. Plan it on the gateway: `sudo -n platform-tofu plan tofu/estate`. This
   stack is inventory-only: there is nothing to apply.

The first live plan is expected to **fail** and name the servers that no
file knows (the Vultr work gateway, the recovery drill box if it exists).
Each one then gets a register entry in a pull request. That failure is the
inventory, read from the providers and not from memory.

## Not covered yet

- A nightly run. Today an operator plans it by hand. A scheduled run that
  opens a `drift` issue is the #199 drift gate.
- Other kinds of resource: Linode volumes, firewalls, NodeBalancers, Object
  Storage; Vultr block storage and snapshots. Servers come first.
- The staff Keycloak's own Google Cloud project (tofu/staff-keycloak-host).
- Cloudflare, Grafana Cloud and the workstations (#199 rows, other stacks).

## Tests

Offline, no provider:

```bash
cd tofu/estate/classify
tofu init -backend=false -input=false
tofu test
```

They check the sorting, the risk order, the gate, that an unknown server or a
server on the wrong vendor fails, that a customer file over a hand build
fails, that the register's states are checked, and that the real
`register.yaml` is valid.
