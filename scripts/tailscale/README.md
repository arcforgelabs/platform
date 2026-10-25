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
(never `source`, never `eval`). OAuth client id/secret come from the file;
they are not required in the environment.

**Hostname:** exact match to one line in
`/etc/arcforge/tailscale/export-expected-hostname` (override path with
`--host-file` / `ARCFORGE_TAILSCALE_EXPORT_HOST_FILE`). **Open item:** Samuel
confirms `hostname -f` and writes that file. No pattern match; no env override
of the expected name.

**Drill:** `ARCFORGE_TAILSCALE_EXPORT_DRILL=1` skips the hostname file check
but **refuses any non-localhost API base URL** (tests / fake API only).

**Haven flags:** tag destinations including wildcards (`*`, `tcp:*`,
`tag:x:*`). Workstation model ports are flagged separately from Haven tags
(not pooled). Legacy acls whose dst is only an IP or host-alias are covered by
the general canonical JSON diff, not by Haven port flags.

**Plan check on this PR:** base is #134’s branch, not `main`. Per platform#56,
gateway `plan` may not evaluate stacked workflow the same as a PR onto main —
and this PR does not change `plan.yml`. A red or empty plan against main-only
stacks is expected until the stack lands on main; that is not a merge signal.

Reviews of this PR are **Rig** reviews (not Samuel), unless Samuel writes them.
