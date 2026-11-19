# Local Gateway enrollment (first release)

**Status:** implementation candidate; not deployed. Follow-on to [the design review](https://github.com/arcforgelabs/platform/pull/1581) and [issue #1580](https://github.com/arcforgelabs/platform/issues/1580).

## Customer choice

The Create agent page offers **Cloud (Recommended)** and **Local**. Cloud keeps the existing tier and managed-box purchase flow. Local pairs a Gateway the customer already runs on Linux. Pairing does not purchase, provision, back up, move, open remotely, or manage the machine.

Local enrollment currently requires an existing Arc Forge account with an Owner. It does not make a new customer account. Decide separately whether a Local-only account or subscription tier should be available to new signups; do not manufacture a paid order or grant to get past this boundary.

## Pair and list

An account Owner creates a five-minute pairing request from the authenticated console. On the Linux machine, the OpenClaw service user runs the downloaded helper. It first requires a successful local `openclaw gateway status --require-rpc`, then creates or reuses a private Ed25519 key in `~/.arcforge-local/connector.pem` and signs the account, pairing ID, and display name. The Owner submits the public proof through the same authenticated account. The Worker rechecks the Owner role, verifies the signature, and atomically accepts the pairing once. One active Gateway cannot reuse another pairing's public key.

Local pairings are stored separately from managed boxes. Account members can read the paired name; only Owners can pair or disconnect. A Local entry is labelled **Paired**, not Online or Healthy: this first cut has no heartbeat. Disconnect revokes the Arc Forge registry entry only. It does not touch the local Gateway, its data, its network access, or any Cloudflare configuration.

## Explicit exclusions

- No browser **Open** link or remote network route.
- No Arc Forge SSH, shell, desktop, fleet identity, update, support, or backup authority.
- No remote configuration of Gateway authentication.
- No state export, migration, managed host reservation, checkout or Stripe call.
- No claim that pairing verifies legal ownership or host integrity.

## Verification

The Worker boundary tests use Miniflare D1 and generated Ed25519 keys. They cover member write denial, owner challenge creation, expired/foreign challenge rejection, race-safe single use, member read, Owner disconnect, and replay rejection. Console build and focused Worker tests are required before the PR is ready. A synthetic test does not prove installation or execution on Arc.

## Release and live proof

Before the real Arc Gateway is enrolled, merge the reviewed source, apply the D1 migration through the admitted production route, deploy the matching console bundle with a Deploy record, and confirm the deployed build hash. Then pair `prod-arc-haven` from the `deploy` service account after checking the exact helper hash against reviewed source. Verify the Arc entry appears as **Paired** in the intended account, that its local Gateway still answers RPC, and that the existing local access is unchanged. Do not claim remote access; it is not part of this first release.
