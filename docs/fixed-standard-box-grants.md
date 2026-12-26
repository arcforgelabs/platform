# Fixed standard-box grants

No fixed grant is enabled by default. A console order cannot
select this route. The gateway role defaults to an empty
`platform_fixed_grant_slots` list. For an approved deployment, that list
names each requested `grant_id` and `box`; the role enables a per-slot systemd timer. It first runs after one minute
and retries ten minutes after each attempt ends, including after contention
or failure. The timer starts again after reboot. No Stripe is used. Legacy fixed grants
do not require a Console runner token.

A Staff box request is an intake record, not a grant approval. A current Staff
admin submits it at `POST /api/staff/box-build-requests` with the normal Staff
session. Intake needs no fresh key check or sign-in timestamp. The old
`/api/staff/high/box-build-requests` route no longer accepts intake. Other
protected Staff actions keep their fresh-key check.

A request has an ID, account, recipient, agent name, requester and timestamp.
The Console saves
it as **Awaiting review** without making an order or contacting Stripe. A
retry of the same request ID and details returns the existing record. Do not
treat intake as proof of a reserved slot or a running box.

For a Staff request, use its request ID as the grant UUID, add
`"staff_request": true` to the reviewed grant, and name exactly one slot.
Match the submitted account, owner and agent name. The runner uses its
existing Console service identity to bind that request to the reviewed box
before any provider write. A missing or conflicting request stops the build.
The Console cannot select the slot or authorize spending. Keep the
`staff_request` flag and slot unchanged on retries. The runner reports
**Ready** only after verification and the durable ledger completion.
Apply the Console schema and deploy the Worker before enabling a Staff grant.

Legacy grants use Linode `g6-standard-2` with no inventory build line.
A single-slot Staff grant can also use Vultr `vx1-g-2c-8g-120s`.
For a first computer, create the canonical account file with only that
reviewed b-prefixed cloud slot. Its grant identifies the first box even
after removal. Do not create a placeholder order or another computer.
For Vultr, place `build: "team-cloud"` immediately after the inventory
`grant` line. Omit the inventory `plan` line. The reviewed grant pins the
Sydney default (2 vCPU, 8 GB RAM, 120 GB NVMe). Include the firewall
group and the separate 40 GB high-performance worktree volume in the
plan review. Provider backups stay disabled. A different default, size
or region requires a new review. This does not change runner canary support.

### Preview a Staff cloud plan

For this route only, set `staff_cloud: true` on the reviewed timer pair.
The service uses the verified installed gateway snapshot, with the current
customer inventory. The installed grant must match the grant on main.
The paid order cut, legacy grants and signed handoffs keep their own routes.

1. Review one Staff grant with `active: false`, `preview_only: true`,
   `quotes: {}`, a positive monthly ceiling, a short validity window and
   an open Deploy tracker. Add `console_listed: false` below the
   slot’s build line to keep it out of Console during review. Install through the attended gateway role.
2. The timer checks ownership, slot history, the inventory and the actual
   one-box plan. It posts counts, fixed plan facts and the complete change
   digest to the private tracker. It removes the preview plan, skips Staff
   admission, reservation, apply and setup. Completed previews are recorded
   by grant contents and installed version. The plan can initialize the
   box state workspace. It cannot purchase a server.
3. Independently review pricing, all resources and the receipt. For a
   purchase, review a second change setting `preview_only: false`,
   `active: true` and the exact quote below. Remove `console_listed: false`. Keep the same request and
   slot. Install that revision through the attended route. A fresh plan
   must match the digest before the runner can reserve or apply anything.
   A changed plan requires a fresh inactive review. Withdraw the pair
   when complete.

Review these together before activation:

- The open tracker issue has the `deploy` label and a separate body line
  `<!-- fixed-grant:UUID -->` containing the grant's actual UUID.
- The reviewed main tree contains the canonical customer inventory slot
  and a matching `config/fixed-grants/<UUID>.json`. The file fields are
  `id`, `account`, `recipient` (Keycloak owner UUID), `active` (boolean),
  `starts` and `expires` (Unix seconds, exclusive expiry), `slots` (fixed box
  IDs to agent names), `plan` (one of the IDs above), `deploy` (issue number), and
  `monthly_usd_cents` (total monthly ceiling).
- Each entry in `quotes` is keyed by slot and contains the independently
  priced total `monthly_usd_cents` and `changes_sha256`. Hash the UTF-8
  bytes of Python's `json.dumps(plan["resource_changes"], sort_keys=True,
  separators=(",", ":"))`. Review all billable resources and terms; the
  runner verifies the digest and ceiling, not the accuracy of the quote.
  Do not commit plan output or credentials.

An unresolved reservation blocks another apply. Reconcile provider and box
state against the journal; do not clear or delete the ledger to retry.
Expiry prevents new provisioning. It does not destroy running infrastructure.

### Fixed grants assigned outside the gateway

The optional `write_owner` field selects the writer named in the reviewed
grant. Omitted fields keep the gateway owner. The gateway refuses any
explicit value other than `prod-forge-gateway` before opening the deploy
record, planning, reserving the slot or calling a provider. This applies
to both the timer and the signed handoff path.

The gateway compares the grant in its installed checkout against the
grant fetched separately at the exact reviewed main commit. Either copy
can refuse gateway ownership. Missing, invalid or different grant data
stops the run. The reviewed grant does not replace files in the installed
checkout.

Before assigning a slot to an independent writer, verify this refusal on
the installed gateway, reconcile any earlier attempt, and confirm no
gateway write is in flight for that grant or slot. Keep the grant out of
the gateway's timer inventory. The field only excludes the gateway.
Independent writer admission and provider credentials require their own
reviewed runtime configuration.

Before rolling back to a gateway build that predates this check, stop new
work on the independent writer, withdraw its write access, and reconcile
any in-flight or uncertain effects. Keep gateway admission for the slot
closed until that handoff is verified.

For a selected pair, inspect `systemctl status platform-fixed-grant@UUID-BOX.timer`
for the next attempt and `journalctl -u platform-fixed-grant@UUID-BOX.service`
for runner outcomes. Timer activation alone is not provisioning success.
Remove the pair from the reviewed list and apply the role to stop future
attempts. Withdrawal does not interrupt an operation already in progress.

## Signed runner handoff

A reviewed Staff grant can set `"runner_handoff": true` to require the
gateway's root-only `platform-order-runner claim-grant` entry point. The
ordinary grant timer cannot run that grant. Installing this code does not
enroll a caller, expose a remote command, or create an active lease.

The entry point reads a bounded JSON object from stdin. The object has
base64 `body` and `signature` fields. The signature is an OpenSSH Ed25519
signature over the exact body bytes in namespace `arcforge-staff-grant-v1`.
The body has `audience` (`prod-forge-gateway`), `runner`, `grant_id`, `box`,
`source` (reviewed commit), `changes_sha256` (reviewed quote digest),
`generation`, `not_before`, and `expires`. Times are Unix seconds. The
lease lasts at most five minutes. Expiry is exclusive.

The gateway checks the current lease and pinned public key from a root-owned
private record at `/etc/arcforge/platform/staff-runner-claims/<grant UUID>.json`.
The record has a `claim` object matching the signed body and a `public_key`
string of the form `ssh-ed25519 <base64>`. The lease publisher must use
monotonically increasing generations. It replaces or withdraws the record
under an exclusive lock on
`/var/lib/platform-order-runner/staff-runner-claim-<grant UUID>.lock`.
The gateway holds that same lock during admission to a write and while the
admitted call runs. A call already in progress can finish. The next write
requires a current lease. If a claim expires after reservation, the gateway
holds the original effect for reconciliation.

The reviewed grant, quote, Owner, one-slot plan and provider reservations
still apply. The publisher and the transport allowed to call this entry
point need production owner review and a separate Deploy before use.
