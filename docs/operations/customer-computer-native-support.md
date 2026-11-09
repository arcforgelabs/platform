# Customer computer native support

**Windows browser Access sign-in remains a product gap. Keep existing browser access.**

Checked: 9 November 2026. Related: [#780](https://github.com/arcforgelabs/platform/issues/780).
This record qualifies maintained options before custom work.
It does not authorize an upstream contribution or customer activation.
The [preservation contract](customer-state-preservation.md) owns adoption and actual-PC acceptance.

## Pinned evidence

| Owner | Observed revision |
| --- | --- |
| Companion latest release | v2026.11.1; published 7 November at 22:02:16 UTC; tag 04f413d26531d3ea19cb108291334bb3cc5fd6e6. |
| Companion main | 045d13ac19b80523578ae9b2648d7dafa3460efc. |
| OpenClaw reference and docs | 0ab37d2048421fc9ea3906ec51c13a943032b6ef. |
| Cloudflared latest release | 2026.10.7; source 872b241f94871665c1c157adefcf90c11f0ead96. |

Companion main changed since the earlier b5c37e1 review.
The three subsequent commits change CI, UI presentation and a dependency, not Access authentication.
Search of current source and docs found no Cloudflare session owner or cloudflared integration.
No current native authentication claim follows from CLI or macOS support.

The maintained search found open [PR #1802](https://github.com/openclaw/openclaw-windows-node/pull/1802)
and [issue #1428](https://github.com/openclaw/openclaw-windows-node/issues/1428).
PR head 60800d0db3e94a34e1418b85acd2707a30cfe88e adds an origin-bound RFC 6750 proxy Bearer credential.
Its README requires a pasted token and manual replacement at expiry.
It explicitly excludes interactive OIDC login and token refresh.
Its proxy credential does not cover native media HTTP requests.
The PR remains an unmerged draft with Windows and real-proxy proof gaps.
Reuse relevant owner boundaries if a contribution receives approval; do not create a competing transport owner.
This proposal does not satisfy browser Access sign-in or the no-copied-credentials requirement.

The Windows x64 installer release digest is
**372b2adb72673d2b969e05766ccfca3e1b5783b0cb4018b43e3a0161e463d062**.
The cloudflared Windows amd64 release digest is
**2493dbc168923bb3e59e5e7716f71deced92992eea9acd6e9d74f84ac7751343**.
These are published SHA-256 asset digests, not local signature or installed-PC verification.
No Windows binary ran for this check.
Cloudflared supplies Windows amd64 and 386 assets; this release lists no native Windows ARM64 asset.
Companion supplies ARM64 assets, but that does not qualify its authentication helper.

Sources: [Companion release](https://github.com/openclaw/openclaw-windows-node/releases/tag/v2026.11.1),
[main changes](https://github.com/openclaw/openclaw-windows-node/compare/b5c37e14476f1e2d2eda38deabf631b3dc8ffc0c...045d13ac19b80523578ae9b2648d7dafa3460efc),
[helper release](https://github.com/cloudflare/cloudflared/releases/tag/2026.10.7).

## Connection coverage

| Leg | Current evidence | Missing support |
| --- | --- | --- |
| Operator socket | WebSocketClientBase creates a fresh ClientWebSocket and sets Origin and optional Basic authorization. | App-scoped Access admission before upgrade. |
| Node socket | The native node uses the shared socket base. | The same Access session, separate node identity and current local permission checks. |
| Media metadata and content | CreateAuthenticatedMediaRequest adds Gateway Bearer authorization only. Redirects are disabled on its default HTTP client. | Access authentication on metadata and every native media GET. |
| User avatars | UserAvatar uses CreateAuthenticatedMediaRequest and the same HTTP client. | Access authentication here too; a socket-only repair is incomplete. |
| Session lifetime | GatewayRecord retains device identity by stable record GUID. It has no browser-session lifetime model. | Expiry, renewal, sign-out, account switch and restart-safe secure custody. |
| Discovery | GatewayDiscoveryService uses saved and local discovery. Deep links have existing confirmation controls. | Tenant-filtered business discovery and a verified console handoff. A URL cannot grant authority. |
| CLI join and workers | No /j/ or /__openclaw__/worker consumer appeared in the inspected native source. | Do not claim those CLI legs as Companion support. Recheck if the selected native flow adds them. |

Sources at the pinned Companion main:
[shared socket](https://github.com/openclaw/openclaw-windows-node/blob/045d13ac19b80523578ae9b2648d7dafa3460efc/src/OpenClaw.Shared/WebSocketClientBase.cs#L268-L335),
[media](https://github.com/openclaw/openclaw-windows-node/blob/045d13ac19b80523578ae9b2648d7dafa3460efc/src/OpenClaw.Shared/OpenClawGatewayClient.AssistantMedia.cs#L282-L292),
[avatars](https://github.com/openclaw/openclaw-windows-node/blob/045d13ac19b80523578ae9b2648d7dafa3460efc/src/OpenClaw.Shared/OpenClawGatewayClient.UserAvatar.cs#L70-L100),
[connection record](https://github.com/openclaw/openclaw-windows-node/blob/045d13ac19b80523578ae9b2648d7dafa3460efc/src/OpenClaw.Connection/GatewayRecord.cs),
[discovery](https://github.com/openclaw/openclaw-windows-node/blob/045d13ac19b80523578ae9b2648d7dafa3460efc/src/OpenClaw.Tray.WinUI/Services/GatewayDiscoveryService.cs).

## Maintained reference

The [macOS login owner](https://github.com/openclaw/openclaw/blob/0ab37d2048421fc9ea3906ec51c13a943032b6ef/apps/macos/Sources/OpenClaw/CloudflareAccessLogin.swift)
uses a bundled upstream cloudflared helper.
Its [bundle manifest](https://github.com/openclaw/openclaw/blob/0ab37d2048421fc9ea3906ec51c13a943032b6ef/scripts/lib/cloudflared-macos.json)
pins version 2026.10.0 for macOS arm64 and x86_64.
Do not assume the latest Windows helper has the same qualified handoff behavior.
It discovers Access metadata and validates the destination, issuer, audience and freshness.
The helper owns signed discovery and encrypted browser transfer.
The app uses an isolated temporary HOME and bounds process lifetime.
It checks the application token and confirms the subject through the same-origin Access identity endpoint.
Its HTTP path does not forward authentication through redirects.
These are source observations, not a released Windows compatibility claim.

Current [Access docs](https://github.com/openclaw/openclaw/blob/0ab37d2048421fc9ea3906ec51c13a943032b6ef/docs/gateway/cloudflare-access.md)
separate browser, CLI and node authentication.
CLI edgeAuth can consume an exec SecretRef after browser login.
That is not Companion browser-login ownership.
The documented node service-token and public-route alternatives do not meet this goal's limits.

## Smallest source proposal

This is a proposal for separate product authority, not implemented code.

1. Add one per-Gateway browser-session owner in the native connection layer.
2. Use the maintained cloudflared browser flow; do not add an identity issuer or control service.
3. Validate issuer, audience, subject, expiry and exact HTTPS origin before credential use.
4. Protect helper files and handoff state with Windows user ACLs.
5. Qualify secure Windows credential storage and signed helper packaging.
6. Apply the same app session to both sockets and each Gateway HTTP consumer.
7. Keep Gateway credentials and device keys separate from the Access assertion.
8. Refresh through one session owner; cancel stale sign-in attempts and prevent cross-account reuse.
9. Reuse existing connection records, pairing and local permission controls.
10. Add authorized console discovery through its existing owner, without a second customer registry.

The transport repair should precede console convenience work.
A manual Gateway locator can prove authentication without claiming full customer onboarding.
Do not implement only a socket header or put browser assertions in launch URLs.
Do not change customer Access policies, WARP accounts or default app settings for this path.
Every upstream issue, comment, PR or contribution needs Samuel's explicit per-contribution approval.

## Required proof before support

Use Windows 11 x64 with exact signed Companion and helper versions.
Prove Access HTTP admission, Gateway identity, device pairing and selected permissions.
Prove media metadata, images, files and avatars through the same app session.
Prove expiry recovery, restart, reboot, sign-out and account switching.
Deny wrong origin, issuer, audience, tenant, device and stale sign-in completion.
Verify active-session and reconnect revocation within an agreed bound.
Retain these as open gates until actual-PC evidence exists.

## Platform source boundary

The customer module already supports email_code and arcforge.
The role's identity assertion accepted only email_code at Platform base 4688f493ce70f099fc222946114e86b8cd40cdf1.
The bounded role repair accepts those two declared modes.
It changes no customer declaration, allowlist, role, device grant or provider setting.
It does not resolve the older customer runtime pin, isolated restore gaps or native Windows transport.
Keep those activation gates open.
