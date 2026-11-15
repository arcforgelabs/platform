# Interim Gateway widgets

Platform #1164 repairs widget origins on hand-built Gateways.
Gandalf goes first. Wit needs a later window.
This stack creates Gandalf's tunnel rules in code and its proxied sandbox CNAME.
This is the bridge Samuel chose on 15 Nov 2026: the rules move from a file on
the box to Cloudflare, the gateway-edge way (chat, the sandbox, then a 404).
It does not own the tunnel itself, the chat record, the Access application or
customer data. The plan stops if another name in arcforge.au points to the tunnel.
The rebuild remains #117.

Use [the cut runbook](../../docs/plans/gandalf-widgets-1164.md).
The rules are made before the CNAME (depends_on). Otherwise the widget name could reach chat.
Use reviewed merged source, a Deploy record and the admitted gateway commands.

## First setup

Deploy #1184 adds the fixed Arc certificate route, not ordinary operator or
shared samuel access. Its source supports only these requests (and their
existing admit prefix), with a full 40-character lowercase reviewed main SHA:

    1184 widgets-state-key SHA
    1184 widgets-bootstrap-plan SHA
    1184 widgets-bootstrap SHA
    1184 widgets-mint SHA
    1184 widgets-setup SHA
    1184 widgets-finish-mint SHA
    1184 widgets-plan SHA
    1184 widgets-apply SHA
    1184 widgets-remint SHA

widgets-remint gives the plan and apply keys the tunnel right
(docs/gateway-access.md).

No path, stack, target, count, flags, Wit or Aegis variant is admitted. Merge
installs or activates nothing. Independent review/CI, an admitted role run,
the existing certificate/device-flow acceptance gates, Deploy record and
Samuel's live go remain prerequisites. The selected source is fetched through
the existing main-ancestry owner into a fresh root-private tree under the
shared role lock; one job lock serializes this route. Each Tofu call also
uses the existing stack lock and saved-plan state serial check.

### Custody and publication order

1. Install reviewed route source with the existing role-run owner in its own
   explicit cut. Do not assume an old installed helper supports these forms.
2. widgets-state-key calls the existing new-state-key owner for this stack
   only. Before generation it reserves the root-private pending ciphertext
   file beside the installed state key. Repeating it returns the same valid
   pending/installed ciphertext; incomplete/different custody stops, never
   rotates. Only SOPS ciphertext leaves the host on stdout. Use the existing
   strict certificate client and save those bytes directly to the one source
   file secrets/tofu-state/gateway-widgets.sops.yaml; never paste plaintext.
3. Publish that ciphertext in a second normal reviewed PR, merge it, then run
   the role to install it. This lifecycle cannot be faked in the route PR:
   generation is a later live gateway operation. The state-passphrase register
   group already covers this key. Preserve the pending recovery copy.
4. widgets-bootstrap-plan rehearses the full refreshed plan without apply.
   Run it before the live go. widgets-bootstrap repeats that plan and applies
   only after Samuel gives the live go. Both mint a one-hour R2 administration key and a
   separate one-hour S3 object writer for the bootstrap state bucket. Every
   mint and revoke uses the existing attended --job-approval owner. The full
   refreshed bootstrap plan must create ONLY
   cloudflare_r2_bucket.state["gateway-widgets"], with the exact account,
   bucket name, oc location and Standard class. No -target, unrelated change,
   import, move, update, replacement or delete. The apply mode uses that saved plan
   and requires a refreshed second plan with no resource changes. The existing
   state_stacks entry is retained; bootstrap is NOT added to generic apply.
   PLAN_REFRESH=false in bootstrap's ordinary read-only plan is NOT drift proof.
5. The job never changes plan/bootstrap.env or apply/bootstrap.env. It uses
   its own private temporary environment and attempts revocation of BOTH job
   tokens on success, failure and uncertainty. Names have a generated UUID,
   journalled before mint, so an unknown existing token is never revoked.
   Broad-token secret files are removed even if revoke fails; the non-secret
   journal and one-hour expiry remain for reconciliation. A killed process
   may miss finally: TTL is a backstop, not proof of immediate revocation.
   Reconcile that original journal/provider result before any later job.
6. widgets-mint makes FOUR 90-day tokens, not two mixed-rights tokens. R2 S3
   refuses a combined provider/R2 key (the retire-worker owner records 401).
   It resolves exactly arcforge.au in the fixed account inside the already
   attended master read; no all-zone credential is minted. Existing env files
   are refused/preserved. A partial mint/install retains a pending marker and
   its custody; it never automatically remints, rotates or overwrites.

7. widgets-setup runs steps 4 (bootstrap, with apply) and 6 (mint) in one
   job under ONE device approval, with the `mint-token --job-approval batch`
   protocol of platform-order-setup. Before the sign-in the job prints the
   eight listed steps: the two one-hour mints, their two revokes, and the
   four 90-day mints. mint-token runs only those steps, in that order; a step
   that did not start never runs. Every refusal that needs no approval comes
   first (existing widget env files, unknown bootstrap key files, any pending
   marker). The revokes use `--missing-ok`: the names are this job's own random
   ones, so a token that was never made does not stop the revoke. If the only
   pending file is `bootstrap.pending` in its one shape, setup instead ends
   the two tokens it names (one approval for the two revokes), removes the
   marker and runs nothing else; run setup again. Every other pending file
   still blocks the route. Lane named-go: it is a first run that makes a
   bucket and four long-lived keys.

| File | DNS token | Separate S3 token |
| --- | --- | --- |
| plan/gateway-widgets.env | platform-gateway-widgets-plan: DNS Read, Zone Read on arcforge.au | platform-gateway-widgets-plan-state: item read on arcforge-platform-tfstate-gateway-widgets |
| apply/gateway-widgets.env | platform-gateway-widgets-apply: DNS Write, Zone Read on arcforge.au | platform-gateway-widgets-apply-state: item write on that same bucket |

Every token is limited to 194.195.127.214/32; verify gateway IPv4 egress first.
If the verified egress differs, stop for a reviewed source correction; no
caller address override. Record made/expires/revoke metadata, never values.
Each bootstrap mode requires four attended approvals: two mints and two revokes.
The credential setup needs four more. Each job prints the actual mint process PID.
Start an attended mode with the existing job-start form.
Read its original job ID with job-read while it waits.
Use the numeric PID with the private device-pickup route.
The detached job keeps its outcome if the connection closes.
Do not start a second job to recover the first.
Keep approval links and codes out of job logs.
Verified native private delivery remains required.

### DNS cut

Install and verify Gandalf's connected three-rule ingress first, as the cut
runbook requires. Only then run widgets-plan with the read credentials and
widgets-apply with the write credentials. Each checks the full refreshed plan
for exactly one create of cloudflare_dns_record.gandalf_widgets and its fixed
hostname/CNAME target/proxy/TTL. No caller-provided expected counts. Apply uses
that saved plan and requires a refreshed no-change plan afterwards.

This helper does not verify connector readiness or grant its host changes;
the Deploy owner must record that prerequisite before sending DNS apply.
An apply marker is written before a possible effect and cleared only after
the second plan passes. Pending markers under the root-private
/etc/arcforge/secrets/platform/gateway-widgets-job stop EVERY later operation.
They are reconciliation evidence, not retry tickets: no automatic removal or
recovery route is granted to Arc. Preserve unknown files, encrypted state and
existing keys. If the bucket or DNS record already exists, this create-only
route refuses; reconcile/adopt through a separately reviewed owner rather than
blind retry/import. Each later cut still needs a Deploy record and live go.

## Offline proof

Use the pinned OpenTofu 1.13.1 and Cloudflare 5.27.0.

    tofu init -backend=false -input=false -lockfile=readonly
    tofu validate
    tofu test

The mock proves the DNS request, not provider acceptance.
The real connector parser proves route selection.
The live Deploy must prove connected rules, chat Access and the rendered widget.

## Retirement

Keep this state until the replacement passes the #117 rebuild gate.
A later approved cut removes the named record and retires its four tokens.
This repair deletes no state bucket or customer data.
