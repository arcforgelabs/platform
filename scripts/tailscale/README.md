# Tailscale policy tooling (read-only export)

Design: [`docs/tailscale-iac-yubikey-design.md`](../../docs/tailscale-iac-yubikey-design.md).

**This PR (#137) is the home** for read-only export/diff under `scripts/tailscale/`.
Write-path scripts (`mint-apply-token`, `apply-guarded`, …) stay on held #135
until R1 detection exists; restack #135 onto this branch and drop duplicates.

Samuel runs these on **prod-forge-gateway** only (hostname guard). Diff runs
here too — not on a workstation.

| Script | What it does |
|---|---|
| `export-live` | Live policy HuJSON + stripped devices TSV (name/tags/addresses only) |
| `diff-policy` | Canonical JSON compare + Haven drift flags (tags, 11434/11436, 2222) |
| `test-export-diff.sh` | Offline smoke test (no API) |

**Credentials:** `/etc/arcforge/secrets/tailscale/policy-read.env` (0600, drift
user — not root). Never put the secret on curl argv. Never in GHA secrets (R3).

**Do not** plan/apply from a cloud agent. No secrets in git, PRs, or logs.
