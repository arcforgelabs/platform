# Apply receipt schema (R1)

Written on the workstation at mint/apply time. Pushed to Grafana Cloud with a
write-only logs token. **Never** stored on or proxied through
`prod-forge-gateway`.

```json
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "<hex of saved tfplan>",
  "commit": "<git sha applied>",
  "target": "tofu/tailscale",
  "token_minted_at": "<RFC3339 UTC>",
  "token_expires_at": "<RFC3339 UTC>",
  "operator": "<samuel@…>",
  "signature_present": true
}
```

Matcher (`match-receipt-to-audit.py`) requires exactly one config-audit
**policy update** event whose hash equals `plan_sha256` inside the token
window. Extra policy / DNS / settings events in that window → alert.
