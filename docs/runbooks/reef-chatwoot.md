# Request Reef channel diagnostics in Chatwoot

Use the existing Console API inbox and a conversation opened by the signed-in
customer for Reef. Keep HMAC verification on. Do not use an anonymous
website conversation, email, a forwarded message or a private note.

In Chatwoot Settings, use Canned Responses to add the shortcut
`reefchannels` for the pilot. Replace `PILOT_ID` with the exact box ID from the private Reef record before saving this line.

```text
{{agent.name}} asks to check channel connections on PILOT_ID for 15 minutes to find missed replies. No messages or SSH access. Chat #{{conversation.id}}
```

In the assigned conversation, use the standard slash menu. Check the agent
name, number and reason before sending. If variables did not expand, stop.
Only send this when the reason is accurate. Removing the shortcut stops its
appearance in the menu. It cannot cancel an existing grant.

The signed-in customer acts in the synced Console ticket. A typed reply
cannot grant access. The request must still be the latest message, less than
15 minutes old and tied to the verified contact. An authorised customer may
approve once or decline and send a reply. A fresh request is needed after a
later reply. The permission lasts up to 15 minutes from approval.

Staff use the existing channel check. Keep results out of chat. The customer
can revoke in the ticket or Settings → Agents. Confirm the end in Activity
and on the Staff view. If the bridge is unavailable, use Console to revoke.
A closed ticket does not itself cancel an active grant. SSH stays separate.

## Appearance

Use the normal Chatwoot inbox and composer. The Console ticket inherits the
Arc Forge theme. For an existing Arc Forge website inbox, use the stock
widget colour setting `#ff5530` (Electric). The SDK follows system dark mode
and uses the Arc Forge support label. The website widget has no grant
controls. Changing its colour is a separate inbox setting.

## Rollout

Verify the saved reply and the decline, approve, revoke and expiry paths
with the pilot customer before expanding. Check that a changed contact
blocks approval. If the request display fails, remove the shortcut and
roll back the Console bundle through its normal release. No data migration
is required. End any remaining grant in Console.
