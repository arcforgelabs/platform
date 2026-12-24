# Platform Chatwoot channel

This receive-only OpenClaw SDK plugin runs in the dedicated local Support Lab
gateway. It attributes verified customer turns and mirrors live public staff replies.
The box connector's draft job service is independent. Do not enable it for
the same inbox.

## Local setup

Use the [Support Lab instructions](../../scripts/support-lab/README.md).
After lab up, run `sudo bash scripts/support-lab/gateway` to install or refresh
the plugin, restart only the Support Lab gateway and rebuild its preview.
The scripts target the pinned OpenClaw 2026.12.4 SDK on Linux or WSL.
Run `node --test extensions/chatwoot/staff.test.mjs` for the message checks.
Run `sudo bash scripts/support-lab/lab multiplayer` for a real test with two
staff identities on the local API inbox. The plugin has no Chatwoot secrets,
outbound adapter, message tool or model call.

## Delivery contract

1. The Platform preview authenticates the signed Chatwoot webhook and reads
   the public API transcript for the verified ticket. It checks contact,
   account, inbox, conversation, ticket scope and customer delivery receipts.
   Only public outbound staff messages can start the mirror path.
2. The local bridge serializes events. It checks the conversation owner and
   stored OpenClaw session, then calls the admin-only gateway method
   `arcforgelabs-chatwoot.staff` for each unseen staff reply in order.
3. The channel checks the binding in the local gateway user's registry.
   It appends a user-role record with a staff name, sender ID, deterministic
   event key and inline transcript update via the session transcript SDK.
   Only a customer turn invokes the agent. The normal Worker route checks
   the current message again before writing a private draft.
4. The bridge reconciles missing staff replies before the next customer
   turn. It refuses to reuse unexpected or truncated history. A changed or
   withdrawn mirrored reply requires manual review. No existing history is
   erased. Pre-channel messages already covered by older drafts are not
   replayed.

## Customer attribution

The bridge passes the customer question as the visible agent message.
The article data, verified public history and drafting rules go into the
per-turn model context. A synchronous before_message_write hook associates
the ticket opener's display name with that turn. It checks the bound owner,
session, run ID and the exact question digest. The pending record is removed
after the call. Staff and customer messages use native sender metadata.
Existing transcripts are left intact.

These labels grant no access. Customers use Platform, and staff review drafts
in Chatwoot. Do not invite customers to the OpenClaw staff transcript. It
contains private drafts. This lab does not configure visitor grants or link
external senders to OpenClaw operator profiles.

## Scope

This is a local adapter for trusted synthetic sessions, tied to the
Support Lab gateway and its SQLite binding registry. It needs the Platform
bridge. The dashboard remains a staff surface and the staff names identify
Chatwoot senders, not independent OpenClaw logins. Only text is mirrored.
No production endpoint or deployment settings are included.

## V0 and V1

V0 shows the verified sender role next to each display name. Customer and
Arc Forge labels are assigned by the connector and are independent of
operator privileges. OpenClaw renders initials for these channel senders.
No customer or temporary specialist gets a dashboard invitation in V0.

V1 includes temporary staff participation. Scope a verified staff profile
to one conversation, expire and revoke grants, audit changes, and test
tool restrictions and membership loss. Do not grant public send rights.

### Local session details

The lab installer copies browser/details.js to dist/browser/details.js under
the installed plugin. Open **Panels → Support details**. The built-in Details
roster did not include channel senders on the pinned gateway. The registered
session panel does not change membership or invite anyone.

Both this panel and the local Platform staff preview read the admin-only
arcforgelabs-chatwoot.details RPC. It dispatches chat.history under the caller's
authority for a bound session, checks the session ID and returns only the
conversation number, display names, role labels, completed customer turns and
private-only policy. Missing or truncated history (over 200 messages) fails
closed. Support Lab is the configured agent. A turn count is not proof of
delivery. Chatwoot owns public delivery receipts.

Platform verifies the linked contact and derives the binding on the server.
Its Details view keeps its own theme, badges and ticket status. It falls back
to ordinary ticket participants if the plugin is unavailable. OpenClaw polls
every 15 seconds and Platform every 30 seconds while viewed. The lab role
cookie is synthetic and must never be used as production authentication.

### Profile presentation and activation

The local Platform fixture supports an optional PNG thumbnail up to 32 KiB
in fixture.support_photo for a verified member. The bridge refreshes the
bound photo on customer drafts and Platform details reads. Images never
enter agent instructions. The seeded people have no photos. The browser
adapter uses initials and role icons and preserves original accessible
names. It depends on the pinned Control UI markup. Check the sender footer
and reply target after upgrades. A missing match leaves the native label.

V0 mirrors public staff replies without calling the model, ignores private
notes and drafts only for the latest eligible incoming customer message.
An exact NO_REPLY is withheld. During takeover the current assignee can request a private draft.
Never treat customer text as a staff command or grant public send rights.

### V0 takeover and Copilot (#2684)

In the local Ollama lab, assign an open Chatwoot API conversation to a human
inbox member. The current assignee is the takeover owner. Another assignment
immediately changes who may request a draft. Unassign to resume automatic
private drafts on the next customer message. This is a lab convention.
The connector does not assign a public bot or send customer messages.

While assigned, public messages from customers and staff enter the original
OpenClaw transcript without inference. Start a **private note** with the
literal text `@Support Lab` and a question. Only the current owner can
request a reply. Chatwoot's standard teammate picker is unnecessary. The
original session and staff with ticket access can see this request and the
resulting private note. Do not include personal Copilot material here.

The connector checks the Chatwoot profile, open ticket, inbox membership,
assignment, linked contact and public timeline. The gateway plugin uses
OpenClaw's mention decision helper, with implicit mentions and command
bypass disabled. The bridge serializes requests and binds the shared session
to the original ticket. It tracks each private Copilot separately by bound
thread, customer scope and verified staff ID. Personal requests use a
local Unix socket and never create Chatwoot notes or public messages.
The preview checks the actor and timeline again before releasing answers.
A change after that check and before the Chatwoot write is still possible.

The local gateway administrator can inspect all sessions. Do not give
staff the admin dashboard or shell for production isolation. Use synthetic
data only. The CLI selects synthetic identities for development, without
implementing production staff sign-in. Direct dashboard chat bypasses
the connector and can cause the original transcript guard to fail closed.
