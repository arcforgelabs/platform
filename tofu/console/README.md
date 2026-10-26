# Console stack

The customer console at `console.arcforge.au` (platform#170, design
platform#172). The console code is public, in
[arcforgelabs/portal](https://github.com/arcforgelabs/portal). This stack
holds the parts that need our keys or customer data.

```text
person -> Cloudflare Access app "Customer console"
          (login method Arc Forge sign-in, from tofu/zitadel)
       -> Worker arcforge-console: checks Cf-Access-Jwt-Assertion
          against ACCESS_TEAM_DOMAIN/cdn-cgi/access/certs and ACCESS_AUD
       -> KV CLAWS, key "claws": the claws each person may open
```

| Resource | What it is |
|---|---|
| `cloudflare_zero_trust_access_policy.signed_in` | Allows anyone who signed in through `Arc Forge sign-in`. Zitadel refuses a person with no role, and the Worker shows each person only their own claws. |
| `cloudflare_zero_trust_access_application.console` | `console.arcforge.au`, that login method only, no chooser, 8 h. Zitadel cannot push removals to Access (no outbound SCIM), so a short session makes a removed role take effect at the next sign-in (platform#175). It exists before the address, so the console is never open. |
| `cloudflare_workers_kv_namespace.claws`, `cloudflare_workers_kv.claws` | Key `claws`: a JSON list of `{name, label, hostname, emails, email_domains, groups}`, one per `customers/*.yaml`. Names and staff addresses only; no secret, and no Arc Forge support address. |

## The Worker contract (v1)

| Name | Kind | Value |
|---|---|---|
| `arcforge-console` | Worker script | Built from arcforgelabs/portal, static assets from `./dist`. |
| `ACCESS_TEAM_DOMAIN` | plain var | Output `access_team_domain`. |
| `ACCESS_AUD` | plain var | Output `access_aud`. |
| `CLAWS` | KV binding | Output `claws_namespace_id`. |

v1 needs no secret. The seats step later adds secret `ZITADEL_SERVICE_KEY`
and var `ZITADEL_ISSUER`.

Not in this stack yet: the Worker script and the `console.arcforge.au`
custom domain. A later change adds them here (the pattern of
`tofu/docs-site`), with the portal build pinned by commit, so the deploy key
stays on the gateway and never goes to the public repo.

## Credentials

Names only, `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/console.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Read, Access Identity Providers Read, Workers KV Storage Read. `AWS_*`: Item Read on `arcforge-platform-tfstate-console` only. |
| `apply/console.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Write, Access Identity Providers Read, Workers KV Storage Write. `AWS_*`: Item Write on the state bucket only. |

The state holds staff addresses, so the stack is `main` in
`platform_plan_stacks`.

## Apply

After `tofu/zitadel` is applied (the plan fails until `Arc Forge sign-in`
exists), by Deploy record from the gateway: apply `tofu/bootstrap` for the
`console` state bucket, `platform-tofu new-state-key tofu/console`, mint the
two tokens, list the stack in the runner role and `plan.yml`, then
`platform-tofu apply tofu/console`.

## Tests

```bash
tofu -chdir=tofu/console init -backend=false && tofu -chdir=tofu/console test
```
