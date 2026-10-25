# Tailscale policy tooling (read-only export)

Design: [`docs/tailscale-iac-yubikey-design.md`](../../docs/tailscale-iac-yubikey-design.md).

This pull request ships **read-only** helpers only. Samuel runs them on
**prod-forge-gateway**. No write OAuth client, no token mint, no apply.

| Script | What it does |
|---|---|
| `export-live` | Fetches live policy HuJSON + device list (names, tags, addresses) |
| `diff-policy` | Compares an export to a repo `policy.hujson` (normalized) |

**Credentials:** read-only OAuth / access token only
(`policy_file:read` + required companions; never `policy_file` write).
Per design **R3**, that client must not live in GitHub Actions secrets.

**Do not** run `tofu plan` / `apply` from a cloud agent. No secrets in git,
PRs, or logs.
