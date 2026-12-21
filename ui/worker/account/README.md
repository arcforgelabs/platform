# Console V0 Account

Use [contract revision 1](https://github.com/arcforgelabs/platform/blob/dd722eae/docs/handover/console-v0/CONTRACTS.md). These adapters are staged for integration. A merge does not enable a service or prove a live deployment.

## Release order

1. Access registers [0049](0049.sql) and [Postgres policy 25](25-policy.sql) together after the preceding slots. Include the D1 checksum and the equivalent Postgres schema. Keep the account policy for preferences and system access for delivery jobs. Apply on disposable fixtures before rollout. The customer route derives the recipient from the verified identity.
2. The release owner registers `preferences(enabled)` and `sessionActivity(source)` inside the authenticated Worker router with the existing write protections. Advertise only verified features in `me.accountFeatures[accountId]`. The optional fields are `preferences`, `activity.agents` (visible IDs and names), `creationKeys` for contact forms without a loaded list, and the Billing-provided `plan` label. Ticket lists advertise their own receipt support. Disable flags before removing any adapter.
3. Bind Activity to the authorized metadata projection. Require an account-unique Console session ID, exact inventory generation, increasing sequence, deletion markers, retention deadline and finite running lease. Keep removal markers through the replay window. A pre-collapsed source may omit sequence. Reject unverified identity attribution, raw titles, tool input and messages. Supply an explicit permission for session history in addition to inventory visibility. Stop ingestion and expire the projection on rollback. Retention, search policy and disposable gateway coverage must be approved before collecting customer history.
4. Verify identity actions against the target realm. Check fresh sign-in, the requested subject before any action, cancellation, current device, last usable method and return to the original user. The callback cannot undo a change already accepted by a different identity provider session. Confirm password, passkey, security key, authenticator, recovery code, provider link and session controls before advertising them. Verify rename permissions and stale edits. The existing name check cannot serialize two simultaneous provider writes.

## Delivery

- Use a system connection scoped by the job's account argument. Schedule bounded batches outside the write freeze only after approval. Resolve current recipients, exact resource grants, incident state, verified email and bounce suppression again on every dispatch. Permanent suppression, an unavailable directory and a transient lookup error must remain distinguishable. Never use display names as identities.
- Supply `noticeJobs` with a trusted audience resolver for agent readiness, failed backups and billing. Use the producer's stable event ID and resolve its current account and target. Use `incidentMail` with current Access and Gateways scopes for each eligible recipient and computer. It consumes Signals occurrences. Signals retains ownership of Inbox read and dismissal state.
- Pass the optional notice services to `flushChatwootInbound` with an approved account and activation timestamp. Rotate through accounts without duplicating provider polls. Console staff replies and public synced replies share the canonical message history. The worker skips diagnostic invitations. Run each lane's drain on subsequent ticks, including after a restart. Mail receives only the opaque delivery key, category and verified address. Use a category template linking back through sign-in. Mandatory security mail is independent.
- Call `reviewNotices` in an authorized internal job to inspect up to 100 oldest exceptions per account. Check the opaque key with the provider before considering any follow-up. An in-flight, uncertain or dead entry does not authorize a resend. Preserve receipts across rollback and disable both publishing and dispatch.

## Support

Use account ticket lists, thread paging, customer replies and conditional resolve or reopen. A repeated request ID belongs to the same account and customer. Use it only for an identical submission. The optional title model receives allowlisted symptom words with no tools. Unavailable or invalid inference stores a generic title. Keep uploads and downloads disabled until verified quarantine, scanning, retention, requester checks and provider transfer are available.

Use the [existing bridge](../../../tofu/console/README.md#chatwoot-cloud-ticket-bridge) and the [Reef consent runbook](../../../docs/runbooks/reef-chatwoot.md). Before any recovery, authorized staff can read `GET /api/staff/tickets/chatwoot-recovery?account=<account>&ticket=<ticket>` on the reviewed release. Record only the status and configuration result in private evidence.

| Result          | Next check                                                                                                |
| --------------- | --------------------------------------------------------------------------------------------------------- |
| `no_record`     | Verify provisioning at creation and search the existing inbox for a prior receipt. No automatic backfill. |
| `queued`        | Check provisioning configuration and the scheduled worker before considering any send.                    |
| `check_receipt` | Reconcile the existing attempt with the provider. Do not retry on a missing response.                     |
| `linked`        | Inspect the existing link, message delivery and signed inbound webhook separately.                        |
| `blocked`       | Verify destination ownership through the existing review flow.                                            |

The configuration flag cannot prove a working provider, a valid secret or a registered webhook. Keep staff notes private. Only the signed-in customer can act on a current consent request. Verify decline, grant, revocation and expiry separately from delivery. Live settings, messages and pilot checks require the release owner's approval.
