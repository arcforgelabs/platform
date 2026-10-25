# Tailscale policy tooling (read-only export)

Design: [`docs/tailscale-iac-yubikey-design.md`](../../docs/tailscale-iac-yubikey-design.md).

**#137 is the home** for read-only `scripts/tailscale/` export/diff. Write-path
scripts stay on held **#135** until R1 exists; #135 must restack onto this
branch and drop duplicate export files.

| Script | Role |
|---|---|
| `export-live` | Gateway-only live policy (JSON) + devices TSV |
| `diff-policy` | Canonical compare + Haven drift (exit 0/1/2/3) |
| `hujson_util.py` | String-aware HuJSON parse |
| `test-export-diff.sh` | Offline tests |

**Creds:** `/etc/arcforge/secrets/tailscale/policy-read.env` — owner = runner
(drift user), not root; mode 0400 or 0600; parsed as KEY=VALUE (not sourced).

**Hostname:** `prod-forge-gateway` or `prod-forge-gateway-*`. **Open item:**
Samuel confirms `hostname -f`. No env override of the expected name; drill
skip only via `ARCFORGE_TAILSCALE_EXPORT_DRILL=1`.

**Plan check on this PR:** base is #134’s branch, not `main`. Per platform#56,
gateway `plan` may not evaluate stacked workflow the same as a PR onto main —
and this PR does not change `plan.yml`. A red or empty plan against main-only
stacks is expected until the stack lands on main; that is not a merge signal.

Reviews of this PR are **Rig** reviews (not Samuel), unless Samuel writes them.
