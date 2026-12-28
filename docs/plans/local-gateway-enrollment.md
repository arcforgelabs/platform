# Local Gateway enrollment

The pairing pilot appears in [issue #1580](https://github.com/arcforgelabs/platform/issues/1580). This plan follows the [design review](https://github.com/arcforgelabs/platform/pull/1581).

## Customer choice

The Create agent page offers **Cloud** and **Local** and keeps the agent name when switching. Cloud uses the managed purchase flow. Local pairs a Gateway the account Owner runs on Linux. The main Agents Cards and List views read the account's existing paired entries alongside its Cloud agents.

Local enrollment currently requires an existing Arc Forge account with an Owner. It does not make a new customer account. Decide separately whether a Local-only account or subscription tier should be available to new signups; do not manufacture a paid order or grant to get past this boundary.

## Pair and list

An account Owner creates a five-minute pairing request from the authenticated console. On the Linux machine, the OpenClaw service user runs the downloaded helper. It first requires a successful local `openclaw gateway status --require-rpc`, then creates or reuses a private Ed25519 key in `~/.arcforge-local/connector.pem` and signs the account, pairing ID, and display name. The personalized download checks the selected Linux or Docker environment and writes a signed confirmation file. The Owner selects it in the same authenticated account and returns to Agents. Never select a key or token file. The existing command-line invocation without a build argument still prints its proof. The Worker rechecks the Owner role, verifies the signature, and atomically accepts the pairing once. One active Gateway cannot reuse another pairing's public key.

Local pairings stay separate from managed boxes. Account members can see the entry. **Pause remote access** keeps the pairing. **Remove from Console** asks the Owner to confirm before revoking the account record. It leaves the local agent and its files on the computer. No local service can restore a revoked pairing.

### Start and reconnect automatically

For an existing, enrolled Linux Podman installation, run the [startup guide](../../scripts/local-agent/README.md) once on its host. If the computer sleeps or the network goes down, let the local services reconnect. Leave the agent in the Console. Check the same browser profile after the card returns to **Ready**.

## Open in browser

The console stack keeps the named pilot at its original resource addresses. Each additional entry in `local_gateways` maps an enrollment UUID to an existing account and Owner email. Each gets one exact address, `<pairing-id>-local.arcforge.space`, in the same DNS zone as Cloud agents. Its own Cloudflare Access app protects that address. The Worker checks the Access app's audience, matches the Owner and reads the current account role before it admits a browser. A Workers VPC Service fixes the private origin to port 18789 on the home tunnel's loopback interface. The tunnel has no public ingress.

Cloud and Local agent addresses share a browser site. The Worker blocks foreign origins on Local requests and strips Gateway response cookies, site-data reset headers and cross-origin access grants. The first pilot uses the account Owner’s own Gateway. Check real cookie scope, direct-link denial and cross-origin reads, writes and chat upgrades in both directions between the Local and Cloud hosts before expanding access.

The Owner enables or pauses access on the card. Each change advances a revision. An older card cannot supersede a newer decision. A signed local RPC report and a separate Worker probe of the private tunnel's `/readyz` must both be fresh. Reports for a previous revision cannot restore a paused route. Open redirects from the card only while both checks are fresh. The card removes Open when its server-supplied freshness expires, even if updates stop arriving, and keeps the last good check in view.

The Worker terminates both sides of the chat WebSocket. It stops forwarding at a fixed deadline at most 25 seconds from the start of admission. Every later upgrade passes Access and the live Platform grant check again. This puts the cutoff at the trusted edge. A reconnect continues to use OpenClaw's own dashboard and Gateway authentication.

### Multiple Gateways on one computer

Use a separate Linux guest or isolated container for each Gateway, with a private network namespace, persistent service home and its own connector. Two processes sharing loopback port 18789 or a home directory do not provide isolation. Keep updates and backups under the current host owner. Record the running release and take a consistent snapshot before updating. Test recovery on a private copy with outbound delivery disabled and keep a single writer when rolling back.

Each additional route uses its own tunnel, Access applications, readiness token and Worker service binding. Its report file needs `enrollment` alongside `report_id` and `report_secret`. The helper derives the report path from that exact UUID. The original pilot keeps the unsuffixed path and two-field file. Never distribute the credentials map to a host. The existing pilot approval and sealed handoff authorize only the named pilot. Further routes require reviewed admission and per-enrollment delivery before live use.

This flow connects an existing installation. The resource values in Create agent are planning estimates for a dedicated guest. Automatic provisioning, measured capacity gates, managed updates and verified restores are still required before moving a managed box.

### Pilot setup and acceptance

Enable the two Local pilot operator permissions in the reviewed inventory for the Local pilot rollout. Set `platform_local_pilot_operator_enabled` to `true` for its gateway. The named staging and handoff commands still use their existing approvals.

1. Apply the additive migration to the active console database through the approved console route. Provision the exact pilot address from reviewed source. Use the console stack's sensitive output to place the tunnel token and report token in private files through the approved secret channel. The report file holds only `report_id` and `report_secret`.
2. Start the dedicated bound tunnel in WSL2 with QUIC. Keep OpenClaw on loopback port 18789. Add the exact HTTPS pilot origin to the Gateway's allowed Control UI origins and trust only the exact loopback proxy address. The Worker rebuilds forwarding headers using the Cloudflare edge address so the Gateway recognizes remote clients. Keep Gateway authentication and device admission enabled and confirm the local desktop works.
3. Schedule the shipped `arcforge-local-ready.mjs` with the same Linux service user and OpenClaw CLI profile that paired the Gateway. Run it every 15 seconds with the account ID, pairing ID and absolute path to the report file. Use the existing local pairing key.
4. Enable remote access on the paired card. From another network, use **Open** and verify sign-in, chat, an attachment and reconnect after a socket lease ends. Confirm the private service supports WebSocket upgrades and the active socket stops within 60 seconds after pause, role removal or account removal of the pairing. Test direct URL denial, tunnel loss, sleep and wake. Verify the local desktop continues to work.

The pilot input uses compact JSON with the fields `account`, `id` and `owner`, in that order. Review the exact existing pairing and Owner with the plan. The `place-key` validator is scoped to the console plan and apply files. Use the fixed operator slots `1166 order-replace-key-local-pilot-plan` and `1166 order-replace-key-local-pilot-apply` once the reviewed runner is installed. Send the same one-line input to both slots through the approved operator session. The slots only write `TF_VAR_self_hosted_pilot` in their respective console files. For rollback, pause access and verify that the stored remote grant cleared. Then place `null` in both slots and apply the reviewed removal plan. Review the exact Console credential rotation plan before applying it. It names the account groups for Tunnel and Workers VPC and the zone groups for arcforge.space. Use a private handoff for the two credentials the PC uses. A local Workers fixture exercises the socket upgrade, relay and cutoff. The hosted test still needs to prove the Cloudflare path and reconnect behavior.

### Sealed handoff for Cato

After the pilot apply, open an Arc/Haven approval sitting that names the exact pairing and active installed SHA. Send `sitting - - | 1580 console-local-pilot-handoff <pairing-id> <full-main-SHA>` as one operator command. Wait for the designated approver to complete the private YubiKey prompt. Then run the exact `1580 console-local-pilot-handoff <pairing-id> <full-main-SHA>` command in the foreground and save its standard output to a private file. The job checks the pairing in the Console output and seals only its two connector credentials to the active keychain YubiKey.

While signed in as the configured Owner, get the pilot's `connectorPublicKey` from `GET /api/accounts/<account>/local-gateways`. Use the keychain YubiKey to decrypt the bundle. Pipe the decrypted bytes directly to `python3 scripts/workstation/cato-inkling/receive-browser-pilot.py ACCOUNT PAIRING_ID CONNECTOR_PUBLIC_KEY` as the `arcforge-local-pilot` user. The receiver compares both IDs and the local Ed25519 key to the account record before placing the files together in the private pairing profile. An existing delivery requires a separate rotation.

After verifying the local Gateway and the paused browser route, start the dedicated QUIC tunnel and readiness timer as described above. The existing OpenClaw authentication and device approval still apply when the Owner opens Cato.

## Explicit exclusions

- No Arc Forge SSH, shell, desktop, fleet identity, update, support, or backup authority.
- No remote configuration of Gateway authentication.
- No state export, migration, managed host reservation, checkout or Stripe call.
- No claim that pairing verifies legal ownership or host integrity.

## Verification

The Worker boundary tests use Miniflare D1 and generated Ed25519 keys. They cover member write denial, owner challenge creation, expired/foreign challenge rejection, race-safe single use, member read, Owner disconnect, and replay rejection. Console build and focused Worker tests are required before the PR is ready. A synthetic test does not prove installation or execution on Arc.

## Release and live proof

The pairing proof in #1580 uses the pilot Owner’s Windows PC and existing account. The usable pilot adds the main Agents card, Open in browser and connection status. Opt-in telemetry and managed migration follow separately.

### First Reply Test

Place the single additional enrollment in the two private Console environment
files through `place-key plan/console.env TF_VAR_local_gateways` and
`place-key apply/console.env TF_VAR_local_gateways`. Use the existing private
hardware operator and Staff approval for each placement. Supply compact JSON
on stdin with the enrollment as the only key and its account and owner fields
in that order. Never put the Owner address in a tracked variables file.
Do not replace an existing map. This setting has no access to the original
pilot. Pair the isolated Linux container first. Verify that the signed confirmation,
the Owner’s Local list and the reviewed entry all name the same enrollment.
Stop if any other entry is affected. Review the plan for one new Local route
and its Console bindings. Keep access paused through the initial checks.

After the reviewed gateway role and Console apply, use Samuel’s hardware SSH
session and the installed Staff approval for this one delivery.

```
sudo -n /usr/local/sbin/platform-role-direct first-reply-handoff FULL_SHA first-reply-2819-delivery
sudo -n /usr/local/sbin/platform-role-direct status first-reply-2819-delivery
```

Capture only the armored ciphertext in a private file. Compare the active
source and journal first. Only a recorded `no-handoff` permits a fresh attempt
with a new approval. Reconcile any missing receipt or partial transfer.
Do not copy the pilot credentials. Decrypt with the keychain YubiKey directly
into the isolated service user’s installer. Check the account, enrollment
and connector public key against the signed-in Owner view before placing
the tunnel token and three-field report file. Reject an existing delivery.
Keep the Gateway on loopback and require normal OpenClaw authentication.
Verify denial before enabling, then test the exact host and a fresh reply.
Pause access and verify denial and socket closure. Remove the two fixture slots only after checking that no other routes use them
through a separately reviewed cleanup and retire its handoff
once the trial ends.
