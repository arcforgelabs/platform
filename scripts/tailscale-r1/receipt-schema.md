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
  "operator": "<samuel@…>"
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
```

`ssh-keygen -Y verify` namespace `tailscale-acl-apply`. Missing signature = fail.
`token_expires_at - token_minted_at` must be **≤ 1 hour** (Tailscale OAuth
access-token lifetime) — a validly signed longer window is rejected.
`signature_present: true` is not verification. `push-receipt-grafana` includes
the signature blob in the Loki line. `GRAFANA_LOKI_SCOPES=logs:write` is an
operator-declared marker, not a live Access Policy proof.
