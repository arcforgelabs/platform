# Local agent services

The Console build contains the web client and authenticated API. It does not provision the private services, enroll a machine or collect session history. Use the production build. The synthetic browser preview uses fixtures.

The optional [agent_services variable](agent-services.tf) takes private Worker service names. Each configured service must expose its RPC methods on its default Worker entry point and accept calls only from the trusted Console. Unset fields add no bindings. Enable the corresponding customer accounts and verify live directory access before testing.

| Field | Binding | Required service |
| --- | --- | --- |
| inventory | ARC_FORGE_INVENTORY | Delegate admitted and inspect to [inventoryService](../../ui/worker/gateways/inventory-access.ts) with the live directory, registry, grant resolver, independent enrollment pins and authenticated reverse connector. Verify [connector requirements](../../ui/worker/gateways/connector-runtime.md). Both read switches and one eligible customer membership are required. |
| activity | ARC_FORGE_ACTIVITY | Implement [permission and observations](../../ui/worker/account/activity-binding.ts) with the authorized metadata projection. Bind both to the viewer, account and revision. Change the revision when membership, session rights, targets or grants change. Honor [retention and attribution requirements](../../ui/worker/account/README.md). Never send message text, session keys or raw tool inputs. |
| grants | ARC_FORGE_GRANTS | Implement manages(account) and the [GrantPolicy methods](../../ui/worker/pg/member-grants.ts). Return false only for legacy accounts. Fail on uncertainty. Apply the member_grants migration and verify that the connector and activity provider enforce the same committed assignments and revoke active access. |

## Before admitting live customers

1. Use an enrolled disposable local machine with two sibling agents and a separate viewer. Check that the picker lists only permitted agents, machine plugins match both siblings, and workspace skills follow the selection. Disconnect the machine and confirm fresh reads are denied.
2. Verify Activity against an authorized session. Check member and agent filters, counts, pagination and active status. End the running lease and confirm the active indication clears. Revoke history access during a read and verify the response contains no history. A missing projection must leave session history unavailable.
3. Verify the manager can edit a local computer assignment. Check the sibling agents together, stale revisions, blocked edits by a member and actual access after revocation. Confirm the gateway enforces changes before admitting the account. Removing membership through versioned grants remains unavailable.
4. For rollback, disable reads and revoke outstanding leases first. Keep the grants service enforcing current assignments until access has been reconciled with the previous policy. Removing it prematurely can restore legacy access.

The mock plan checks names and wiring. It cannot attest to any live service or enrollment.
