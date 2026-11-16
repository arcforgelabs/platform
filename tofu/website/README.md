# Website stack

arcforge.au ([arcforgelabs/website](https://github.com/arcforgelabs/website))
on Cloudflare Workers, the same way [`tofu/docs-site`](../docs-site/README.md)
serves docs.arcforge.au. It replaces the Replit app (website `prod_server.py`
and `form_intake.py`). Samuel chose this on 16 Nov 2026; Deploy record
[#1365](https://github.com/arcforgelabs/platform/issues/1365).

```text
push to arcforgelabs/website main
  -> GitHub Actions: build, test (that repo's ci.yml)
  -> upload dist/ to R2 bucket arcforge-website (r2-upload.yml, upload key below)
  -> Worker arcforge-website reads the bucket; POST /trial and /enquiry go to D1
  -> next.arcforge.au now; arcforge.au after the address switch
```

| Resource | What it is |
|---|---|
| bucket `arcforge-website` | Oceania. Made by `tofu/bootstrap` (`cloudflare_r2_bucket.website`), not here, for the docs-site reason. Build output only. |
| `github_actions_secret.*` | `WEBSITE_R2_ACCESS_KEY_ID`, `WEBSITE_R2_SECRET_ACCESS_KEY` (the upload key) and `WEBSITE_R2_ENDPOINT` in arcforgelabs/website. |
| `cloudflare_d1_database.leads` | `arcforge-website-leads`, location hint `oc`. The form leads: `trial_requests`, `enquiries`, `notify_requests` (notify me, with its consent record), and `form_hits` for the rate limit. The Worker makes the tables on first use. `prevent_destroy`. |
| `cloudflare_workers_script.site` | `worker/site.mjs`: the bucket as `SITE_BUCKET` (read), the database as `DB`. |
| `cloudflare_workers_custom_domain.preview` | `next.arcforge.au`, while `serve_preview = true` (default). |
| `cloudflare_workers_custom_domain.apex` | `arcforge.au`, only when `serve_apex = true`: the address switch. |

## What the Worker does

The same as the Replit server, so no page or link changes:

- Clean URLs in `prod_server.py`'s order: `{path}`, `{path}.html`,
  `{path}/index.html`. The site's `404.html` for anything else.
- Redirects from the site's own `_redirects` file in the bucket (exact paths,
  query kept), read again at most once a minute. The website repo keeps them,
  with its parity test against `prod_server.py`.
- No file whose path has a segment starting with `_` is served
  (`_redirects`, `_headers`).
- Security headers on every response: nosniff, `X-Frame-Options: SAMEORIGIN`,
  `Referrer-Policy: strict-origin-when-cross-origin`, HSTS two years with
  subdomains (Replit's edge set the same). `/assets/*` caches for an hour.
- `POST /trial` and `POST /enquiry`: a port of `form_intake.py` with the same
  fields, limits, honeypot and timer, and five sends an hour for each form and
  address. A log line holds the tag and the row id only, never a field.
- `POST /notify`: "Notify me" for a product that is not on sale yet. Fields
  `email`, `product` (one of `NOTIFY_PRODUCTS`: the `catalogue/boxes.json`
  keys and `enterprise`), `consent` (the ticked box, required), `news` (a
  second, optional box) and the tracking fields. One row for each address and
  product. The row keeps the consent record the Spam Act 2003 asks for: the
  wording version (`CONSENT` in the Worker), the time, page and address. A new
  send can add news consent or sign up again; it never removes consent.
  Same honeypot, timer and five-an-hour limit. Nothing is sent here: a
  later send job reads these rows.
- `/unsubscribe?t=<token>`: each row has a random token for the link and the
  one-click `List-Unsubscribe` header (RFC 8058). GET shows one button and
  changes nothing (mail scanners open links). POST sets `unsubscribed_at` on
  every row of that address at once. A new tick on the form later signs up
  again with the same token.

## Credentials

Names only. `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`. `platform-stack-setup keys website` makes
both files under one approval (Arc: `sitting stack-keys-website -`).

| File | Contents |
|---|---|
| `plan/website.env` | `platform-website-plan`: Workers Scripts Read, D1 Read; on arcforge.au Zone Read, Workers Routes Read, DNS Read; item read on `arcforge-platform-tfstate-website`. `GITHUB_APP_PERMISSIONS=website:secrets=read`. The upload key pair. |
| `apply/website.env` | `platform-website-apply`: the Write forms, Zone Read, item write on the state bucket. `GITHUB_APP_PERMISSIONS=website:secrets=write`. The upload key pair. |

The upload key, `arcforge-website-upload`: object write on `arcforge-website`
only, any address (GitHub's hosted runners). The same job mints it into its
own file and then adds its two lines (`TF_VAR_upload_access_key_id`,
`TF_VAR_upload_secret_access_key`) to both files. The state holds its secret,
so only reviewed code is planned with these keys. Register rows
`website-stack` and `website-upload-key`.

The gateway's GitHub App must be installed on arcforgelabs/website.

## Apply

By Deploy record [#1365](https://github.com/arcforgelabs/platform/issues/1365),
at the reviewed main SHA, with the existing Arc routes:

1. Role run at main (installs the `website` wires and tables).
2. `1166 order-state-buckets SHA`: `tofu/bootstrap` makes
   `arcforge-platform-tfstate-website` and `arcforge-website`, nothing else.
3. `1196 stack-state-key-website SHA`: the ciphertext goes into
   `secrets/tofu-state/website.sops.yaml` by pull request; merge, role run.
4. `sitting stack-keys-website -`: the two key files and the upload key.
5. `tofu-plan-website SHA`: 6 to add (3 secrets, D1, Worker, the
   `next.arcforge.au` custom domain, and nothing else), 0 change, 0 destroy.
6. `1118 tofu-apply-website SHA 6 0` (named go).
7. Merge the website pull request: its workflow fills the bucket. Check
   `https://next.arcforge.au/`.

## Address switch

Samuel's typed go first. The custom domain cannot share its name with
another record, and today `arcforge.au` has a DNS-only A record to Replit
that is not in code. So:

1. A pull request sets `serve_apex = true`; plan shows 1 to add.
2. The A record for `arcforge.au` (and Replit's `replit-verify` TXT record)
   is deleted: a `break-glass` issue first, then one click in the Cloudflare
   dashboard, since no stack holds the record.
3. Right after, `1118 tofu-apply-website SHA 1 0`. The site is away for the
   minute between steps 2 and 3.

## Way back

`serve_apex = false` takes arcforge.au off the Worker. `serve_preview = false`
takes the test address off. The Worker, bucket and database can stay at no
cost. The D1 database is never destroyed by a plan.

## Tests

```bash
node --test tofu/website/worker/site.test.mjs
tofu -chdir=tofu/website init -backend=false && tofu -chdir=tofu/website test
```

CI lane `checks-website` runs both on each pull request that touches this stack.
