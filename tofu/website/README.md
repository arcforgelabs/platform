# Website stack

arcforge.au ([arcforgelabs/website](https://github.com/arcforgelabs/website))
on Cloudflare Workers, the same way [`tofu/docs-site`](../docs-site/README.md)
serves docs.arcforge.au. It replaces the Replit app (website `prod_server.py`
and `form_intake.py`). Samuel chose this on 16 Nov 2026; journal
#1365.

```text
push to arcforgelabs/website main
  -> GitHub Actions: build, test (that repo's ci.yml)
  -> upload dist/ to R2 bucket arcforge-website (r2-upload.yml, upload key below)
  -> Worker arcforge-website reads the bucket; POST /trial and /enquiry go to D1
  -> arcforge.au
```

| Resource | What it is |
|---|---|
| bucket `arcforge-website` | Oceania. Made by `tofu/bootstrap` (`cloudflare_r2_bucket.website`), not here, for the docs-site reason. Build output only. |
| `github_actions_secret.*` | `WEBSITE_R2_ACCESS_KEY_ID`, `WEBSITE_R2_SECRET_ACCESS_KEY` (the upload key) and `WEBSITE_R2_ENDPOINT` in arcforgelabs/website. |
| `cloudflare_d1_database.leads` | `arcforge-website-leads`, location hint `oc`. The form leads: `trial_requests`, `enquiries`, `notify_requests` (notify me, with its consent record), and `form_hits` for the rate limit. The Worker makes the tables on first use. `prevent_destroy`. |
| `cloudflare_workers_script.site` | `worker/site.mjs`: the bucket as `SITE_BUCKET` (read), the database as `DB`. |
| `cloudflare_workers_custom_domain.preview` | `next.arcforge.au`, only when explicitly enabled with `serve_preview = true`. |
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
  keys, the website plans `starter`, `standard` and `pro`, and `enterprise`), `consent` (the ticked box, required), `news` (a
  second, optional box) and the tracking fields. One row for each address and
  product. The row keeps the consent record the Spam Act 2003 asks for: the
  wording version (`CONSENT` in the Worker), the time, page and address. A new
  send can add news consent only if the address has no recorded stop.
  Same honeypot, timer and five-an-hour limit. Nothing is sent here: a
  later send job reads these rows.
- `POST /privacy/choices` saves separate analytics and campaign choices for 180 days. A change replaces the random receipt. Withdrawal deletes it. Global Privacy Control blocks both uses. Only approved campaign codes and known page paths can reach forms.
- `POST /privacy/view` counts a known path by day only with a valid analytics receipt. Neither choice signs up for emails or accepts console terms.
- `/unsubscribe?t=<token>`: each row has a random token for the link and the
  one-click `List-Unsubscribe` header (RFC 8058). GET shows one button and
  changes nothing (mail scanners open links). POST sets `unsubscribed_at` on
  every row of that address at once. Later signup attempts leave stops in place.
- `/unsubscribe` with no link: GET asks for the address. POST stops every row
  of that address, with the same answer for an address that is not on the
  list (the page shows nobody who signed up). Five sends an hour for each
  network.

## Marketing mail

Twilio SendGrid sends offer and news mail from `news.arcforge.au`. Sign-in
mail stays on Amazon SES under `accounts.arcforge.au` (tofu/keycloak-host), so
a spam report about marketing mail cannot reach sign-in mail. Samuel chose
SendGrid on 16 Nov 2026 (not HubSpot).

```text
POST /notify -> notify_requests (D1, the master list and the consent record)
  -> copy job, every 15 min: new rows -> SendGrid lists (PUT /v3/marketing/contacts)
                              our stops -> SendGrid global unsubscribes
SendGrid signed event webhook -> POST /mail-events -> unsubscribed_at
```

- The key `arcforge-website-contacts` may write contacts and suppressions
  only. It cannot send mail: a send is a person's step in SendGrid, after
  Samuel says "send".
- DMARC: this stack holds the mail policy of `arcforge.au` (made by hand,
  adopted by import on the first apply, policy unchanged) and of
  `news.arcforge.au`. Both send aggregate reports to Valimail Monitor
  (`dmarc_agg@vali.email`, free; Samuel, 17 Nov 2026); the root name also keeps
  `dmarc@arcforge.au`. `accounts.arcforge.au` keeps its own `p=reject` record.
- `sendgrid_lists`, `sendgrid_webhook_key` and `sendgrid_dns_records` are not
  secret. They come from the SendGrid set-up and go in `sendgrid.auto.tfvars`
  by pull request. The records are 6 CNAMEs (return path, DKIM s1 and s2, link
  branding) and the TXT of the link branding's certificate; none is proxied.
- The account is on SendGrid's free trial (Email API and Marketing Campaigns,
  shared IP, so no IP warm-up) until 16 Jan 2027 (Samuel, 17 Nov 2026: "see
  how far we can get with free / trial"). A paid plan is his choice.
- `/mail-events` checks SendGrid's ECDSA signature and refuses a timestamp
  more than ten minutes away. Unsubscribe, group unsubscribe, spam report and
  hard bounce stop the address; a blocked (soft) bounce does not.
- Each mail uses SendGrid's unsubscribe group and footer, which name Arc
  Forge and its address (Spam Act 2003, sections 17 and 18).
- The privacy page must name SendGrid (United States) before the first send
  (Australian Privacy Principle 8).
- One email only: the notify consent says "Email me once when this is on
  sale". After a product's on-sale email goes out, the pull request that
  records the send adds that product to `sendgrid_sent`. The copy job then
  adds no new contacts to that product's list (a ticked news box still adds
  the person to News). News goes at most once a month to the News list only.
  The drafts, the calendar and the send steps are in `docs/marketing/`.

Set-up order: SendGrid account and key (Arc, seat browser); Arc places the
key with the key slots `website-sendgrid-plan` and `website-sendgrid-apply`
(`1166 order-place-key-<slot>`, docs/gateway-operator-route.md); a pull
request with the lists, the webhook key and the records; plan; apply. The key
is never put in Bitwarden.

## Credentials

Names only. `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`. `platform-stack-setup keys website` makes
both files under one approval (Arc: `sitting stack-keys-website -`).

| File | Contents |
|---|---|
| `plan/website.env` | `platform-website-plan`: Workers Scripts Read, D1 Read; on arcforge.au Zone Read, Workers Routes Read, DNS Read; item read on `arcforge-platform-tfstate-website`. `GITHUB_APP_PERMISSIONS=website:secrets=read`. The upload key pair. |
| `apply/website.env` | `platform-website-apply`: the Write forms, Zone Read, item write on the state bucket. `GITHUB_APP_PERMISSIONS=website:secrets=write`. The upload key pair. |
| both files | `TF_VAR_sendgrid_api_key`, once SendGrid is set up: Arc's key slots `website-sendgrid-plan` and `website-sendgrid-apply` (or an operator: `<key> \| sudo -n place-key plan/website.env TF_VAR_sendgrid_api_key`, then the same for `apply/`). |

The upload key, `arcforge-website-upload`: object write on `arcforge-website`
only, any address (GitHub's hosted runners). The same job mints it into its
own file and then adds its two lines (`TF_VAR_upload_access_key_id`,
`TF_VAR_upload_secret_access_key`) to both files. The state holds its secret,
so only reviewed code is planned with these keys. Register rows
`website-stack` and `website-upload-key`.

The gateway's GitHub App must be installed on arcforgelabs/website.

## Original migration (historical)

The migration is complete. The preview is disabled by default. To retire it,
verify that the plan removes only `cloudflare_workers_custom_domain.preview[0]`
and its `preview_url` output. Leave the apex and status domains attached.

By journal #1365,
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
