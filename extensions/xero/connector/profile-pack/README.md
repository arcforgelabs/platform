# Profile Packs

A **profile pack** is the per-organisation injection layer for the Xero
connector: payment terms, approval thresholds, tax-code conventions, the
BAS frozen-period boundary, and supplier→account→tax mappings. The connector
reads a pack to draft bills, code transactions, and enforce compliance for the
one organisation its connection is pinned to.

**Packs hold business-sensitive data and live in a PRIVATE repo** (e.g.
`arc-forge-finances/accounting/orgs/<key>/`). This directory ships **templates
only** — never a real org's pack.

## Pack layout (in the private repo)
```
accounting/orgs/<key>/
  company-profile.md   # compliance front-matter + pointer to the full profile
  ap-policy.json       # payment terms, approval, tax backstops, frozen_before
  finance-rules.json   # supplier→contact/account/tax mappings, dedup, conventions
  evidence/            # source-document inbox + attachments audit/manifest
```

## Scaffold a pack
```
xero org onboard --pack-path ~/repos/arc-forge-finances/accounting/orgs/<key> [--label "<Name>"]
```
This scaffolds missing pack files and prints the auth and snapshot steps. It
never adds a second Xero connection: each installation holds one connection,
and another organisation runs its own installation. Commands take the pack by
path (for example `--ap-policy <pack>/ap-policy.json`); point `XERO_FINANCE_RULES`
at the pack's `finance-rules.json` to use its mappings.

## Consumed by
- `xero ap draft-bill --ap-policy <pack>/ap-policy.json` — pack-derived due date
  (terms → DueDate, since the API does not default it), approval routing, and the
  frozen-period guard.
- `xero evidence audit` / `attach-batch` — the `evidence/` inbox + manifest.
- Finance-rules resolution (account/tax/contact) via `finance-rules.json`.

## ap-policy.json
See `templates/ap-policy.template.json`. Payment-term types mirror Xero's
`PaymentTerms.Type`:
- `DAYSAFTERBILLDATE` — net N days from the bill date
- `DAYSAFTERBILLMONTH` — N days after the end of the bill's month
- `OFCURRENTMONTH` — the Nth day of the bill's month
- `OFFOLLOWINGMONTH` — the Nth day of the following month
