# Hosted Keycloak failover rehearsal

This stack creates exactly two Sydney Linode 4 GB instances and a separate
Cloudflare tunnel at `keycloak-ha-rehearsal.arcforge.au`. Only the synthetic
realm and its assets are public. Both cloud firewalls drop all inbound traffic.
The gateway can administer the two hosts over pinned SSH through
`tag:keycloak-rehearsal`. Keycloak uses certificate-verified JDBC to the existing development
branch `arcforge-keycloak/keycloak-pg18-rehearsal`.

Use the ordinary hardware operator route on `prod-forge-gateway` and record
the installation, resource changes and verification in the deployment journal.
Set `platform_keycloak_rehearsal_enabled: true` for `prod-forge-gateway`
in reviewed inventory. Install the reviewed gateway-runner role, then verify the
`platform-keycloak-rehearsal-recovery.timer` installation. The job refuses paid
work if its recovery timer is off.

Follow [Bootstrap](../bootstrap/README.md) to mint and revoke its temporary
apply token. Run `sudo -n platform-tofu apply tofu/bootstrap FULL_MAIN_SHA --keycloak-rehearsal-bucket-only`
to create the rehearsal state bucket. Review the saved plan and confirm the
single bucket. Rerun the same command to verify the bucket is present.
Use `platform-stack-setup state-key keycloak-rehearsal FULL_MAIN_SHA` to make
the encrypted passphrase and follow the review and install path in Bootstrap.
Use `platform-stack-setup keys keycloak-rehearsal FULL_MAIN_SHA` for the R2,
DNS, and tunnel credentials. Add a read-only Linode child for planning and one
with `linodes:read_write`, `firewall:read_write`, and `events:read_only` for apply and cleanup via
`linode-mint-token`. Revoke the temporary credentials after verification.
Apply the reviewed `tofu/tailscale` policy before provisioning. Use a temporary
Tailscale OAuth client restricted to `tag:keycloak-rehearsal` and Auth Keys.
Place the client in the rehearsal stack's protected plan and apply files via
`place-key` as `TF_VAR_tailscale_oauth_client`. The stack creates one-hour,
single-use ephemeral join keys for both guests.

Run `sudo -n platform-keycloak-rehearsal plan JOURNAL FULL_MAIN_SHA` to save
the encrypted create plan and print the resource list, plan digest and Sydney
rate. Independently review this receipt before proceeding. The plan expires in
one hour. The paid job verifies the same plan digest and rate before creating
resources.

Create a short-lived user-defined role on the rehearsal branch with no inherited
grants. Create the `keycloak_ha_rehearsal` schema and grant `USAGE, CREATE` only
on that schema, using the username part before its branch suffix for the SQL
grant. Send one JSON object with `username` and `password` on the standard input
of `sudo -n platform-keycloak-rehearsal stage`. The job consumes the staged
login within one hour and removes its copy on completion or recovery.

Run `sudo -n platform-keycloak-rehearsal run JOURNAL FULL_MAIN_SHA PLAN_ID`
from the same operator route. The job verifies the branch version and schema
grants before sending the login to the Linodes. The active job runs under
systemd with a 45-minute time limit. The recovery timer retries every five
minutes, including after reboot. Linode bills stopped VMs until deletion. Keep
the deploy journal open and verify the cleanup receipt with
`sudo -n platform-keycloak-rehearsal status`.

The probe signs in through node A, verifies both connectors carry traffic,
waits for Linode's API to show node A offline, then checks the issuer, signing
keys, existing refresh token, existing browser cookie and a fresh PKCE sign-in
through B. The receipt includes the Linode IDs and elapsed times. A verified
cloud cleanup receipt means the two Linodes, their firewalls, the tunnel,
and the DNS entry are gone and the stack is reconciled. Check the two exact
`tailnet_devices_to_verify` names in the [Tailscale Machines console](https://console.tailscale.com/admin/machines)
after the Linodes are gone. Record when both ephemeral devices have disappeared
in the deployment journal. The gateway's local peer list can be stale, so
the runner leaves device verification to the operator. Drop the dedicated
rehearsal schema and revoke its PlanetScale login after the run.

Run the focused tests without provider credentials from the repository root.

```sh
tofu -chdir=tofu/keycloak-rehearsal init -backend=false -input=false -lockfile=readonly
tofu -chdir=tofu/keycloak-rehearsal validate
tofu -chdir=tofu/keycloak-rehearsal test
python3 -I scripts/keycloak/test-rehearsal-runner.py
```
