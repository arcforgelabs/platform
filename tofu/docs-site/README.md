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
| `cloudflare_r2_bucket.site` | `arcforge-docs`, Oceania. Build output only; any docs push fills it again. |
| `cloudflare_account_token.upload` | R2 object write on that bucket only. No IP condition: GitHub's hosted runners have no fixed address. |
| `github_actions_secret.*` | `DOCS_R2_ACCESS_KEY_ID` and `DOCS_R2_SECRET_ACCESS_KEY` from that token, and `DOCS_R2_ENDPOINT` (it holds the account id; the repo is public), in arcforgelabs/docs. |
| `cloudflare_workers_script.router` | `worker/router.mjs`, with the bucket bound read side as `DOCS_BUCKET`. GET and HEAD only. |
| `cloudflare_workers_custom_domain.docs` | `docs.arcforge.au`, only when `serve_hostname = true`. |

Why a Worker at all: R2 cannot serve `/flow/` as `flow/index.html`, or give
the site's 404 page. Upstream's router does more (locales, Markdown by
`Accept`, `/api/search`, MCP); this one does only what our site needs today.

Free tier: Workers 100,000 requests a day, R2 10 GB and its free operations.
The site is about 11 MB and 500 files.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/docs-site.env` | `CLOUDFLARE_API_TOKEN`: Workers Scripts Read, Workers R2 Storage Read, API Tokens Read, Zone Read for arcforge.au. `GITHUB_APP_PERMISSIONS=docs:secrets=read`. `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`: Item Read on `arcforge-platform-tfstate-docs-site` only. |
| `apply/docs-site.env` | `CLOUDFLARE_API_TOKEN`: Workers Scripts Edit, Workers R2 Storage Edit, API Tokens Edit, Zone Read and Workers Routes Edit and DNS Edit for arcforge.au. `GITHUB_APP_PERMISSIONS=docs:secrets=write`. The S3 names: Item Write on the state bucket only. |

The state holds the upload token, so the stack is `main` in
`platform_plan_stacks`: it is never planned from a pull request.

The runner's GitHub App must be installed on arcforgelabs/docs (Secrets read
and write). `platform-github-token` limits each token to the repo named
before the colon.

## Apply

First apply, by Deploy record, from the gateway:

1. Apply `tofu/bootstrap` for the `docs-site` state bucket (`state_stacks`).
2. `platform-tofu new-state-key tofu/docs-site`; mint the plan and apply
   tokens above and write the two env files.
3. Add `docs-site: main` to `platform_plan_stacks` and `docs-site` to
   `platform_apply_stacks` (`ansible/roles/gateway-runner/defaults/main.yml`),
   and `tofu/docs-site` to `PLAN_STACKS_MAIN` and `APPLY_STACKS` in
   `.github/workflows/plan.yml`. Run the role. From then on a merge applies it.
4. `platform-tofu apply tofu/docs-site`. Read the plan: a bucket, a token, three
   secrets and a Worker; no custom domain.
5. Run arcforgelabs/docs's R2 Pages workflow. Its summary names the number
   of files uploaded; the bucket's object count in the Cloudflare API matches
   it. The Worker has no workers.dev address, so the site is first seen at
   `docs.arcforge.au`, below.

Then the address, after infrastructure#442 deletes the old Help Centre's
`docs.arcforge.au` A record: a pull request sets `serve_hostname = true`.
Its plan adds one `cloudflare_workers_custom_domain`.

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
