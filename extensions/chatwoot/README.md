# Platform Chatwoot channel

This receive-only OpenClaw SDK plugin runs in the dedicated local Support Lab
gateway. It handles the live staff side of an existing verified conversation.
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

## Scope

This is a local adapter for trusted synthetic sessions, tied to the
Support Lab gateway and its SQLite binding registry. It needs the Platform
bridge. The dashboard remains a staff surface and the staff names identify
Chatwoot senders, not independent OpenClaw logins. Only text is mirrored.
No production endpoint or deployment settings are included.
