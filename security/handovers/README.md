# Security handovers

> History. Moved from `arcforgelabs/security` on 17 November 2026. Each open issue linked below now has a copy in this repository with the `Security:` title prefix (#1423 to #1438). Current state is on those issues, not in this table.

One file per piece of security work that is in flight. Each file says what is done, what is open, what needs Samuel, and where to start. Start here.

## Rules for a handover file

- Name: `handovers/<short-name>.md`.
- Sections: Scope, Done (with proof), Open (with what each item needs), Where to start, Do not.
- Link the issue and pull request that own each item. GitHub is the record; the file points to it.
- No secret value, in full or in part.
- When all open items are closed, delete the file and remove its row here.

## Index

| Work | Handover | Issue or PR | State on 29 Oct 2026 |
|---|---|---|---|
| Gateway firewall and Cloudflare token cleanup | [gateway-firewall-and-cloudflare-tokens.md](gateway-firewall-and-cloudflare-tokens.md) | [#10](https://github.com/arcforgelabs/security/issues/10), [#12](https://github.com/arcforgelabs/security/pull/12), [infrastructure#438](https://github.com/arcforgelabs/infrastructure/pull/438) | Gateway rebuilt from platform code on 26 Oct: all public inbound dropped by design. Open: old WireGuard hosts, old IP in records, root-only confirm reads. |
| Linode sign-in through staff Keycloak with a YubiKey (SAML) | [linode-sso-keycloak.md](linode-sso-keycloak.md) (on #14 until it merges); runbook `runbooks/linode-sso-keycloak.md` | [#14](https://github.com/arcforgelabs/security/pull/14), [#21](https://github.com/arcforgelabs/security/issues/21) | Plan only, nothing built. Every Linode change needs Samuel's go. Shares the staff Keycloak with OpenBao. |
| OpenBao deployment | [plans/openbao-handover.md](../plans/openbao-handover.md) | [#15](https://github.com/arcforgelabs/security/pull/15) | Proposal only, nothing built. The five decisions go to a separate decision project with visuals. Step 6 depends on #14. |
| Wazuh and Grafana Cloud monitoring | [plans/wazuh-grafana-monitoring.md](../plans/wazuh-grafana-monitoring.md) | [#16](https://github.com/arcforgelabs/security/pull/16) | Plan merged (#16), nothing built. Starts at "Where to pick up". Waits on Samuel's six step-1 decisions and the forge-server question. Depends on the OpenBao plan and #14. |
| gateway.arcforge.au outage | In the issue | [#23](https://github.com/arcforgelabs/security/issues/23) | Open, not fixed. A Cloudflare DNS delete at about 03:36 UTC on 26 Oct has no known actor: treat it as a possible security event until someone confirms it. |
| prod-forge-work audit | [prod-forge-work-audit.md](prod-forge-work-audit.md); [apply plan](prod-forge-work-six-fixes-plan.md) | [#26](https://github.com/arcforgelabs/security/pull/26), [#25](https://github.com/arcforgelabs/security/issues/25) | All six fixes unapplied. Each waits on Samuel's yes. |
| Bitwarden vault timeout policy | [bitwarden-timeout-policy.md](bitwarden-timeout-policy.md) (on #24 until it merges) | [#24](https://github.com/arcforgelabs/security/pull/24), [#22](https://github.com/arcforgelabs/security/issues/22) | Open. Domain claim already done ([runbook](../runbooks/bitwarden-domain-claim.md), #20). |

The thread that owns each row adds its own file and fills in its row.

## Other open security issues

| Issue | Topic |
|---|---|
| [#3](https://github.com/arcforgelabs/security/issues/3) | GitHub security baseline across arcforgelabs |
| [#4](https://github.com/arcforgelabs/security/issues/4) | Incident-to-fix process, proven on Cloudflare first |
| [#11](https://github.com/arcforgelabs/security/issues/11) | Tailworm: Tailscale flaws (owned by the platform upgrade work) |
| [#13](https://github.com/arcforgelabs/security/issues/13) | Cloudflare master token `arc-forge-master` |
| [#17](https://github.com/arcforgelabs/security/issues/17) | RFC: incident response, contain first |
