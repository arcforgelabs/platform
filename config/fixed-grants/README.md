# Fixed standard-box grants

This directory contains no enabled grant by default. A console order cannot
select this route. The gateway role defaults to an empty
`platform_fixed_grant_slots` list. For an approved deployment, that list
names each requested `grant_id` and `box`; the role enables a per-slot systemd timer. It first runs after one minute
and retries ten minutes after each attempt ends, including after contention
or failure. The timer starts again after reboot. No Stripe or console token is used.

Review these together before activation:

- The open tracker issue has the `deploy` label and a separate body line
  `<!-- fixed-grant:UUID -->` containing the grant's actual UUID.
- The reviewed main tree contains the canonical customer inventory slot
  and a matching `config/fixed-grants/<UUID>.json`. The file fields are
  `id`, `account`, `recipient` (Keycloak owner UUID), `active` (boolean),
  `starts` and `expires` (Unix seconds, exclusive expiry), `slots` (fixed box
  IDs to agent names), `plan` (g6-standard-2), `deploy` (issue number), and
  `monthly_usd_cents` (total monthly ceiling).
- Each entry in `quotes` is keyed by slot and contains the independently
  priced total `monthly_usd_cents` and `changes_sha256`. Hash the UTF-8
  bytes of Python's `json.dumps(plan["resource_changes"], sort_keys=True,
  separators=(",", ":"))`. Review all billable resources and terms; the
  runner verifies the digest and ceiling, not the accuracy of the quote.
  Do not commit plan output or credentials.

An unresolved reservation blocks another apply. Reconcile provider and box
state against the Deploy record; do not clear or delete the ledger to retry.
Expiry prevents new provisioning. It does not destroy running infrastructure.

For a selected pair, inspect `systemctl status platform-fixed-grant@UUID-BOX.timer`
for the next attempt and `journalctl -u platform-fixed-grant@UUID-BOX.service`
for runner outcomes. Timer activation alone is not provisioning success.
Remove the pair from the reviewed list and apply the role to stop future
attempts. Withdrawal does not interrupt an operation already in progress.
