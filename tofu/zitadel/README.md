# Zitadel stack

One sign-in for Arc Forge customers (platform#170). Zitadel is the identity
provider. Cloudflare Access uses it as the login method on each customer's
claw, and the customer portal uses it too. A person signs in once and opens
every claw their organisation has.

```text
person -> Zitadel: passkey, or password + second factor (forced)
       -> Cloudflare Access login method "Arc Forge sign-in" (OIDC, PKCE)
       -> <name>.arcforge.space, for a customer file with login: zitadel
       -> customer portal (own public repo, later): its own OIDC app here
```

| Resource | What it is |
|---|---|
| `zitadel_default_login_policy.default` | No self-registration (accounts start from zero), forced second factor or passkey, no skip of setup, unknown names give no hint. |
| `zitadel_default_lockout_policy.default` | Lock after 5 wrong passwords or codes. |
| `zitadel_default_password_complexity_policy.default` | At least 12 characters. |
| `zitadel_org.arcforge` | Arc Forge's own organisation. It owns the project. |
| `zitadel_project.claws` | `Arc Forge claws`. A person with no role, or an organisation with no grant, cannot finish a sign-in. |
| `zitadel_project_role.role` | `claw.admin`, `claw.user`, `support`. |
| `zitadel_action.groups_claim` and its two triggers | `actions/groupsClaim.js`: copies every role the person holds into one flat `groups` claim, so each claw's Access policy is one static rule (`groups` contains `claw:<name>`) and the console needs no Cloudflare key (platform#172). It runs for Arc Forge's own organisation; `tofu/customers` adds it to each customer organisation. |
| `zitadel_application_oidc.cloudflare_access` | The app Access signs in through. It returns only to `steep-queen-0096.cloudflareaccess.com`. User info inside the ID token is on, or Access gets no email. |
| `cloudflare_zero_trust_access_identity_provider.zitadel` | `Arc Forge sign-in`. `tofu/customers` finds it by name for `login: zitadel`. |
| `zitadel_application_oidc.portal` | Only when `portal_hostname` is set. |

The portal address is console.arcforge.au (Samuel, 26 Oct 2026). It is a
new customer console, not the old Arc Forge Console destroyed on 25 Oct.

When a customer organisation adds a Microsoft (Entra ID) login: leave
"Email verified" off and turn off automatic linking by email, so a stranger's
Entra tenant cannot claim one of our accounts by its email (nOAuth;
platform#175).

Do not depend on SCIM: Zitadel's SCIM is inbound only and in preview, and
it cannot push to Cloudflare Access. Access reads the `groups` claim at each
sign-in instead (platform#175).

Customer organisations, their grants and their first admin come from the
customer files, in a later change to `tofu/customers`.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/zitadel.env` | `TF_VAR_zitadel_domain`. `TF_VAR_zitadel_key_json`: key of Zitadel service user `platform-tofu`. `CLOUDFLARE_API_TOKEN`: Access Identity Providers Read. `AWS_*`: Item Read on `arcforge-platform-tfstate-zitadel` only. |
| `apply/zitadel.env` | The same Zitadel names. `CLOUDFLARE_API_TOKEN`: Access Identity Providers Write. `AWS_*`: Item Write on the state bucket only. |

Zitadel has one key for both: a Zitadel service user with a read-only role
cannot plan the instance policies. The key never leaves the gateway.

The state holds both apps' client secrets, so the stack is `main` in
`platform_plan_stacks`: it is never planned from a pull request.

## Apply

First apply, by Deploy record, from the gateway:

1. Apply `tofu/bootstrap` for the `zitadel` state bucket (`state_stacks`).
2. Confirm the instance's data region is Australia in the Zitadel Customer
   Portal (Zitadel's help says a region choice may need Pro; Zitadel Cloud sets
   the region when the instance is made, and it cannot change later;
   platform#175). If the test instance is elsewhere, make a new instance in
   Australia and use that one.
3. Samuel, in the Zitadel console (needs his sign-in): make service user
   `platform-tofu`, give it the instance role `IAM_OWNER`, add a JSON key.
   He pastes the key into the gateway over SSH stdin; it is never printed.
4. `platform-tofu new-state-key tofu/zitadel`; mint the two Cloudflare
   tokens and write the two env files.
5. Add `zitadel: main` to `platform_plan_stacks` and `zitadel` to
   `platform_apply_stacks`, and `tofu/zitadel` to `PLAN_STACKS_MAIN` and
   `APPLY_STACKS` in `.github/workflows/plan.yml`. Run the role.
6. `platform-tofu apply tofu/zitadel`. Read the plan: three policies, one
   organisation, one project, three roles, one app, one Access method.
7. Check the `groups` claim on the Zitadel test before seats are built:
   a test person with role `claw:test` signs in through Access, and
   `https://steep-queen-0096.cloudflareaccess.com/cdn-cgi/access/get-identity`
   shows `groups` with `claw:test`.
8. Gate: a test person in a test organisation signs in with a passkey and
   opens a test claw with no second prompt. A person with no role is refused.

## Way back

Customer files keep `login: email_code` until the gate passes. Destroying
the stack removes the Access login method and the Zitadel apps; Zitadel's
own defaults come back.

## Tests

```bash
tofu -chdir=tofu/zitadel init -backend=false && tofu -chdir=tofu/zitadel test
```

`.github/workflows/zitadel-test.yml` runs it on each pull request that
touches this stack.
