# Wazuh secrets (platform#185)

SOPS files, encrypted to the gateway and the people keys (`.sops.yaml`). The `wazuh-manager` Ansible role decrypts them on prod-forge-gateway and writes root 0600 files on `wazuh-1`. A file that does not exist yet turns its part off.

| File | Keys | Made by |
|---|---|---|
| `cloud-audit.sops.yaml` | `linode_enabled`, `linode_token` (account and events read only, 90 days); `cloudflare_enabled`, `cloudflare_token` (audit logs read), `cloudflare_tofu_actor_ids`, `cloudflare_retired_token_ids` (`id@YYYY-MM-DD`); `tailscale_enabled`, `tailscale_client_id`, `tailscale_client_secret` (`logs:configuration:read`) | Samuel mints the Linode token and Tailscale client in the consoles; an agent encrypts them on the gateway (`sops --encrypt`, value on stdin) and opens a pull request |
| `r2-archive.sops.yaml` | `access_key_id`, `secret_access_key` | `scripts/cloudflare/mint-token` on the gateway: bucket `arcforge-wazuh-archive` only, object write, wazuh-1's address only |

Never here: the Wazuh `admin` and `wazuh-wui` passwords (Bitwarden and paper only), the Grafana Cloud break-glass login, `bao-1`'s monitoring keys.
