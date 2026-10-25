# Rig review of vendor-landscape.html (25 Oct 2026, against the platform plan)

## Factual fixes
- WireGuard: three peers including Haven (arc-haven .19), not two customer hosts. Not "being replaced". It's kept or deliberately replaced at the Haven cutover (PR #128). Name the interface (live read: wg-customers).
- OpenTofu: not live for the platform. Tailscale policy and backup-bucket stacks are only in open PR #100, and today they run from workstation-01 with local state. On main, APPLY_STACKS is empty and only bootstrap/github get plans.
- Grafana Cloud: metrics already flow (arcforgelabs stack, prod-au-southeast-1). Only logs are unverified.
- PostgreSQL: prod-forge-postgres is On, running Postgres 16 (INVENTORY line 32). Not an open question.
- Litestream: removed from Haven 17 Oct, Embark replicas ended 17 Oct, Horizon unrecorded. restic is policy only. Target: OpenClaw `backup enable --to offsite` to R2.
- Docker: target customer hosts run OpenClaw as a daemon (install.sh --install-daemon). Docker is only for the sandbox.
- Zitadel: the login-test sign-in source isn't attached to any app (INVENTORY line 73).
- R2 region: customer buckets are private, in Oceania (PR #118).
- Secrets zone: add the current interim (per-host age keys, per-customer OpenTofu state, gateway secrets file deleted after each run). OpenBao is "later".
- Clerk/Stytch: closed source with no exit path clashes with the open-source rule used to rule out Auth0. Give them an exit path or mark them as for customer-run apps only.

## Missing target-platform pieces
- Live plan/apply runs only from prod-forge-gateway, on the self-hosted platform-gateway runner.
- The per-customer build (PR #118): one customers/<name>.yaml file produces an Access app, a tunnel with cloudflared, an R2 bucket, a Tailscale tag:customer key, a Linode with a firewall and Backup Service, and the openclaw-gateway role.
- Cloudflare Access team steep-queen-0096: never rename (add to Cloudflare blast radius/exit).
- gateway.arcforge.au removal: NetBird and /webhooks/stripe come out regardless. Onboarding routes, the site and DNS depend on the traffic check.
- Stripe: no live webhook use. The signing secret gets revoked.
- Grafana Alloy and Loki collectors. The open per-tenant Wazuh/Loki question.
- Linode row: add operator-agent, prod-golden, login-test.
- Open PRs: #128, #129 (secret scanning, needs Secret Protection seats), #130 (Haven SSH tcp 2222 grant).

## Logos
- LiteLLM: BerriAI grapes avatar, not the product logo.
- Linode: old pre-Akamai cube. Use the current mark.
- SOPS: reads as a text tile.
- xAI: check against the current official mark.
- Auth0: ruled out, so remove it from the target candidates zone.
- Renovate: the attribution link is wrong (si-renovate.svg exists locally).

## Register calls
Cursor keep. WireGuard keep until the Haven cutover decision. OpenBao keep (later, business#85, tofu/prod-forge-openbao). Auth0 ruled out (correct).

No secrets or customer IPs found in the page.
