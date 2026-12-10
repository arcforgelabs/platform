# Hosted Keycloak failover rehearsal

This stack creates exactly two Sydney Linode 4 GB instances and a separate
Cloudflare tunnel at `keycloak-ha-rehearsal.arcforge.au`. Only the synthetic
realm and its assets are public. The gateway can administer the two hosts over
pinned SSH. Keycloak uses certificate-verified JDBC to the existing development
branch `arcforge-keycloak/keycloak-pg18-rehearsal`.

Use the ordinary hardware operator route on `prod-forge-gateway` and record
the installation, resource changes and verification in the deployment journal.
Install the reviewed gateway-runner role, then verify the
`platform-keycloak-rehearsal-recovery.timer` installation. The job refuses paid
work if its recovery timer is off.

Follow [Bootstrap](../bootstrap/README.md) to create the stack state bucket and
install its encrypted state passphrase. Mint the R2 state-bucket object writer
and the Arc Forge zone DNS and tunnel writer via `mint-token`. Mint a Linode
child with `linodes:read_write` and `firewall:read_write` via
`linode-mint-token`. Place these in `apply/keycloak-rehearsal.env`. Give the
credentials enough life to reconcile the lease after a gateway outage. Revoke
the short-lived provider credentials after verification.

Create a short-lived user-defined role on the rehearsal branch with no inherited
grants. Create the `keycloak_ha_rehearsal` schema and grant `USAGE, CREATE` only
on that schema, using the username part before its branch suffix for the SQL
grant. Send one JSON object with `username` and `password` on the standard input
of `sudo -n platform-keycloak-rehearsal stage`. The job consumes the staged
login within one hour and removes its copy on completion or recovery.

Run `sudo -n platform-keycloak-rehearsal run JOURNAL FULL_MAIN_SHA` from the
same operator route. The job verifies the current Sydney hourly rate and
requires room for 24 billable hours per host within US$2. The active job runs
under systemd with a 45-minute time limit. On retryable cleanup failures the
recovery timer reconciles every five minutes, including after reboot. Linode
bills stopped VMs until deletion. Keep the deploy journal open and verify the
cleanup receipt with `sudo -n platform-keycloak-rehearsal status`.

The probe signs in through node A, verifies both connectors carry traffic,
waits for Linode's API to show node A offline, then checks the issuer, signing
keys, existing refresh token, existing browser cookie and a fresh PKCE sign-in
through B. The receipt includes the Linode IDs and elapsed times. A verified
cleanup receipt means the two Linodes, firewall, tunnel and DNS entry are gone
and the stack is reconciled. Drop the dedicated rehearsal schema and revoke
its PlanetScale login after the run.

Run the focused tests without provider credentials from the repository root.

```sh
tofu -chdir=tofu/keycloak-rehearsal init -backend=false -input=false -lockfile=readonly
tofu -chdir=tofu/keycloak-rehearsal validate
tofu -chdir=tofu/keycloak-rehearsal test
python3 -I scripts/keycloak/test-rehearsal-runner.py
```
