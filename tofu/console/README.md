# Console stack

The customer console at `console.arcforge.au` (platform#170, design
platform#172). The console code is public, in
[arcforgelabs/console](https://github.com/arcforgelabs/console). This stack
holds the parts that need our keys or customer data.

```text
person -> Cloudflare Access app "Customer console"
          (login method Arc Forge sign-in, from tofu/keycloak)
       -> Worker arcforge-console: checks Cf-Access-Jwt-Assertion
          against ACCESS_TEAM_DOMAIN/cdn-cgi/access/certs and ACCESS_AUD
       -> KV CLAWS, key "claws": the claws each person may open
```

| Resource | What it is |
|---|---|
| `cloudflare_zero_trust_access_policy.signed_in` | Allows anyone who signed in through `Arc Forge sign-in`. Nobody can register in the Keycloak realm, and the Worker shows each person only their own claws. |
| `cloudflare_zero_trust_access_application.console` | `console.arcforge.au`, that login method only, no chooser, 8 h. Keycloak cannot push removals to Access (no outbound SCIM), so a short session makes a removed role take effect at the next sign-in (platform#175). It exists before the address, so the console is never open. |
| `cloudflare_workers_kv_namespace.claws`, `cloudflare_workers_kv.claws` | Key `claws`: a JSON list of `{name, label, hostname, emails, email_domains, groups}`, one per `customers/*.yaml`. Names and staff addresses only; no secret, and no Arc Forge support address. |

## The Worker contract (v1)

| Name | Kind | Value |
|---|---|---|
| `arcforge-console` | Worker script | Built from arcforgelabs/console, static assets from `./dist`. |
| `ACCESS_TEAM_DOMAIN` | plain var | Output `access_team_domain`. |
| `ACCESS_AUD` | plain var | Output `access_aud`. |
| `CLAWS` | KV binding | Output `claws_namespace_id`. |

v1 needs no secret. The seats step later adds a Keycloak service client
secret and the issuer `https://accounts.arcforge.au/realms/arcforge`.

## Deploy the Worker

`cloudflare_workers_script.console` (`arcforge-console`) and
`cloudflare_workers_custom_domain.console` exist only when
`console_bundle_dir` is set; the address also needs `serve_hostname = true`.

```text
arcforgelabs/console, tag v<version>
  -> release workflow, GitHub-hosted runner: pnpm install --frozen-lockfile,
     pnpm build, pnpm build:worker
  -> release asset arcforge-console-<version>.tar.gz (dist/ + dist-worker/)
     and its .sha256
  -> pull request here: tofu/console/bundle/ holds the unpacked tarball and
     RELEASE (tag + SHA-256); CI downloads the release, checks the SHA-256,
     unpacks it and requires the same files
  -> merge: the gateway applies with console_bundle_dir = "bundle"
```

The bundle comes in by pull request, like any other change, so the gateway
runner needs no download step and no package install runs beside our keys.
The deploy key never goes to the portal repo. Routing: `/api/*` runs the
Worker first; other paths serve assets with the single-page app fallback.

The bundle in `tofu/console/bundle/` is release v0.2.0. `bundle/RELEASE`
names the repo, tag, commit and SHA-256. CI runs
`scripts/console/check-bundle.sh`: it downloads that release, checks the
SHA-256, refuses links and paths outside `dist/` and `dist-worker/`, and
requires the same files. To take a new release, unpack its tarball into
`bundle/`, change `RELEASE` and open a pull request.

v0.2.0 adds the Apps, Support, Team, Usage and Billing pages. Their
`/api/*` routes are not in the Worker yet, so each page says it is not
connected yet. The Worker code is the same as in v0.1.0.

## Credentials

Names only, `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/console.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Read, Access Identity Providers Read, Workers KV Storage Read, Workers Scripts Read, Zone Read for arcforge.au. `AWS_*`: Item Read on `arcforge-platform-tfstate-console` only. |
| `apply/console.env` | `CLOUDFLARE_API_TOKEN`: Access Apps and Policies Write, Access Identity Providers Read, Workers KV Storage Write, Workers Scripts Write, Zone Read, Workers Routes Write and DNS Write for arcforge.au. `AWS_*`: Item Write on the state bucket only. |

The state holds staff addresses, so the stack is `main` in
`platform_plan_stacks`.

## Apply

After `tofu/keycloak` is applied (the plan fails until `Arc Forge sign-in`
exists), by Deploy record from the gateway: apply `tofu/bootstrap` for the
`console` state bucket, `platform-tofu new-state-key tofu/console`, mint the
two tokens, list the stack in the runner role and `plan.yml`, then
`platform-tofu apply tofu/console <reviewed-40-character-commit>`.

## Tests

```bash
tofu -chdir=tofu/console init -backend=false && tofu -chdir=tofu/console test
```
