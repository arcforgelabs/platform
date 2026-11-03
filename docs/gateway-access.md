# Gateway access for agents

Read this before you plan any step on prod-forge-gateway, and before you ask
Samuel for anything there.

## The rule

There is no sudo password on the gateway, and there is no root shell.

- Each operator account (today only `samuel`, `ansible/inventory/hosts.yml`)
  has a locked password (`password: "!"`, `tasks/operators.yml`) and one SSH
  key.
- sudo lets an operator run a fixed list of commands, with `NOPASSWD`, and
  nothing else. The owner of that list is
  [`sudoers-operators.j2`](../ansible/roles/gateway-runner/templates/sudoers-operators.j2)
  with `platform_mint_scripts` in
  [`defaults/main.yml`](../ansible/roles/gateway-runner/defaults/main.yml).
  Read the list there; do not trust a copy.
- Any other command makes sudo ask for a password. **That password does not
  exist.** Samuel cannot type it, and Bitwarden does not hold it. Never ask him
  for it, and never write a step that needs it.

Use `sudo -n <command>` so that a command off the list fails at once instead
of waiting at a prompt.

## What an operator can run

At the time of writing (check the owner files above):

| Form | Use |
|---|---|
| `sudo -n platform-tofu plan tofu/<stack>` | Plan from any checkout |
| `sudo -n platform-tofu apply tofu/<stack>` | Apply a copy of merged `main`. It shows the plan and asks yes or no |
| `sudo -n platform-tofu destroy-target tofu/<stack> <address>` | Delete one resource; it stops unless the plan is exactly that one delete |
| `sudo -n platform-tofu new-state-key tofu/<stack>` | Print a new encrypted state passphrase file |
| `sudo -n platform-tofu list-outputs tofu/<stack>` | Read the stack's outputs (addresses, IDs). Each sensitive output shows as `<sensitive>` |
| `sudo -n <script> ...` for each `platform_mint_scripts` entry | Mint or place a key (`mint-token`, `b2-mint-key`, `linode-mint-token`, `place-key`, ...), run a role or job (`platform-role-self`, `platform-openbao`, `platform-wazuh`, `platform-workstation`, `platform-customer-gateway`, `platform-staff-keycloak`), staff Keycloak jobs |

These forms are root only, and **no operator can run them**:
`platform-tofu tofu ...` (any tofu command, for example `-var`, `-replace`,
`-refresh-only`, `state rm`, `init -migrate-state`), `platform-tofu output`
(`-json`, every value), a
shell (`sh -c`, `bash -c`), and a script by its path in a checkout.

## When a step needs something off the list

Put the change in code. Do not ask for a password.

1. **A one-off or a drill:** a variable default, a `count` switch or a new
   resource in the stack, merged by a pull request, then a plain
   `platform-tofu apply`. Switch it back with a second pull request and a
   second plain apply, so `main` always says what is live.
2. **A new kind of root job:** a new `platform_mint_scripts` entry or a new
   `platform-tofu` form in the gateway-runner role, merged, then installed with
   `sudo -n platform-role-self <main commit>` (a live change: Deploy record and
   Samuel's go).
3. **An output value:** `sudo -n platform-tofu list-outputs tofu/<stack>`
   for a value that is not sensitive. A sensitive value (a key) never comes to
   an operator: a mint script reads it with `platform-tofu output` as root.

If a README or script tells you to run a root-only form or to send a sudo
password, it is stale. Do not run it; follow the routes above and fix the
README in your pull request. Open work: platform#608.

## What Samuel does by hand

Samuel only approves. Ask for these steps, all in one message, with a direct
link and the click steps:

| Step | When |
|---|---|
| A typed go line that names the step (and the commit) | Every live change, with its Deploy record (`docs/tracking.md`) |
| identity@ Google sign-in with his YubiKey on workstation-01 | A one-hour Google token for a GCP stack (`scripts/gcp/place-token`) |
| YubiKey PIN at the window that `yubikey-pin-window` opens | The Linode parent key (`scripts/linode/with-parent`) |
| Bitwarden unlock on workstation-01 | A key read by `bitwarden-guard` that is not in OpenBao yet |
| YubiKey sign-in and a typed `yes` in the window that `scripts/openbao/staff-approve.sh` opens | Each `mint-token` run: it reads the Cloudflare master from OpenBao once (platform#221) |
| A provider console click (for example **Copy** on a new Tailscale OAuth client) | Only where the provider has no API; `scripts/gateway/place-copied` then moves it with no paste |
