# Local Gateway enrollment

The pairing pilot appears in [issue #1580](https://github.com/arcforgelabs/platform/issues/1580). This plan follows the [design review](https://github.com/arcforgelabs/platform/pull/1581).

## Customer choice

The Create agent page offers **Cloud** and **Local**. Cloud uses the managed purchase flow. Local pairs a Gateway the account Owner runs on Linux. The main Agents Cards and List views read the account's existing paired entries alongside its Cloud agents.

Local enrollment currently requires an existing Arc Forge account with an Owner. It does not make a new customer account. Decide separately whether a Local-only account or subscription tier should be available to new signups; do not manufacture a paid order or grant to get past this boundary.

## Pair and list

An account Owner creates a five-minute pairing request from the authenticated console. On the Linux machine, the OpenClaw service user runs the downloaded helper. It first requires a successful local `openclaw gateway status --require-rpc`, then creates or reuses a private Ed25519 key in `~/.arcforge-local/connector.pem` and signs the account, pairing ID, and display name. The Owner submits the public proof through the same authenticated account. The Worker rechecks the Owner role, verifies the signature, and atomically accepts the pairing once. One active Gateway cannot reuse another pairing's public key.

Local pairings stay separate from managed boxes. Account members can see the entry. Owners can pair or disconnect. Disconnect revokes the account record and blocks new remote access.

## Open in browser

The console stack can provision one named pilot from an existing account, pairing ID and Owner. The pilot needs a DNS zone separate from the console and Cloud dashboards. Cloudflare Access protects its public Worker address. The Worker checks the Access app's audience, matches the Owner and reads the current account role before it admits a browser. A Workers VPC Service fixes the private origin to port 18789 on the home tunnel's loopback interface. The tunnel has no public ingress.

The Owner enables or pauses access on the card. Each change advances a revision. An older card cannot supersede a newer decision. A signed local RPC report and a separate Worker probe of the private tunnel's `/readyz` must both be fresh. Reports for a previous revision cannot restore a paused route. Open in browser redirects from the card only while both checks are fresh. The card removes Open when its server-supplied freshness expires, even if updates stop arriving, and keeps the last good check in view.

The Worker terminates both sides of the chat WebSocket. It stops forwarding at a fixed deadline at most 25 seconds from the start of admission. Every later upgrade passes Access and the live Platform grant check again. This puts the cutoff at the trusted edge. A reconnect continues to use OpenClaw's own dashboard and Gateway authentication.

### Pilot setup and acceptance

1. Apply the additive migration to the active console database through the approved console route. Provision the isolated pilot binding from reviewed source. Use the console stack's sensitive output to place the tunnel token and report token in private files through the approved secret channel. The report file holds only `report_id` and `report_secret`.
2. Start the dedicated bound tunnel in WSL2 with QUIC. Keep OpenClaw on loopback port 18789. Add the exact HTTPS pilot origin to the Gateway's allowed Control UI origins and trust only the exact loopback proxy address. The Worker rebuilds forwarding headers using the Cloudflare edge address so the Gateway recognizes remote clients. Keep Gateway authentication and device admission enabled and confirm the local desktop works.
3. Schedule the shipped `arcforge-local-ready.mjs` with the same Linux service user and OpenClaw CLI profile that paired the Gateway. Run it every 15 seconds with the account ID, pairing ID and absolute path to the report file. Use the existing local pairing key.
4. Enable remote access on the paired card. From another network, use **Open in browser** and verify sign-in, chat, an attachment and reconnect after a socket lease ends. Confirm the private service supports WebSocket upgrades and the active socket stops within 60 seconds after pause, role removal or Disconnect. Test direct URL denial, tunnel loss, sleep and wake. Verify the local desktop continues to work.

Keep the pilot binding unset until the operator authorizes the hosted tests. The console gateway needs an admitted way to set the pilot input and deliver the two scoped credentials to the paired machine. Apply through the existing console job once the isolated zone and credential handoff are in place. Workers VPC is a beta service. A local Worker fixture exercises the socket upgrade, relay and cutoff. The hosted test still needs to prove the Cloudflare path and reconnect behavior.

## Explicit exclusions

- No Arc Forge SSH, shell, desktop, fleet identity, update, support, or backup authority.
- No remote configuration of Gateway authentication.
- No state export, migration, managed host reservation, checkout or Stripe call.
- No claim that pairing verifies legal ownership or host integrity.

## Verification

The Worker boundary tests use Miniflare D1 and generated Ed25519 keys. They cover member write denial, owner challenge creation, expired/foreign challenge rejection, race-safe single use, member read, Owner disconnect, and replay rejection. Console build and focused Worker tests are required before the PR is ready. A synthetic test does not prove installation or execution on Arc.

## Release and live proof

The pairing proof in #1580 uses the pilot Owner’s Windows PC and existing account. The usable pilot adds the main Agents card, Open in browser and connection status. Opt-in telemetry and managed migration follow separately.
