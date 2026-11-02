# Tailscale policy tooling (read-only export)

Design: [`docs/tailscale-iac-yubikey-design.md`](../../docs/tailscale-iac-yubikey-design.md).

For `place-oauth-client --stack staff-keycloak-host`, see the
[plan and apply setup](../../tofu/staff-keycloak-host/README.md#tailscale-credentials-for-plan-and-apply).
Plan needs a separate `auth_keys:read` client. Apply keeps the `auth_keys` client.

**#137 is the home** for read-only `scripts/tailscale/` export/diff. Write-path
scripts (including `drift-check`) stay on held **#135** until R1 exists.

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

**Plan check on this PR:** base is #134’s branch, not `main`. Per platform#56,
a red or empty plan against main-only stacks is expected; not a merge signal.

Reviews of this PR are **Rig** reviews (not Samuel), unless Samuel writes them.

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
