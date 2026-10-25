# Apply receipt schema (R1)

```json
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "<hex>",
  "policy_sha256": "<sha256 canonical policy at commit>",
  "commit": "<git sha>",
  "target": "tofu/tailscale",
  "token_minted_at": "<RFC3339 UTC>",
  "token_expires_at": "<RFC3339 UTC>",
  "mint_actor": "<exact OAuth mint actor id / loginName>",
  "operator": "<samuel@…>  // human attribution only — not identity"
}
```

Detached SSH signature (mandatory) over:

```
plan_sha256=…
commit=…
target=tofu/tailscale
policy_sha256=…
token_minted_at=…
token_expires_at=…
mint_actor=…
```

`mint_actor` is **required in the signed message** (Rig r17 #4). It must equal
the audit event's stable actor identity (`loginName` / `login` / `id` /
`name`) for mint↔receipt matching. **Never** fall back to unsigned
`operator`, and **never** use `displayName` as actor identity.

`ssh-keygen -Y verify` namespace `tailscale-acl-apply`. Missing signature = fail.
`token_expires_at - token_minted_at` must be **≤ 1 hour** (Tailscale OAuth
access-token lifetime) — a validly signed longer window is rejected.
`signature_present: true` is not verification. `push-receipt-grafana` includes
the signature blob in the Loki line. `GRAFANA_LOKI_SCOPES=logs:write` is an
operator-declared marker, not a live Access Policy proof.

## `plan_sha256` ↔ `policy_sha256` (#135 requirement)

The relay verifies `policy_sha256` against `--policy-at-commit` (and requires
exactly one in-window audit event whose `new` hashes to that value). It does
**not** recompute `plan_sha256` from plan bytes (those are not on the relay).
**#135 (write path) must bind `plan_sha256` → the same policy object that
produces `policy_sha256`** before signing — a receipt whose plan hash does not
correspond to the signed policy is a write-path defect, not an R1 scanner
gap.

## Delivery to the relay (Ark 12)

Copy signed receipts **workstation → relay over the OpenSSH admin path**
(the single named admin source → `tcp:22` on the relay). **Never via the
gateway**, never through Vector/HEC or any gateway-held credential.

On the relay, land each `*.receipt.json` (+ sibling `.sig` and `.policy.json`)
in `--receipts-dir` (e.g. `/var/lib/arcforge/r1/receipts/`). That directory
must be **not writable by vector** (separate owner/mode from the setgid
stream-events dump). The trust anchor `--allowed-signers` is a separate
root-owned path, never under the receipts tree.

## Matching (Ark outcome 5)

`scan-unmatched-audit` / `match-receipt-to-audit` require **exactly one**
in-window policy update whose `new` hashes to `policy_sha256`. Zero matches
after window+lag → alert; more than one → alert (ambiguous).
