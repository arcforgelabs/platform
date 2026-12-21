# Arc Forge console V0

All six sessions can start against [revision 1](CONTRACTS.md). The planning branch contains documentation and synthetic examples. Start each implementation from current main in a separate worktree.

1. Open [the six session briefs](Arc-Forge-sessions.md) and copy one numbered section into each chat. Each brief links to the same immutable contract snapshot.
2. Download [the interactive build plan](Arc-Forge-V0.html) and open it locally. Choose **Build plan → Session briefs** for copy buttons. Select any of the 21 product areas to see the owner and acceptance criteria.
3. Read [the internal types](contracts.ts) and [example messages](examples.ts). Use local adapters until the producer is available. Resolve a missing dependency through the contract owner rather than changing a sibling’s files.

| Session | Suggested branch | Owns | First delivery |
| --- | --- | --- | --- |
| 1 · Access | codex/v0-access | #1909, #2391 | Grant comparison and scoped reads |
| 2 · Gateways | codex/v0-gateways | #2390, #814, #2372 | Exact agent discovery and placement |
| 3 · Signals | codex/v0-signals | #2389, #2393 | Health and write decisions |
| 4 · Customize | codex/v0-customize | #2385, #2398 | Scoped inventory and revision checks |
| 5 · Billing | codex/v0-billing | #2380, #2395 | Reconciliation, quotes and verified order events |
| 6 · Account | codex/v0-account | #2392, #2396, #2397, #2431 | Authorised activity and delivery recipients |

## Integration

The [release lead](https://github.com/arcforgelabs/platform/issues/2399) owns shared route registration, navigation, connector transport changes, merge order and live release checks. Keep each PR buildable. Follow repository bundle rules. Resolve generated conflicts by rebuilding from combined source. Access assigns schema migrations. Keep #2056 with its existing owner. The six sessions do not need to wait for the earlier console deployment.

- First join Access and Gateways. Prove filtered inventory, a revoked user and a shared host.
- Join Signals and Customize. Reject stale work at enqueue and execution. Check the unaffected sibling.
- Join Billing and Gateways. Reconcile a duplicate payment against one fulfilment. Join Signals and Account to prove that revoked recipients receive nothing.
- Record the tested commit, remaining blockers and rollback action for the pilot. Keep unverified capabilities off. Get separate operational approval before changing production, moving subscriptions or enabling collection.

Revision 1 freezes coordination boundaries for development. Native role support, provider cutover and deployment remain separate release decisions. Automatic restore and connector repair stay in V1.

## Support ownership

Reef owns #2278 Chatwoot sync, diagnostic and SSH enforcement, and live Reef verification. Staff keep stock Chatwoot. Consume #1534 controls only. No parallel bridge or grant implementation.

Before editing ui/worker/routes/tickets.ts, ui/worker/support-tickets.ts or ui/src/lib/support-api.ts, confirm the shared contract with Reef. Until then, work on customer components using existing APIs. Keep one Console ticket ID and numeric message IDs. Keep provider mapping behind the Worker.

Proposed handoff for Reef review — bind each retry key to the actor, ticket and payload. Reuse the accepted message ID on replay. Use opaque cursors with stable time and ID sorting. Map open and waiting to Open and closed to Resolved. Reject conflicting state revisions and refresh. Emit one durable public-reply event per accepted public message. Exclude private notes, consent and sync echoes.
