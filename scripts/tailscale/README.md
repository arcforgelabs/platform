# Tailscale policy tooling (read-only export)

Design: [`docs/tailscale-iac-yubikey-design.md`](../../docs/tailscale-iac-yubikey-design.md).

**#137 is the home** for read-only `scripts/tailscale/` export/diff. Write-path
scripts (including `drift-check`) stay on held **#135** until R1 exists.

| Script | Role |
|---|---|
| `export-live` | Gateway-only wrapper (hostname pin + creds mode checks) |
| `export_fetch.py` | Parse creds in Python; OAuth/API fetch (no shell `eval`) |
| `diff-policy` | Canonical compare + Haven drift (exit 0/1/2/3) |
| `hujson_util.py` | String-aware HuJSON parse + port/dst helpers |
| `test-export-diff.sh` | Offline + fake-API e2e tests |

**Creds:** `/etc/arcforge/secrets/tailscale/policy-read.env` — owner = runner
(drift user), not root; mode 0400 or 0600; KEY=VALUE parsed in Python only
(never `source`, never `eval`). OAuth client id/secret come from the file.

**API base:** normal mode **pins** `https://api.tailscale.com` (creds/env
redirect refused). Drill requires localhost `TAILSCALE_BASE_URL`.

**Hostname:** exact match to fixed path
`/etc/arcforge/tailscale/export-expected-hostname` (root-owned, not
group/world-writable, not writable by runner). **No** `--host-file` /
`ARCFORGE_TAILSCALE_EXPORT_HOST_FILE` override. **Open item:** Samuel confirms
`hostname -f` and writes that file.

**Drill:** `ARCFORGE_TAILSCALE_EXPORT_DRILL=1` skips hostname file check but
requires localhost API base (tests / fake API only).

**Haven flags:** tag destinations; legacy `*`, `*:`, `*:port`; grant `tcp:*`
(protocol-aware — `udp:N` is not reported as `tcp:N`). Pure IP / host-alias
acl dsts → canonical JSON diff only. Non-object grants → exit 3.

**Plan check on this PR:** base is #134’s branch, not `main`. Per platform#56,
a red or empty plan against main-only stacks is expected; not a merge signal.

Reviews of this PR are **Rig** reviews (not Samuel), unless Samuel writes them.
