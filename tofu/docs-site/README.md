# Docs site stack

The open core docs ([arcforgelabs/docs](https://github.com/arcforgelabs/docs):
Flow, Field, Dictate) at `docs.arcforge.au`, hosted the way upstream OpenClaw
hosts `docs.openclaw.ai` ([openclaw/docs `CLOUDFLARE.md`](https://github.com/openclaw/docs/blob/main/CLOUDFLARE.md)).
No host of ours serves it, and no address of ours is in its DNS (platform#152).

```text
push to arcforgelabs/docs main
  -> GitHub Actions: test, build, check (r2-pages.yml in that repo)
  -> upload dist/docs-site to R2 bucket arcforge-docs (upload key below)
  -> Worker arcforge-docs-router reads the bucket
  -> docs.arcforge.au (Workers custom domain, Cloudflare proxy and certificate)
```

| Resource | What it is |
|---|---|
| bucket `arcforge-docs` | Oceania. Made by `tofu/bootstrap` (`cloudflare_r2_bucket.docs_site`), not here: see Credentials. Build output only; any docs push fills it again. |
| `github_actions_secret.*` | `DOCS_R2_ACCESS_KEY_ID` and `DOCS_R2_SECRET_ACCESS_KEY` from the upload key below, and `DOCS_R2_ENDPOINT` (it holds the account id; the repo is public), in arcforgelabs/docs. |
| `cloudflare_workers_script.router` | `worker/router.mjs`, with the bucket bound read side as `DOCS_BUCKET`. GET and HEAD only. |
| `cloudflare_workers_custom_domain.docs` | `docs.arcforge.au`, only when `serve_hostname = true`. |

Why a Worker at all: R2 cannot serve `/flow/` as `flow/index.html`, or give
the site's 404 page. Upstream's router does more (locales, Markdown by
`Accept`, `/api/search`, MCP); this one does only what our site needs today.

Free tier: Workers 100,000 requests a day, R2 10 GB and its free operations.
The site is about 11 MB and 500 files.

The diagram above describes the separate docs repository's publishing
workflow, not a Platform deployment trigger. This change removes only
Platform's automatic infrastructure apply; it does not change or verify
`arcforgelabs/docs` publishing. Any manual-only cutover of that uploader
must be made in its owning repository, not by silently changing its secrets
or the Platform OIDC gate.

## Upload key

`arcforge-docs-upload`: R2 object write on `arcforge-docs` only, no IP
condition (GitHub's hosted runners have no fixed address). The stack does not
make it. Cloudflare never lets a token minted by another token hold Account
API Tokens Write, and every key on the gateway is minted from the master
token. So `mint-token` makes it on the gateway, with `--any-ip` (allowed only
for bucket-item permissions), and the stack takes its S3 key pair as input:

```bash
sudo mint-token mint arcforge-docs-upload \
  --perm 'Workers R2 Storage Bucket Item Write' --bucket arcforge-docs --any-ip \
  --fields s3 --s3-names TF_VAR_upload_access_key_id,TF_VAR_upload_secret_access_key \
  --env-file /etc/arcforge/secrets/platform/apply/docs-site-upload.new
```

Then, as root, append that file to `plan/docs-site.env` and
`apply/docs-site.env` and delete it. To rotate: revoke, mint again, replace the
two lines, and apply (the three secrets change).

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/docs-site.env` | `platform-docs-site-plan`. `CLOUDFLARE_API_TOKEN`: Workers Scripts Read, Zone Read for arcforge.au. `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`: Item Read on `arcforge-platform-tfstate-docs-site` only. `GITHUB_APP_PERMISSIONS=docs:secrets=read`. `TF_VAR_upload_access_key_id`, `TF_VAR_upload_secret_access_key`: the upload key. |
| `apply/docs-site.env` | `platform-docs-site-apply`. `CLOUDFLARE_API_TOKEN`: Workers Scripts Write, Zone Read, Workers Routes Write and DNS Write for arcforge.au. The S3 names: Item Write on the state bucket only. `GITHUB_APP_PERMISSIONS=docs:secrets=write`. The two upload key names. |

Both tokens are limited to the gateway's two addresses (`tofu/bootstrap/README.md`).
Neither has an account-wide R2 right (Workers R2 Storage Read or Write): such
a key can read or write every bucket, other stacks' state and the deploy-log
lock included. So the bucket is made by `tofu/bootstrap`, whose apply token
is revoked after each apply. Checked on the gateway: each key's S3 pair lists
`arcforge-platform-tfstate-docs-site` (200) and is refused on
`arcforge-platform-tfstate-bootstrap` (403).

The state holds the upload key's secret, so the stack is `main` in
`platform_plan_stacks`: it is never planned from a pull request.

The runner's GitHub App must be installed on arcforgelabs/docs (Secrets read
and write). `platform-github-token` limits each token to the repo named
before the colon.

## Apply

First apply, by Deploy record, from the gateway:

1. Apply `tofu/bootstrap` for the `docs-site` state bucket (`state_stacks`)
   and the `arcforge-docs` bucket.
2. `platform-tofu new-state-key tofu/docs-site`; mint the plan and apply
   tokens and the upload key above and write the two env files.
3. Keep `docs-site: main` in `platform_plan_stacks`
   (`ansible/roles/gateway-runner/defaults/main.yml`) and `tofu/docs-site` in
   `PLAN_STACKS_MAIN` (`.github/workflows/plan.yml`) for read-only plans.
   Neither list grants automatic deployment. Role installation is a separate
   explicit operator cut, not a merge effect.
4. Use the existing [manual gateway cut](../../docs/gateway-access.md#manual-deployment-cuts):
   `sudo -n platform-tofu apply tofu/docs-site` from the selected reviewed
   main source, with a Deploy record. Read and confirm the plan: three
   secrets and a Worker; no custom domain. Verify the post-apply plan.
5. Run arcforgelabs/docs's R2 Pages workflow. Its summary names the number
   of files uploaded; the bucket's object count in the Cloudflare API matches
   it. The Worker has no workers.dev address, so the site is first seen at
   `docs.arcforge.au`, below.

Then the address. infrastructure#442 deleted the old Help Centre's
`docs.arcforge.au` A record, and a pull request (platform#157) set
`serve_hostname = true`. Its plan added one `cloudflare_workers_custom_domain`.

## Way back

Set `serve_hostname = false`: the custom domain and its DNS record go. The
bucket and Worker can stay, at no cost.

## Tests

```bash
node --test tofu/docs-site/worker/router.test.mjs
tofu -chdir=tofu/docs-site init -backend=false && tofu -chdir=tofu/docs-site test
```

`.github/workflows/docs-site-test.yml` runs both on each pull request that
touches this stack.
