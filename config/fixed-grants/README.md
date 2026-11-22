# Fixed standard-box grants

This directory contains no enabled grant by default. A console order cannot
select this route. The gateway role defaults to an empty
`platform_fixed_grant_slots` list. For an approved deployment, that list
names each requested `grant_id` and `box`; the role starts the installed
order runner after releasing the role lock. No Stripe or console token is used.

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
