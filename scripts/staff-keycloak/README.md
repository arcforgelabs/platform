# scripts/staff-keycloak

> For Linode SSO, consult the [Cloudflare Access change record and recovery steps](../../security/runbooks/linode-sso-access.md) before using the historical Keycloak instructions below.

Tools for the staff Keycloak and Linode single sign-on. Run
them on prod-forge-gateway. None prints a secret or takes one in argv.

The gateway-runner role installs each one root-owned in `/usr/local/sbin`
(`platform_mint_scripts`), so an operator runs it with `sudo <command>`, the
name in brackets below. It never runs a file an operator can change.

| Script | What it does |
|---|---|
| `fetch-admin-client.sh` (`staff-keycloak-fetch-client`) | Once, inside the host's SSH window: copies the bootstrap admin client from the host (SSH on the tailnet) into `apply/staff-keycloak.env` |
| `status.sh` (`staff-keycloak-status`) | Read only, inside the host's SSH window: units, the end of the keycloak journal and PostgreSQL log, memory and disk; drops any line that sets a password or secret |
| `kc_admin.py` (`staff-keycloak-admin`) | `enrol` (15-minute passkey link by email), `keys`, `delete-key` (lost YubiKey; refuses the last key); `test-email` (Keycloak's themed test email to the signed-in admin); `--realm master` for admins; `lock-down` |
| `lock-down.sh` (`staff-keycloak-lock-down`) | Once, after the first realm apply: deletes the bootstrap client, removes it from both env files, shreds the gateway's SSH key |
| `admin-token.py` (`staff-keycloak-admin-token`) | Before each later apply or `kc_admin.py` job: a 15-minute admin token from a YubiKey device sign-in. `--clear` removes it |
| `restore-drill-r2` (not installed: run on workstation-01) | Restore drill from R2: copies the sealed file that `platform-staff-keycloak fetch-sealed` put on the gateway, opens it with the YubiKey (PIN and touch) into tmpfs, restores it into a throwaway PostgreSQL container with no network, prints counts only, then shreds the folder (`tofu/staff-keycloak-host` README, Restore drill from R2) |
| `linode_sso.py` (`staff-keycloak-linode-sso`) | Linode step D. `status` is read only. Each write needs `--go <decision card>` |

## Linode step D: one go from Samuel per row

Use a short-lived token with account read/write in
`/etc/arcforge/secrets/platform/linode-sso.token` (root 0600), from the
Linode parent in OpenBao (#244): `linode-mint-token mint
platform-linode-sso-<date> --account-write --expiry 12h --token-file
/etc/arcforge/secrets/platform/linode-sso.token` on the gateway, after one
staff-approve approval. Revoke it after each step (`revoke … --token-file …`). Write a journal for each row.

| # | Change | Command | Undo |
|---|---|---|---|
| 0 | none (read) | `linode_sso.py status` | – |
| 1 | One emergency user `breakglass-1` (Samuel, 27 Oct 2026: one user, no GitHub, no time code): Samuel made it in Cloud Manager on 27 Oct 2026 (Deploy #323), role `account_admin`, email identity@arcforge.au, login method Google (identity@ is Tier 0: YubiKeys only, Advanced Protection, no codes). Linode keeps no password or time code for it. Google session length for the Tier 0 org unit is short, so no identity@ session stays open | – | delete the user |
| 2 | IDP configuration, `enabled` true, `enforce` false | `linode_sso.py create --certs certs.json --go <card>` | `DELETE /v4/iam/idp-configs/<id>` |
| 3 | SSO-required users: Samuel only. He signs in from a private window on the tailnet: Keycloak page, YubiKey prompt | `linode_sso.py include <samuel's username> --go <card>` | `linode_sso.py include --go <card>` (no username: empty list) |
| 4 | SSO exceptions: the emergency user. Samuel proves it signs in with identity@ Google | `linode_sso.py exclude breakglass-1 --go <card>` | `exclude` again with the old list |
| 5 | `enforce` true | `linode_sso.py enforce --emergency-proven breakglass-1 --go <card>` | `linode_sso.py rollback --go <card>` |

`certs.json`: the public `saml_signing_certificates` output, which an operator reads with
`sudo -n platform-tofu list-outputs tofu/staff-keycloak` (plain `tofu output -json` is
root only, `docs/gateway-access.md`). Write it as JSON, by key id:
`{"<kid>": {"status": "ACTIVE", "priority": 100, "certificate": "MII…"}}`, and check the
certificate against the realm's public SAML descriptor (`saml_metadata_url`).

After step 5, prove twice more: `breakglass-1` still signs in with identity@
Google (Linode documents that excluded users keep their own login method; this
setup is not yet proven), and the Google button no longer opens Samuel's own
user. If `breakglass-1` cannot sign in, run `rollback` at once.
