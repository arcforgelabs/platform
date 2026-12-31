# retire

Deletes by code, for hand builds with no known job (rule 2:
"delete it, shred it"). A hand build comes into this stack only to be
destroyed. The state and the journal then show what was deleted, when,
and from which commit.

## Completed server retirement

The five Linodes were deleted on 27 October 2026.
[The completed check](https://github.com/arcforgelabs/platform/issues/199#issuecomment-7328059888)
matched their deletion records to saved state serial 22 on 2 December 2026.
The three inspected Linode families returned an empty list.
This result does not establish current provider inventory or absence from other state families.

- prod-golden, ID 108467671: [Deploy 291](https://github.com/arcforgelabs/platform/issues/291#issuecomment-6436078021).
- login-test, ID 109029453: [Deploy 325](https://github.com/arcforgelabs/platform/issues/325#issuecomment-6436107836).
- operator-agent, ID 107721836: [Deploy 326](https://github.com/arcforgelabs/platform/issues/326#issuecomment-6436128612).
- prod-forge-postgres, ID 105170134: [Deploy 327](https://github.com/arcforgelabs/platform/issues/327#issuecomment-6436150379).
- Old prod-forge-gateway, ID 95292482: [Deploy 292](https://github.com/arcforgelabs/platform/issues/292#issuecomment-6438829459).

Their variables, imports, resources, outputs and Linode provider are removed from this stack.
The three matching box exceptions are removed too.
This source cleanup changes no credential, saved state or live infrastructure.
Haven data and recovery files remain unchanged.
Issue #199 remains open for its wider obligations.

The prod-forge-work code was removed after deletion (#511, Deploy #513).
The prod-monitoring code was removed after deletion (#155, Deploy #654).
Golden DNS, Access, images and snapshots remain outside this cleanup.
Their existing owners and holds do not change.

## Remaining Worker targets

- hooks.arcforge.au: Worker `arcforge-sentry-clickup`, its custom domain and Durable Object records.
- connect.arcforge.au: Worker `arcforge-xero-connect`, its custom domain and Durable Object records.

The Worker imports and guards remain unchanged.
Each live operation needs its own journal and authority.
The former B2 protections below still apply.

## Old Haven edge

The old Linode served `team.arcforge.au` and `widgets.arcforge.au` through
`arcforge-team-openclaw`. The separate Haven host, `team.arcforge.space`,
and the shared identity provider are outside this cut.

1. Open one gateway journal for the retirement order. Recheck Cloudflare from
   the provider before the apply. Verify the old tunnel is down, its two
   published hostnames are the two approved names, and it has no other DNS or
   network routes. Verify that the two hand-built Access apps each cover only
   their original host or path. Keep the existing Worker slots and state.
2. Activate the exact reviewed main commit and its updated `place-key` through
   the [admitted gateway activation route](../../docs/gateway-access.md#manual-deployment-cuts).
   Verify its activation receipt before proceeding through the ordinary
   hardware SSH operator lane. Preserve any existing retirement environment
   and reconcile occupied key slots before placing temporary gateway-bound
   DNS credentials for `arcforge.au` and separate retirement state credentials.
   Tunnel and Access write permissions are account-wide. The reviewed plans
   and exact resource IDs limit their use to old Haven. Place the exact zone
   ID in the retirement environment as `TF_VAR_haven_edge_zone_id`.
   In the adopt plan, accept exactly two DNS record imports, the two hand-built
   Access application imports, and the old tunnel import. There must be
   zero adds, updates or destroys. Stop if a Worker or any other address appears.
3. Run the existing `platform-tofu destroy-target` command for the two
   `cloudflare_dns_record.haven` entries keyed by hostname. Verify that the
   old hostnames no longer resolve before removing Access. Then destroy the two
   `cloudflare_zero_trust_access_application.haven` entries keyed by
   `team` and `hooks`. Retire the managed A2A app through its own state as
   described below.
   After confirming the old tunnel still has no connectors or remaining routes
   in use, destroy only `cloudflare_zero_trust_tunnel_cloudflared.haven` keyed
   by the old tunnel UUID. Each saved plan must contain exactly its named
   deletion. Reconcile an uncertain result before starting another apply.
4. Remove the temporary zone input and credentials from the retirement
   environment. Verify both old DNS records and the three Access apps are
   absent, the tunnel no longer appears as available to connect, and
   the new gateway hostname from the private inventory still resolves and serves the new gateway.

The `tofu/arc-a2a` plan uses its own state and credentials. Accept only the
delete of the known legacy A2A application on `team.arcforge.au/a2a/v1`
(ID `d55e07aa-2592-4b56-90d4-934199ce483a`) with zero adds or updates. The
legacy Xero callback app was absent from the live dashboard. If the plan shows
a callback deletion, reconcile its live ID and scope before applying.
Retain the policies, tokens and shared identity settings in both cuts.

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
