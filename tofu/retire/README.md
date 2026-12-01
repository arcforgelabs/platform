# retire

Deletes by code, for hand builds with no known job (rule 2:
"delete it, shred it"). A hand build comes into this stack only to be
destroyed. The state and the journal then show what was deleted, when,
and from which commit.

Samuel chose "Delete both now" on 26 Oct 2026 14:33:

| Item | Vendor | How it is shredded |
|---|---|---|
| prod-golden | Linode | `tofu destroy`. Linode wipes the disks when an instance is deleted |
| prod-forge-postgres | Linode | `tofu destroy` of its target only, after Samuel's order on its own journal (#215 step 3.4). Linode wipes the disks |
| login-test, operator-agent | Linode | No known purpose (first seen in the estate plan, 27 Oct 2026). Samuel chose "Delete both" on 27 Oct 2026 05:15. `tofu destroy -target='linode_instance.unknown["<id>"]'` for each, after its journal |
| prod-forge-gateway (old) | Linode | Swap step 7 (#150): replaced by prod-forge-gateway-next. `destroy-target` on `linode_instance.unknown["<id>"]` after journal #292 and Samuel's order |
| prod-forge-work | Vultr | Deleted 2 Nov 2026 (#511, Deploy #513). Its Vultr code is removed from this stack |
| prod-monitoring and its 100 GB volume | Linode | Deleted 4 Nov 2026 (#155, Deploy #654). Its code is removed from this stack |
| hooks.arcforge.au (Worker `arcforge-sentry-clickup`, its custom domain and Durable Object records) | Cloudflare | Hand deploy from the retired Tools repo. No route is in an approved platform build (audit 11 Nov 2026). Samuel chose "Delete all now" on 11 Nov 2026. `destroy-target` on the domain, then the Worker, after its journal. Cloudflare deletes the Durable Object data with the Worker |
| connect.arcforge.au (Worker `arcforge-xero-connect`, its custom domain and Durable Object records) | Cloudflare | Hand deploy from the retired Tools repo. It served only the shared Arc Forge Xero app; each customer now uses their own Xero app (Samuel, 11 Nov 2026). `destroy-target` on the domain, then the Worker, after its journal and Samuel's order |

Not here: prod-golden's DNS records and Access app (Cloudflare, thread "Plan
Cloudflare edge for accounts system", #191), and any Linode image or snapshot
of it (step 1 lists them; each needs its own line here).

## Steps (each live step has a journal)

From a root shell on prod-forge-gateway, in a checkout of main (`apply` and
`destroy-target` fetch `<main commit>` themselves):

| # | Step |
|---|---|
| 1 | Find the ids, read only: the Linode id of `prod-golden`, its images and snapshots |
| 2 | `apply/retire.env` (root 0600): R2 state keys (mint-token), `TF_VAR_linode_retire_token` (a short-lived child: `sudo -n linode-mint-token mint platform-retire-apply-<date> --scope linodes:read_write --scope volumes:read_write --expiry 1d --env-file /etc/arcforge/secrets/platform/apply/retire.env --name TF_VAR_linode_retire_token`; the old `TF_VAR_linode_token` line holds a dead token and is ignored), `TF_VAR_golden_linode_id`, `TF_VAR_postgres_linode_id`, `TF_VAR_login_test_linode_id`, `TF_VAR_operator_agent_linode_id`, `TF_VAR_old_gateway_linode_id`. Nothing here is printed |
| 3 | `platform-tofu apply tofu/retire <main commit>`. The plan must show one import per id set and no add, update or destroy |
| 4 | `sudo platform-tofu destroy-target tofu/retire 'linode_instance.golden["<id>"]' <main commit>` (an operator may run it; it stops unless the plan is exactly that one delete). prod-golden is gone. prod-forge-postgres the same way, with `linode_instance.postgres["<id>"]`, after its own go |

The `ignore_changes` settings make sure an import never turns into an
update or a replacement of the item being deleted.

## Saved Linode entries

The fixed operator command is `199 retire-state-inspect SHA`.
Use a full reviewed main commit and the normal operator journal.
This command reads saved state through the existing plan sandbox.
It loads only the retirement backend read keys and state passphrase.
It runs `init` and `state pull`, not a plan or provider refresh.
It changes no saved state and reads no apply key.
The installed reader must match the selected source.
Its receipt lists only the three Linode families, numeric IDs, safe indices and flags.
An unsupported index gets a flag, not its raw value.
Raw state, provider attributes, outputs and errors stay inside the sandbox.
An empty list proves absence from that saved-state read only.
It does not prove current provider inventory or authorize source removal.

### Missing backend read key

Haven alone can run `199 retire-read-key SHA` after separate owner authority.
Start it with `job-start in JOURNAL 199 retire-read-key SHA`.
The selected source must be on main and match the installed setup and mint tools.
The fixed job creates one new key after device approval.
It grants item read access to `arcforge-platform-tfstate-retire` only.
The key works only from the gateway address and expires after one day.
The destination is `plan/retire.env` with the two S3 names only.
The job creates no apply key, provider key or state passphrase.
It does not restore an old credential or change saved state.

Any existing destination, attempt marker or token-name collision stops the job.
It does not replace, extend or revoke an existing token.
The reused mint tool deletes only its new token if the destination write fails.
The root-only attempt marker remains after success or failure.
An uncertain result requires reconciliation of the original job, not another mint.
No automatic cleanup or retry route exists.

Samuel can request one new approval after the original job is reconciled.
Use the separate Haven-only command `199 retire-read-key-resend SHA` in a new journal.
It requires the exact original root-only marker and an absent destination.
It keeps that marker and reserves one extra attempt before device approval.
The unchanged mint owner lists existing tokens before creation and refuses a matching name.
The fixed key name, scope, lifetime and address do not change.
No marker reset, file overwrite or existing-token revoke is permitted.
The resend marker remains after any result.
A second resend is refused.

Collect the job receipt before the saved-state read.
Use the existing private device pickup for its one approval step.
Do not put approval links or raw pickup output in the journal.

## Fixed Worker job (Arc)

Arc's certificate operator runs steps 1 to 4 below as one fixed job, with
no hand step but the three approvals: `1047 retire-worker-hooks <main SHA>`
(or `retire-worker-connect`, after its own journal and go). The
installed `platform-retire-worker` takes only the target name and a full main
SHA. It mints a 1-day state key first (R2 item write on the state bucket
only, `--fields s3`: the R2 S3 endpoint refused, with 401, a key that also held
Workers and zone rights). Then it mints a 1-hour read key and finds the custom
domain and zone ids, then a 1-day write key (Workers Scripts Write on the
account, Workers Routes Write on that zone, `--fields cf`). Each mint is a
`--job-approval` sign-in that Samuel approves. It sets `apply/retire.env` aside
and puts it back at the end. It applies only a plan that is exactly the two
imports, then two plans that are each exactly one delete (custom domain, then
Worker). Any other change stops it. The zone id must be 32 lower-case hex;
the custom domain id is a plain string in the API (letters, digits and
hyphens, 16 to 64), checked by the import's postcondition. A refusal names
the field and its shape, never the value. The journal lists the three
keys (`platform-retire-<name>-state-<stamp>`, `platform-retire-<name>-read-<stamp>`
and `platform-retire-<name>-<stamp>`) for revoke; all also expire. Step 5 below stays a check.

## hooks.arcforge.au

As an operator on prod-forge-gateway (no root shell; `docs/gateway-access.md`),
after the journal and Samuel's order. Sentry stops calling the Worker first (Deploy
record step 1), so no event is lost in between.

| # | Step |
|---|---|
| 1 | Find the ids, read only: the arcforge.au zone id and the id of the `hooks.arcforge.au` Worker custom domain |
| 2 | `plan/retire.env` and `apply/retire.env` (root 0600): R2 state keys and `CLOUDFLARE_API_TOKEN` (mint-token, 1 day: read in the plan file; Workers Scripts Edit on the account and Workers Routes Edit on arcforge.au in the apply file). The three ids, one line each, with `printf '%s\n' <id> \| sudo -n place-key <plan\|apply>/retire.env <NAME>` for `TF_VAR_cloudflare_account_id`, `TF_VAR_hooks_zone_id` and `TF_VAR_hooks_custom_domain_id` (32 lower-case hex; place-key takes these names only for the retire files). Nothing secret is printed |
| 3 | `sudo -n platform-tofu plan tofu/retire`, then `sudo -n platform-tofu apply tofu/retire <main commit>`. The plan must show the two imports and no add, update or destroy. The custom domain's postcondition stops the plan if the imported id is not `hooks.arcforge.au` on `arcforge-sentry-clickup` in the arcforge.au zone. If the state still holds `b2_bucket.hub`, the plan also shows it leaves the state (no remote delete, see below); record that in the journal |
| 4 | `sudo -n platform-tofu destroy-target tofu/retire 'cloudflare_workers_custom_domain.hooks["<id>"]' <main commit>`, then `'cloudflare_workers_script.hooks["arcforge-sentry-clickup"]'` |
| 5 | Check: `hooks.arcforge.au` has no DNS answer and the Worker is not in the account list. Revoke the mint-token key |

If Cloudflare refuses the Worker delete because of its Durable Object, stop
and note the error in the journal. Do not retry with other flags.

## connect.arcforge.au

The same steps as hooks.arcforge.au, after its own journal and Samuel's
go. Installations that still use the shared Xero app stop signing in to Xero;
each one moves to its own Xero app first (`xero auth configure-app`).

| # | Step |
|---|---|
| 1 | Find the id, read only: the id of the `connect.arcforge.au` Worker custom domain |
| 2 | `plan/retire.env` and `apply/retire.env`: as for hooks, plus `TF_VAR_xero_connect_custom_domain_id` (place-key). Remove `TF_VAR_hooks_custom_domain_id` (`sudo -n place-key --remove`) once hooks.arcforge.au is deleted, so hooks is not imported again. Nothing secret is printed |
| 3 | `sudo -n platform-tofu plan tofu/retire`, then `sudo -n platform-tofu apply tofu/retire <main commit>`. The plan must show the two connect imports and no add, update or destroy. The domain's postcondition checks the imported id as for hooks |
| 4 | `sudo -n platform-tofu destroy-target tofu/retire 'cloudflare_workers_custom_domain.xero_connect["<id>"]' <main commit>`, then `'cloudflare_workers_script.xero_connect["arcforge-xero-connect"]'` |
| 5 | Check: `connect.arcforge.au` has no DNS answer and the Worker is not in the account list. Revoke the mint-token key. Then Samuel deletes the shared app in the Xero developer portal |

## Former backup bucket

The B2 import, lifecycle rule and provider were removed from source on 10 November 2026.
Git history retains the former deletion procedure, not an active runbook.
A native `removed` block with `destroy = false` protects any remaining bucket instance from deletion.
It can forget the address during a separately authorized apply.
Source publication does not authorize a state operation or remote deletion.
Do not apply or destroy this stack until its owner reconciles legacy state and records the exact plan.
Preserve the existing state snapshot before any later state change.
Do not restore B2 credentials to make a plan pass.
