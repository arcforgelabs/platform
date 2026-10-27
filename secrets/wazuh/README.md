# Wazuh secrets (platform#185)

SOPS files, encrypted to the gateway and the people keys (`.sops.yaml`). The `wazuh-manager` Ansible role decrypts them on prod-forge-gateway and writes root 0600 files on `wazuh-1`. A file that does not exist yet turns its part off. The role merges the keys of every `cloud-audit*.sops.yaml` file it lists, so each owner encrypts a new file with the public recipients only and needs no YubiKey tap.

| File | Keys | Made by |
|---|---|---|
| `cloud-audit.sops.yaml` | `linode_enabled`, `linode_token` (account and events read only, 90 days); until it has its own file, `cloudflare_enabled`, `cloudflare_token` (audit logs read), `cloudflare_tofu_actor_ids`, `cloudflare_retired_token_ids` (`id@YYYY-MM-DD`) | Samuel mints the Linode token in the console; an agent encrypts it (`sops --encrypt`, value on stdin) and opens a pull request |
| `cloud-audit-tailscale.sops.yaml` | `tailscale_enabled`, `tailscale_client_id`, `tailscale_client_secret` (`logs:configuration:read` only) | Samuel makes the client in the Tailscale console and clicks Copy; `scripts/wazuh/encrypt-tailscale-audit-client` checks its scope, encrypts it and clears the clipboard; an agent opens the pull request |
| `cloud-audit-cloudflare.sops.yaml` | the Cloudflare keys above, if the edge thread keeps them apart | the Cloudflare edge thread |
| `break-glass/dashboard.sops.yaml` | `admin`, `wazuh_wui`: the first-boot passwords. People only (the three YubiKeys); the gateway and the role cannot open it | `sudo platform-wazuh seal <main commit>` on the gateway reads them from `wazuh-1` and encrypts them; an agent opens the pull request, then runs `platform-wazuh shred` |
| `r2-archive.sops.yaml` | `access_key_id`, `secret_access_key` | `scripts/cloudflare/mint-token` on the gateway: bucket `arcforge-wazuh-archive` only, object write, wazuh-1's address only |

Never in OpenBao: the Wazuh `admin` and `wazuh-wui` passwords (above, people keys only), the Grafana Cloud break-glass login, `bao-1`'s monitoring keys. No Bitwarden and no paper copy for machine logins (Samuel, 27 Oct 2026); paper comes later, with the offsite place.
