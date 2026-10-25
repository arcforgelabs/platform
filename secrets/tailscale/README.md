# Tailscale write credential (SOPS)

This directory holds the **write** OAuth client for the Tailscale policy stack,
encrypted with SOPS to **YubiKey age recipients only** (no gateway host key,
no paper key, no software age key). See
[`docs/tailscale-iac-yubikey-design.md`](../../docs/tailscale-iac-yubikey-design.md)
§3.3 and `scripts/tailscale/check-sops-yubikey-only`.

| File | Status |
|---|---|
| `write-oauth.sops.yaml` | Created by Samuel on the workstation after OAuth client mint; not committed until encrypted |

Expected decrypted shape (never commit plaintext):

```yaml
client_id: tskey-client-…
client_secret: tskey-client-…
```

The **read-only** client lives in Bitwarden Secrets Manager (machine account),
not here.
