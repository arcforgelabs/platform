# Tailscale policy tooling (read-only export)

Operating procedure: [Tailscale stack](../../tofu/tailscale/README.md).
Historical proposal: [YubiKey design](../../docs/tailscale-iac-yubikey-design.md).

The read-only export and compare tools merged in
[arcforgelabs/platform#137](https://github.com/arcforgelabs/platform/pull/137).
The workstation write path in
[arcforgelabs/platform#135](https://github.com/arcforgelabs/platform/pull/135#issuecomment-6433326467)
and its runbook in
[arcforgelabs/platform#136](https://github.com/arcforgelabs/platform/pull/136#issuecomment-6433326920)
closed as superseded on 27 October 2026. They are not pending dependencies.
The gateway runner owns policy writes. The parent-key work follows
[arcforgelabs/platform#244](https://github.com/arcforgelabs/platform/issues/244)
and [arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215), step 4.3.

| Script | Role |
|---|---|
| `export-live` | Gateway-only wrapper (hostname pin + creds mode checks) |
| `export_fetch.py` | Parse creds in Python; OAuth fetch (no shell `eval`) |
| `diff-policy` | Canonical compare + Haven drift (exit 0/1/2/3) |
| `hujson_util.py` | String-aware HuJSON parse + port/dst helpers |
| `test-export-diff.sh` | Offline + fake-API e2e tests |

**Creds:** `/etc/arcforge/secrets/tailscale/policy-read.env` — owner = runner
(drift user), not root; mode 0400 or 0600; KEY=VALUE parsed in Python only
(never `source`, never `eval`).

**Auth (scope is the control):** OAuth client id+secret only outside drill.
Mint with explicit scopes:

`policy_file:read devices:core:read devices:posture_attributes:read`

`devices:posture_attributes:read` is required by Tailscale alongside
`policy_file:read` ([trust credentials](https://tailscale.com/docs/reference/trust-credentials)),
even though this tool only reads core device fields for the Haven TSV.

Missing, empty, or broader `scope` in the token response → refuse (fail
closed). Personal `TAILSCALE_API_KEY` is refused outside drill. `--read-ok`
was dropped; scopes replace it.

**Transport:** `urllib` uses `ProxyHandler({})` (no `HTTPS_PROXY`), an
explicit system CA bundle (refuse if none found — no `SSL_CERT_FILE`
fallback), and a no-redirect handler (any 30x is an error so the Bearer
never follows to another host).

**API base:** normal mode **pins** `https://api.tailscale.com` (creds/env
redirect refused). Drill requires localhost `TAILSCALE_BASE_URL`.

**Hostname:** exact match to fixed path
`/etc/arcforge/tailscale/export-expected-hostname` (root-owned, not
group/world-writable, not writable by runner). **No** `--host-file` /
`ARCFORGE_TAILSCALE_EXPORT_HOST_FILE` override. **Open item:** Samuel confirms
`hostname -f` and writes that file.

**Drill:** `ARCFORGE_TAILSCALE_EXPORT_DRILL=1` skips hostname file check but
requires localhost API base **and** a `DRILL=1` marker inside the creds file.
Drill also refuses the production creds path without that marker (tests /
fake API only).

**Export files:** one ACL fetch (`Accept: application/hujson`) → write
`policy.live.hujson` and **derive** `policy.live.json` from the same bytes
(same policy version). Diff stays on canonical JSON.

**Haven flags:** tag destinations; legacy `*`, `*:`, `*:port`; grant `tcp:*`
(protocol-aware — `udp:N` is not reported as `tcp:N`). Pure IP / host-alias
acl dsts → canonical JSON diff only. Non-object grants → exit 3.

**Plan checks:** the old stack on arcforgelabs/platform#134 is historical.
Current checks use [the workflow on main](../../.github/workflows/plan.yml).
A pull request that changes this workflow cannot get a gateway plan for that change
until the workflow reaches main (arcforgelabs/platform#56).

## Tailworm check (arcforgelabs/security#11, P1)

Two read-only scripts. Neither needs root or a credential, and neither writes
anything.

| Script | Role |
|---|---|
| `tailworm_host_check.py` | Asks the local tailscaled: version, `RunSSH`, Serve and Funnel, tailnet lock, and which visible peers advertise a Tailscale SSH host key. Host keys are counted, never printed. Exit 0 clean, 1 finding, 2 no tailscaled. |
| `tailworm_policy_check.py` | Lists every `ssh` rule, Funnel `nodeAttrs` entry and app connector in one policy file. Exit 0 none, 1 found, 2 usage, 3 parse error. |
| `test-tailworm-check.sh` | Offline tests with a fake `tailscale` CLI. |

Run the host check on prod-forge-gateway from a workstation checkout:

    ssh prod-forge-gateway python3 -I - < scripts/tailscale/tailworm_host_check.py

The peer list covers only the peers that the gateway can see under the policy.
For the policy itself, run `export-live` and then
`tailworm_policy_check.py --policy <out>/policy.live.json` on the gateway.
That needs the read client and the expected-hostname file above.
