# Tailscale policy tooling (read-only export)

Design: [`docs/tailscale-iac-yubikey-design.md`](../../docs/tailscale-iac-yubikey-design.md).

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

If the token response includes a `scope` field broader than that set, the
fetch refuses. Personal `TAILSCALE_API_KEY` is refused outside drill (full
permission bypasses read-only). `--read-ok` was dropped; scopes replace it.

**Transport:** `urllib` uses `ProxyHandler({})` (no `HTTPS_PROXY`) and an
explicit system CA bundle (`/etc/ssl/certs/ca-certificates.crt` when present)
so `SSL_CERT_FILE` cannot redirect trust.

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

**Export files:** dual-fetch ACL — `policy.live.json` (`Accept:
application/json`) for canonical diff; `policy.live.hujson` (`Accept:
application/hujson`, Tailscale default comment-preserving form) for the
reconcile archive. Diff stays on canonical JSON.

**Haven flags:** tag destinations; legacy `*`, `*:`, `*:port`; grant `tcp:*`
(protocol-aware — `udp:N` is not reported as `tcp:N`). Pure IP / host-alias
acl dsts → canonical JSON diff only. Non-object grants → exit 3.

**Plan check on this PR:** base is #134’s branch, not `main`. Per platform#56,
a red or empty plan against main-only stacks is expected; not a merge signal.

Reviews of this PR are **Rig** reviews (not Samuel), unless Samuel writes them.
