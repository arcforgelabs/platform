# Apply receipt schema (R1)

Written on the workstation at mint/apply time. Pushed to Grafana Cloud with a
**write-only** logs token (`logs:write` only). **Never** on
`prod-forge-gateway` / `prod-forge-gateway-*`.

```json
{
  "schema": "arcforge.tailscale.apply_receipt/v1",
  "plan_sha256": "<hex of saved tfplan>",
  "policy_sha256": "<sha256 of canonical policy at commit>",
  "commit": "<git sha applied>",
  "target": "tofu/tailscale",
  "token_minted_at": "<RFC3339 UTC>",
  "token_expires_at": "<RFC3339 UTC>",
  "operator": "<samuel@…>"
}
```

Detached SSH signature (separate file) over:

```
plan_sha256=…
commit=…
target=tofu/tailscale
policy_sha256=…
```

Verified with `ssh-keygen -Y verify` (`match-receipt-to-audit.py
--signature … --allowed-signers …`). **`signature_present: true` is not
verification** and is rejected as sole proof.
