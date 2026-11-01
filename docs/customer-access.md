# Customer host access

## Current continuation — 1 November 2026

**This dated plan is not proof of native Linux login or artifact feedback.**

Cloudflare Access + Keycloak → fresh Linux app login → authorised remote Haven → local artifact → annotation in chat.

Use the [current Claude Code handover](https://github.com/arcforgelabs/artifacts/blob/cursor/platform-upgrade-2026-10-30/artifacts/platform-upgrade-2026-10-30/next-steps.md).
It owns the seven acceptance checks and current source findings.
Keep the separate MFA workaround paused under [#498](https://github.com/arcforgelabs/platform/issues/498).
Keep Haven data and conversations. Do not apply an older “start from zero” instruction to this path.
Workstation provisioning, server desktop setup and SSH routing do not prove native-app authentication or annotation.
Existing review, merge, Deploy, recovery and live approval gates remain.
This documentation update authorises no implementation, installation or cutover.

The #485 stack still uses the older #430 base. Reconcile its source without force-push.
Current #430 repaired the old Wazuh map failure. The earlier #485 proof remains dated evidence.
The Haven SSH route is separate from the native app connection.


The old customer access route is gone. The old `prod-forge-gateway` hosted
`wg-customers` and the `nc` hop in `ProxyCommand`. Both ended with that
host. The `10.248.x` addresses no longer route.
[Issue #449](https://github.com/arcforgelabs/platform/issues/449) records the
failure. It is closed as a duplicate of
[issue #215, step 5.2](https://github.com/arcforgelabs/platform/issues/215).

## Interim route: Tailscale direct

Rig recommends direct OpenSSH over Tailscale for Haven. This route still
needs Ark's confirmation and Samuel's go. It is not approval to connect or
change a host.

| Host | Interim route | User | Key name | State |
|---|---|---|---|---|
| `prod-arc-haven` | `100.127.54.31`, port `2222`, direct over Tailscale | `deploy` | `prod-shared-deploy` | Pending Ark's confirmation and Samuel's go |
| `prod-horizon` | None | — | — | Not on the tailnet. No operator path yet. |
| `prod-embark` | None | — | — | Not on the tailnet. No operator path yet. |

Do not use the old gateway hop or a `10.248.x` address. Do not infer a route
for Horizon or Embark from Haven. Tailscale carries the network traffic;
OpenSSH serves the connection. Tailscale SSH stays off.

Haven's tailnet tags and the `tcp:11434` / `tcp:11436` grant exist only in the
live policy. The repo policy does not contain them. Reconciliation belongs
to [issue #194](https://github.com/arcforgelabs/platform/issues/194).
This document does not approve a policy apply.

## Future route: customer Gateways from code

The replacement customer access lane is not built yet.
[Issue #215, step 5.2](https://github.com/arcforgelabs/platform/issues/215)
tracks customer Gateways rebuilt from customer files under
[issue #117](https://github.com/arcforgelabs/platform/issues/117).
Access will use the tailnet. The earlier decision is
[infrastructure issue #250](https://github.com/arcforgelabs/infrastructure/issues/250).
That issue's old route inventory is historical. NetBird is legacy;
Tailscale is current.

## Desktop configuration ownership

`workstations/` and the workstation role do not manage desktop OpenSSH
connection aliases in this repo. Their dotfiles cover Git settings and a
device-specific display setting. There is no managed customer alias to
change here. This cleanup does not edit `~/.ssh/config`.
