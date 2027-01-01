# Gateway access for agents

The fixed `2117 grafana-key-dates SHA` route changes only two key-date labels.
Its `-reconcile` mode never writes. See [the owning guide](../tofu/grafana/README.md#key-date-only-deployment)
for installation, exact hardware approval, locking and uncertain-write recovery.

## Direct human full role approval

The workstation route is disabled until its separate reviewed activation. It
uses Samuel's native hardware-only SSH session from a tailnet device with
`tag:workstation`, verified by the gateway before and after staff sign-in.
It requests a fresh staff Keycloak YubiKey sign-in from the pinned gateway
terminal, which shows the target, exact main SHA, and journal. The role owner
checks GitHub Actions CI for that SHA and the installed source floor under
the role lock. Staff authentication approves only this invocation. This
path uses no Arc certificate, vendor-parent read, or shared hardware window.

Stage the dedicated staff Keycloak client (`gateway_role_approval_enabled`)
and its auth-only OpenBao role through their owning deployment paths.
Install the gateway code using the existing admitted process. Enable
`platform_direct_role_enabled` for `prod-forge-gateway` through reviewed
inventory for an attended acceptance window. Keep Haven online while
checking the route with the dedicated client. Verify that two approved runs
from the same browser each require a fresh YubiKey PIN and touch. Check
the executed SHA and completed journal before scheduling the offline test.

From the pinned, attended SSH terminal, the admitted hardware account uses
`sudo -n /usr/local/sbin/platform-role-direct <full-reviewed-main-SHA> <journal>`.
For a rehearsal, use `sudo -n /usr/local/sbin/platform-role-direct check <full-reviewed-main-SHA> <journal>`.
For a tools update, use `sudo -n /usr/local/sbin/platform-role-direct tools <full-reviewed-main-SHA> <journal>`.
Each command gets its own fresh approval. The terminal names the operation
along with the target, commit, and journal. The tools update first checks
the rest of the role. It stops if that check shows a change outside the
tool shelf.
Choose a fresh journal name for the reviewed Deploy. Verify the details in
that terminal before opening the issuer's approval page. The gateway
records approval and consumption in the private `samuel-direct` operator
journal before candidate execution. Use
`sudo -n /usr/local/sbin/platform-role-direct status <journal>` for a
sanitized history and installed-source verification for that journal. The
gateway records a terminal result for a completed rehearsal or a tools
precheck that stops before installation. An interrupted run or an attempted
installation that fails leaves an unresolved start and blocks ordinary
direct runs. Use this status to see what ran and what remains uncertain. Review a recovery Deploy for
a strictly newer main commit that can address the observed state. Then use
`sudo -n /usr/local/sbin/platform-role-direct recover <recovery-full-SHA> <unresolved-journal> <new-journal>`
from the same approved workstation path. The terminal shows both commits.
Use a fresh YubiKey sign-in for recovery. A successful recovery reopens the
normal route, preserving both journals. If recovery is interrupted, reconcile
the latest recovery journal before proceeding.

Keep the existing certificate path until the workstation route passes an
authorized real-hardware cut on the gateway with Haven unavailable. To
disable the workstation route, turn off its inventory flag and dedicated
Keycloak client. Keep its receipts for reconciliation.

### Direct approval for the Archive database update

From the Windows gateway launcher, use
`sudo -n /usr/local/sbin/platform-role-direct archive-migrate <installed-main-SHA> <journal>`.
The terminal names `arcforge-console-orders`, migration 0027, the exact
installed commit, and the journal. Use a fresh Staff Keycloak YubiKey sign-in.
The Console job verifies the installed source and CI. It applies only 0027
after it verifies the earlier migration history.

Use `sudo -n /usr/local/sbin/platform-role-direct archive-migrate-status <journal>`
for the receipt. The database job has its own private journal. If the result
is uncertain, use
`sudo -n /usr/local/sbin/platform-role-direct archive-migrate-reconcile <attempted-SHA> <journal>`.
It reads the live migration history and table. It records whether 0027
was applied or still needs a fresh approval. This step reads D1 without
changing it.
Deploy the Archive-capable Console Worker after migration 0027 is verified.

### Console proof network access (#2059)

Use a reviewed full gateway install for the exact policy and journal tools.
Keep the recovery journals for status only. Before each change check
`sudo -n /usr/local/sbin/platform-role-direct status JOURNAL` and the active
source. Stop on a prior entry or a competing policy change.

* For `console-2059-connect`, independently check that only the #3177 tag,
  OpenBao TCP 8200 grant and tests are added. Confirm no existing device or
  credential can use the tag. Do not start on or after 31 January 2027 UTC.
* For `console-2059-disconnect`, retire the device and client first after
  verification or cancellation. Use a reviewed reversal of #3177 with the
  same journal tools installed. Check that only that addition is removed.
  The cutoff does not remove a live rule or block removal.

Use Samuel’s attended hardware route and
`sudo -n /usr/local/sbin/platform-tofu apply tofu/tailscale FULL_SHA`.
Compare the saved plan against both reviewed policies before confirming.
Require one ACL update and no other changes. Verify the same plan digest,
successful end, empty fresh plan and close in the named journal. Reconcile
any interruption before further action. Never replay an order. Verify
removal live and retain both receipts.

### Historical withdrawal of the temporary witness policy

Use the full reviewed gateway role. Preserve the original journal
`recovery-2059-links-2860`. Confirm no temporary witness client or device
remains. Check that the only policy change removes the witness tag and its
Staff and five-server grants. Keep the three unrelated denial checks.
Use Samuel’s attended hardware route and the exact activated source.
Check the new journal with
`sudo -n /usr/local/sbin/platform-role-direct status recovery-2059-retire-2981`.
For an unused order, `sudo -n /usr/local/sbin/platform-tofu apply tofu/tailscale FULL_SHA`
records the fixed order and saved plan before the existing prompt. Independently
check that plan against both reviewed policies. Only the ACL can change.
A declined prompt, interruption or failed readback leaves the record open.
Reconcile the status before any further action. Never replay the apply.
Require a successful end, fresh empty plan and close in the same journal.

Preserve both journals and status lookups. Retire the one-use guard by
reviewed full role update before another cut with the same policy file.

### Historical Reef 01 retirement (#2779, never replay)

The operator terminated the old server manually after the preview stopped.
The following is historical evidence only. Preserve the journal and reconcile
remaining resources separately. New work follows the [server retirement design](operations/server-retirement.md).

Samuel ordered removal of the old 16 GB Sydney server. Do not wait for a
Home repair. The previous migration used an accepted older restore point.
Deleting 01 destroys its root filesystem, including any later untransferred
writes. There is no rollback of that data. Retain the separately billed 40 GB
work disk because its contents have not been proven identical. Never log in
to 01, restart it, write to its filesystem, or route traffic back to it.

Use Gateway Deploy, the order and queue checks below, the approved installation,
and Samuel's ordinary hardware SSH session. Keep the historical switch failure,
recovery receipts and archive hold intact. Use one exact installed commit for
both steps. No other customer work or tool publication may overlap. Verify a
real 02 reply, service routes, files and the accepted recovery point before
the deletion. Keep Grafana, backup keys and stored archives outside this cut.

In these historical commands, `PILOT_ID` stands for the Reef box ID in the private deployment record.

Each invocation of `sudo -n platform-tofu apply tofu/customers@box-PILOT_ID FULL_SHA`
shows **one** saved plan for independent review. Check its phase, private
identity digest, commit and plan digest before the existing terminal prompt.
The `samuel-direct-reef-retire` account records `reef-2779-retire` separately.
A fresh full plan must agree before each write.

1. **Detach** permits 0 additions, 1 update and 0 deletions. Only the original
   work disk can detach, with live detach set. The published inventory and
   private connector must select the existing 02 server and build SSH address.
   Verify the empty full follow-up and both disks at Vultr. The old server
   stays fenced. Stop if its disk is still attached or its identity differs.
2. **Retire** requires the successful detach receipt on this source. It permits
   0 additions, 0 updates and exactly 2 deletions. Only `prod-gw-PILOT_ID-01`
   and its single-use empty firewall qualify. Verify both absences, the
   complete instance list, retained disk, working 02 and empty plan. Check
   Access, protected services and a real reply again. Keep service records,
   SSH Access and the original tunnel unchanged for separate edge review.

Check `sudo -n /usr/local/sbin/platform-role-direct status reef-2779-retire`
after each step. Match the job, plan digest, identity digest and terminal exit.
An interrupted start, failure or missing result requires read-only reconciliation
of that journal and both provider inventories. Never replay a spent step.
No confirmation or attempt authorizes a different plan. A new source needs
a reviewed continuation if a step was attempted. Ordinary customer writes
and diagnostics remain held by the archive hold. Verify monitoring for 02
separately before any Grafana apply or customer role run. The inventory change
selects a different per-host token and must not rotate it as a side effect here.

### Reef staging for #2779 (historical, never replay)

The following transfer and switch steps are historical. The same provider
command now selects only the two retirement steps above.

Use the activated main commit with the staging checks and the reviewed
second host. Samuel uses the ordinary hardware SSH account. Keep the
production host, its worktree volume and all existing routes in place.
Review the live plan independently before answering the existing prompt.
The fixed order is [Reef staging](https://github.com/arcforgelabs/platform/pull/2779).

```
sudo -n platform-tofu apply tofu/customers@box-PILOT_ID FULL_SHA
```

The rental ran once at #2807. Keep the failed postcheck and require the
verified reconciliation from #2809. Never repeat the build. The transfer
requires the completed preparation record. Check the complete switch preview
before copying any data.

### Prepare the empty Reef replacement

After the verified stage, install the reviewed role with the new fixed sudo entry.
Use the attended hardware session and fresh Staff approval for
`sudo -n /usr/local/sbin/platform-role-direct reef-prepare FULL_SHA reef-2779-prepare`.
The job checks both host identities through the build service and requires the
original server to match current state. It mints a separate backup key scoped
to the second server and runs only the storage and base setup there.
The application, production tunnel and original writer stay unchanged.

Check `sudo -n /usr/local/sbin/platform-role-direct status reef-2779-prepare`.
On an incomplete result, inspect the direct journal, host pins, generation
key and storage under the box lock before a separately reviewed recovery.
Do not replay a mint or accept a changed host key.

### Check the interrupted Reef transfer

For #2779 only, read `sudo -n /usr/local/sbin/platform-role-direct status reef-2779-copy`.
Require the single start at 12:03:46 UTC on 28 December 2026 and both gateway files absent.
Keep the source online. With the reviewed full role active and a separate attended Staff approval,
first read `sudo -n /usr/local/sbin/platform-role-direct status reef-2779-inspect`.
Require the original incomplete inspection ending 13:03:50 UTC. Do not repeat that job.
Run `sudo -n /usr/local/sbin/platform-role-direct reef-inspect FULL_SHA reef-2779-state`.
Read `sudo -n /usr/local/sbin/platform-role-direct status reef-2779-state`. This separate
read distinguishes service and directory states, including fixed marker presence only.
An agents directory alone cannot prove customer history. No file contents are inspected.
The check expects 01 serving with writable storage and 02 inactive and empty. It reports fixed
labels only. It does not prove an offsite backup, repair, resume, supersede the original journal,
or grant permission to replay any job. Hold on any unverified result. Reconcile both writers,
the original receipt and active routing before proposing a separate recovery operation.

### Preserve Reef staging and verify an online backup

Samuel approved preserving the unexpected app folder on 02. This separate phase keeps
01 online and does not supersede the failed copy or authorize a switch. Read the exact
`reef-2779-state` incomplete receipt ending 13:32:45 UTC on 28 December 2026 and check
`reef-2779-copy` for the single recorded start with no hold or receipt. Require the
installed source and both identity pins. Use the attended Staff approval for
`sudo -n /usr/local/sbin/platform-role-direct reef-preserve FULL_SHA reef-2779-preserve`.
Read `sudo -n /usr/local/sbin/platform-role-direct status reef-2779-preserve`.

The job checks for a missing 02 unit, empty work disk and no known customer markers.
It renames the app home to the sibling `.arcforge-reef-2779-before-restore` with
no replacement, syncs the parent and checks the original inode. Leave the folder there
even on later failure. A reversal requires new review, the same inactive 02 identity
and absent live home, with the same no-replacement operation in reverse.

On 01 the service account writes a trial offsite backup under a distinct namespace,
downloads it into temporary storage and checks portability, Knowledge and history.
It tests worktree serialization separately. The trial is not a stopped snapshot or a
source for cutover. Require all three success labels and the completed receipt.
After a partial result retain both hosts, check the fixed stage label, and reconcile
before another operation. Never replay a started job. No change to 01 boot policy.

### Transfer Reef once

Install this version only after both disks and hosts have been checked
and the separate build has succeeded. The shared staff SSH pilot has not
been deployed. Keep the existing group on this box. The two disk targets
and service records pull in the existing SSH application and its policy.
Reject any change to those controls. The scoped plan cannot attest to the
rest of the customer stack.

Before stopping service, run the attended apply command with this commit
and the prepared box. Expect a preview only and no confirmation prompt.
Check the source, plan digest, three service name changes and both tunnel
changes independently. The old tunnel must keep only SSH and a 404 fallback. Stop on any other result. Verify backup access,
service status, disk space and quiet session window before starting.
Keep the build and customer SSH names unchanged during this cut.

1. Use the attended hardware session and fresh Staff approval for
   `sudo -n /usr/local/sbin/platform-role-direct reef-snapshot FULL_SHA reef-2779-snapshot`.
   Require the original interrupted jobs and successful private start. Never
   replay them. Keep the saved folder and the trial directory intact.
   This is an authorized point-in-time restore, with loss of later changes.
   Require the single point from the 04:43 UTC handover of 29 December 2026.
   Download and verify its state and work disk before stopping 01. Refuse a
   missing or ambiguous point. Never upload a replacement or select latest.
   Keep the original work disk read-only through reboot. Require the stored
   checksum, original server ID, knowledge, conversation and worktree evidence.
   Keep all data and keys private. The replacement checks that exact copy
   before activation. The build tunnel stays separate.
2. On a capture error verify the original service, disk and hold after the
   cancellation attempt. If restoration started, treat the replacement as
   the only possible writer. Keep the old service off. Do not retry the
   copy, thaw the old disk or revert traffic to the stale state.
3. Read `sudo -n /usr/local/sbin/platform-role-direct status reef-2779-snapshot`.
   Only after success, run `sudo -n platform-tofu apply tofu/customers@box-PILOT_ID FULL_SHA`.
   Compare the saved plan with the reviewed three proxied service names and
   matching ingress. Check the plan digest and fresh convergence receipt.
4. Verify the public Access challenge, signed hooks, original conversations,
   files, private RPC and recovery protection. Reconnect dropped sessions. Keep
   both servers and the hold through the separate inventory and retirement cut.
   If any check fails, repair forward on 02. A return to 01 requires fencing
   02 first and restoring its latest verified state and work disk together,
   with all subsequent writes and job offsets reconciled.

If the switch reports incomplete, leave 01 stopped. From the clean reviewed
checkout, run `sudo -n platform-tofu plan tofu/customers@box-PILOT_ID --reef-routing`.
This refreshes only the DNS and tunnel targets and their dependencies with
read-only credentials. It skips disk and firewall targets. Compare the three
service destinations and both tunnel settings. A difference or missing evidence
requires reconciliation. This check cannot apply a plan or close the journal.

### ClawRouter Access preview #2377

Samuel can preview the two Workspace policies and the staging status app once
from the installed main commit. Use the private hardware-backed session.
Check the original journal first with the same arguments and the verb
`access-plan-2377-status`. Stop if there is already a record.

```
sudo -n /usr/local/sbin/platform-role-direct access-plan-2377 <release-SHA> clawrouter-2377-groups-plan-01
```

The read-only sandbox checks the reviewed Access tree
`2c5eb3bb48ca42b4d74e4aa8870707ce38f1699b`. Require three additions,
zero changes and zero deletions. The private samuel-direct-access-2377
journal records a filtered summary. Read it again after execution. Reconcile
any interruption or unexpected result without retrying. No plan file is
saved. Applying changes needs a separate reviewed operation.

### ClawRouter Access diagnosis #2377

The original preview is spent. The later apply stopped before its journal
opened. Check the active installed commit and use the separate read-only
journal below in Samuel’s hardware-backed session. Require an empty status
before starting. Read the same status again afterward. Stop on a mismatch,
interruption or any previous entry.

```
sudo -n /usr/local/sbin/platform-role-direct access-diagnose-2377-status <release-SHA> clawrouter-2377-groups-diagnose-01
sudo -n /usr/local/sbin/platform-role-direct access-diagnose-2377 <release-SHA> clawrouter-2377-groups-diagnose-01
```

The private plan sandbox forces a live refresh with plan credentials. Only
fixed condition names and approved field labels reach the receipt. Unknown
fields are grouped under other. The unit deletes the plan on exit. An end
event with exit zero confirms collection only. Even no-stop-flags describes
only this new read. Keep the original apply guard and both earlier journals.
To withdraw the route, remove its exact admission and helper in a reviewed
role release and preserve the journal.

### ClawRouter Staff policy comparison #2377

The first read ended with resource drift on the existing Staff policy.
Keep its journal spent. For the separate follow-up, use the same attended
read-only procedure with the second exact order. Check the installed release
and require an empty second journal before running the comparison once.

```
sudo -n /usr/local/sbin/platform-role-direct access-diagnose-2377-status <release-SHA> clawrouter-2377-groups-diagnose-02
sudo -n /usr/local/sbin/platform-role-direct access-diagnose-2377 <release-SHA> clawrouter-2377-groups-diagnose-02
```

Read the status again. Compare the six results for the original Staff rules,
optional controls, Console destinations and provider, policy order, refreshed
policy and attachment count. Missing control keys leave controls unknown
unless a visible mismatch takes precedence. Explicit null can match an unset
source field. This comparison cannot prove effective MFA. The equal-json
label means the two visible objects compare equal. It cannot rule out changes
to hidden state. A successful read never authorizes an apply. Stop on any
difference or uncertainty. Withdraw the second order by reverting only this
route in a reviewed release. Retain both private journals.

### Reef Home sandbox requirement #2779

The one-use Staff command
`platform-role-direct reef-home <installed-sha> reef-2779-home-record` requires the
successful runtime receipt, retained hold and the original Home start-only
record from 16:11:15 UTC the SDK start at 22:49:38 UTC and the verification start at 23:52:54 UTC on 29 December
2026. Also require the policy start at 00:51:41 UTC on 30 December 2026.
Require the terminal check start at 01:35:34 UTC on 30 December 2026.
Keep all five attempts closed to replay. Preserve a transcript writer claim
only when it matches the completed run ID, the lifecycle has ended with a
terminal status at least five minutes ago and no delivery or restart is pending.
An old timestamp alone cannot establish completion. Never clear a writer claim. Hold shared tools and role locks
before approval through completion. First verify the original chat and
history. If sandboxing is already required, return without writing.
The patch can only require sandboxing, remove sandbox opt-outs and native
consent, reduce full access to guarded and redirect gateway execution to the
sandbox. Active writers, pending work, shares and device placements stop it. Use the unit's Node launch entry to find the installed package.
Check the live Node executable, package identity, version and pinned SDK files. Accept only the exact original or
promoted inventory record. Neither selects the destination. Always use the
fixed 02 build address and verify the hostname and recorded 02 instance ID
before running the repair. Ordinary maintenance still requires promoted outputs.
It cannot choose a different agent, session, sandbox mode or destination.
Use the standard exclusive customer window with no concurrent turns. Confirm
the running version and a working isolated conversation before approval.
Test offline with `node tests/reef-home-fixture.mjs <installed-package-directory>`
from the gateway-runner role using an isolated OpenClaw 2026.12.23 install.

Only the existing Home entry is eligible. The pinned OpenClaw host reader and patch callback must expose
the entire stored entry without omissions. Compare the primary row plus the
three supported snapshot fields and ordered participant identities. Require
the linked records (including contribution counts) to stay unchanged. Do not retry an incomplete receipt.
Reconcile metadata, transcript continuity and the active writer before planning
further work. Never roll back by dropping sandbox requirements. After success,
reopen Home through its button, check earlier messages and get a fresh reply
on 02 under the same operator role. A titled conversation is separate.

### Reef 02 sandbox selection #2779

The one-use Staff action `platform-role-direct reef-engine <installed-sha> reef-2779-runtime`
checks the retained switch, forward and start-only engine receipts.
The prior environment stop stays recorded. An absent Docker address permits
a trial with the verified user socket. An unexpected address always stops it. Only the build address of 02 is contacted.
The unprivileged probe verifies the instance ID, isolated profile, live service binding,
local client and rootless daemon. It refuses existing settings. Only a reproduced
system socket denial and a successful temporary context trial allow a new user
context. A failed final check removes only unchanged files it installed. Treat
uncertain output as requiring reconciliation. Never replay or redirect to 01.

The result covers Docker CLI selection only. Verify a real sandbox reply and
read-only HubSpot status separately. No change to networking, groups or services.

### Console release #2766

Use the full installed main commit containing the reviewed 958ead5e Console
and the release tools. Verify the #2588 deployment and rollback assets,
refresh the private D1 recovery bookmark and confirm exactly 42 migrations
through 0043 before starting. Keep the previous Worker serving traffic.

Use the hardware login and Staff approval for the fixed migration batch.

```
sudo -n /usr/local/sbin/platform-role-direct console-d1-0055 <release-SHA> console-2766-d1
sudo -n /usr/local/sbin/platform-role-direct console-d1-0055-status console-2766-d1
```

Require a successful journal and fresh D1 history showing 54 entries through
0055 before opening the Worker order. On interruption stop and inspect
history. Only a complete batch can be reconciled with
`console-d1-0055-reconcile <release-SHA> console-2766-d1` on the same
launcher. Never replay a partial write. Seek separate recovery approval.

After owner review, production release confirmation, that install and its
receipt check, use Samuel's existing hardware session on prod-forge-gateway.

```
sudo -n /usr/local/sbin/platform-role-direct console-plan-2766 <release-SHA> console-2766-release
```

Use the same arguments with `console-plan-2766-status` for readback. The
plan refuses a commit without an install receipt or without the reviewed
Worker. It also refuses while an earlier Console order is unfinished. It
opens the order once in the private samuel-direct-console-release journal,
binds it to that commit, runs the installed read-only sandbox and records
exit and a filtered summary. Expect 0 to add, 1 to change, 0 to destroy, and
only the Console Worker.

Keep the order open. A missing end, unexpected change or missing counts needs
reconciliation. No replay. The summary cannot prove the absence of hidden
changes. This entry cannot apply, close the order, run migrations or grant
additional access.

Then the same hardware operator runs the following command at an attended
terminal, with the same commit.

```
sudo -n /usr/local/sbin/platform-tofu apply tofu/console <release-SHA>
```

The apply owner checks a fresh protected saved plan under the stack lock
before the normal approval prompt. Require independent confirmation of the
exact Worker and 226-file asset manifest, unchanged 39 bindings and listing
records, D1 retained and pilots, attachments and Staff preview off. Decline
on drift. Preserve both journals and check production traffic, fresh assets,
bindings and authenticated owner views. Stop on unexpected results. A Worker
rollback requires separate review and leaves D1 data in place.

### Console D1 history

After the gateway owner installs the reviewed tool and verifies the active
source and receipt, an admitted ordinary operator can use
`sudo -n /usr/local/sbin/platform-console d1-history <active-reviewed-main-SHA>`
in the pinned hardware SSH session. Use a full commit ID. The job uses
the existing Console plan slot with D1 Read and the database ID from
the Console stack. It accepts no SQL or database argument. It checks the
pinned manifest and files and reads only the ordered migration names.
Do not substitute an apply token if the read is unavailable.

Compare the result with `ui/worker/migrations/SHA256SUMS` at the same commit.
At 0055 that file lists 54 migrations, because there is no 0019. Before the
update, require 42 verified entries through 0043 and pending numbers 0044
through 0055. After a separately approved update, expect 54 entries through
0055 and an empty pending list. Any other result requires reconciliation.
The reader refuses a history of more than 200 entries. The observation neither verifies table contents
nor approves a write. Keep the existing migration, backup and restore
holds. This reader does not add a certificate command or change sudo rules.

### Console release evidence

Samuel can read the stored Worker and asset manifest hashes from a clean
reviewed checkout with `sudo -n /usr/local/sbin/platform-tofu plan tofu/console --console-baseline`.
The sandbox uses only backend read credentials and returns the state serial
and two hashes. It does not refresh Cloudflare. Treat this as historical
evidence and reconcile it with the active version and private saved plan.

Use the same hardware session after verifying the installed receipt.
Run `sudo -n /usr/local/sbin/platform-console release-status <active-reviewed-main-SHA>`.
This reads the local apply floor and the active and previous
[deployments](https://developers.cloudflare.com/api/workers/deployments/methods/list/)
of arcforge-console. It uses the existing Console plan slot for
[version metadata](https://developers.cloudflare.com/api/workers/versions/methods/get/).
Keep the receipt private. Compare traffic weights and binding names, types
and target hashes before and after a cut. No binding values are printed.

Stop on missing scope, unexpected traffic, pilot bindings, drift or a missing
rollback target. Do not substitute an apply credential. The previous deployment
may itself be unsuitable. Record the healthy active version before a cut and
verify rollback compatibility separately. The runner writes the floor before
apply. Require a successful job journal, matching live evidence, reviewed
plan and bundle before attributing a version to source or choosing rollback.

### Direct approval for Console D1 through 0041

Install the reviewed gateway role first. This route adds an exact sudo rule,
so the tools-only rollout cannot install it. From the enrolled Windows gateway
session, use
`sudo -n /usr/local/sbin/platform-role-direct console-d1-0041 <active-reviewed-main-SHA> <journal>`.
Check that the terminal names `arcforge-console-orders`, the migration range
through 0041, the active commit, and the journal before approving with a fresh
Staff Keycloak YubiKey sign-in. The gateway checks CI and the exact installed
migrator and manifest. The migrator requires the existing pinned history
through 0027 or later and applies only pending migrations through 0041.

Check the receipt with
`sudo -n /usr/local/sbin/platform-role-direct console-d1-0041-status <journal>`.
If the outcome is uncertain, use
`sudo -n /usr/local/sbin/platform-role-direct console-d1-0041-reconcile <attempted-SHA> <journal>`.
Reconciliation reads the migration history and records whether the complete
prefix is present or a fresh approval is needed for the remaining migrations.

### Reef Console D1 update 0042

Install the reviewed gateway role and check the installed source and receipt.
This separate command is available only to the named hardware operator.
It checks the exact migrator, SQL manifest, CI and live history before
asking for approval. If 0041 is missing, stop. The 0042 job cannot fill
gaps, replay a completed change or run a later migration.

From the pinned gateway session run
`sudo -n /usr/local/sbin/platform-role-direct console-d1-0042 <active-reviewed-main-SHA> <journal>`.
Check that the prompt says only 0042 for Reef diagnostics, the database is
`arcforge-console-orders`, and the commit and journal match. Follow the
Staff link and touch the YubiKey when asked. Check
`sudo -n /usr/local/sbin/platform-role-direct console-d1-0042-status <journal>`.
If the outcome is uncertain, use
`sudo -n /usr/local/sbin/platform-role-direct console-d1-0042-reconcile <attempted-SHA> <journal>`
to read back the result before considering a new attempt. This step leaves
the diagnostics timer and customer feature off.

### Reef channel results, Console D1 update 0043

Install the reviewed full gateway role first. Verify its receipt and active
source. The new checker sends the old result format until the Console
advertises reason support. Keep diagnostics closed during the update.

Run `sudo -n /usr/local/sbin/platform-role-direct console-d1-0043 <active-reviewed-main-SHA> <journal>`
as Samuel on the pinned gateway. Check the Staff prompt for update 0043,
the exact source, journal and `arcforge-console-orders`. The command checks
the pinned files, history through 0042 and existing job table. It adds
one optional reason field. Check `console-d1-0043-status <journal>` on
the same launcher. If interrupted, use `console-d1-0043-reconcile <attempted-SHA> <journal>`
to read the outcome before retrying.

Verify the database before updating the Console Worker. PostgreSQL needs
migration 19 before it serves this version. To roll back the UI, use the
previous reviewed Worker through the normal release process. Leave the
optional column in place. Ask for a fresh customer grant only after the
timer is healthy. Check one result, then end permission and verify the
button and result disappear. A failed call says nothing about whether
channels are connected. Never collect the raw reply.

### Archive job status

For an interrupted production Archive, copy the request marker
`archive-<request UUID>` from its Deploy issue. On the existing enrolled
YubiKey SSH session, use
`sudo -n /usr/local/sbin/platform-role-direct status archive-<request UUID>`
to read the last stop for that exact request in the past 30 days. The command
reports a fixed reason and does not print the service log or retry Archive.

Read this before you plan any step on prod-forge-gateway, and before you ask
Samuel for anything there.

## The rule

There is no sudo password on the gateway, and there is no root shell.
No named workstation is required.
Use the [workstation-loss runbook](runbooks/workstation-loss.md) to select an existing route or recover a personal client.
The admitted identity and physical YubiKey gates remain mandatory.

- Each ordinary key-based operator account (`samuel` and `forge-agent`, `ansible/inventory/hosts.yml`)
  has a locked password (`password: "!"`, `tasks/operators.yml`) and enrolled SSH keys.
  The `samuel` entry includes its hardware backup keys.
- The ordinary `forge-agent@prod-forge-gateway` route uses its enrolled Bitwarden signer on an admitted client.
  Workstation-01 is one existing client, not the required execution machine.
  Haven uses its separate certificate identity for fixed jobs; it does not need this ordinary key.
  Each ordinary agent sign-in sends the high email (Wazuh rule 100304).
- The repo scripts call `ssh prod-forge-gateway` with no user
  (`scripts/gateway`, `scripts/gcp`, `scripts/openbao`, `scripts/tailscale`),
  and the repo does not manage the SSH client config. So `~/.ssh/config` on
  an ordinary agent client must set `User forge-agent` for `Host prod-forge-gateway`.
  Without it the scripts try another user, and sshd refuses them.
  Do not use that alias for the separate personal recovery profile.
- `forge-agent` has its own home on the gateway. `platform-tofu` runs the
  caller's checkout, so make a clean checkout there before the first plan.
- The YubiKey gate is in the operator sudo rule (`sudoers-operators.j2`). An
  account writes (`apply`, `destroy-target`, `new-state-key` and the mint and
  job scripts) only when every key it signs in with is a verify-required
  security key, so each sign-in needs the PIN and a touch. `forge-agent`
  signs in with a plain key, so it runs `plan` and `list-outputs` only. No
  agent has to ask for the gate: an account without a YubiKey cannot write.
- `samuel` is Samuel's own account. Its key is held on his YubiKey, and each
  new sign-in needs his PIN and a touch (#1106). The key is resident and
  made with `-O verify-required`, as `scripts/yubikey-setup.sh` makes it;
  without that option the client does not ask for the PIN and sshd refuses
  the sign-in. A sign-in with this key is record only (Wazuh rule 100305,
  which pins the key's fingerprint); with any other key it sends the high
  email (100302).
- Samuel's client uses its own `Host` entry (for example `gateway-samuel`):
  `HostName prod-forge-gateway`, `User samuel`, `IdentityFile
  ~/.ssh/arc-keychain-yk`, `IdentitiesOnly yes`, `IdentityAgent none`,
  `ControlMaster no`, `ControlPath none` and `ForwardAgent no`. A shared
  connection would let any process of the same local user open a session as
  `samuel` with no PIN, no touch and no sign-in line for Wazuh. With these
  settings alone, local processes are not isolated.
  Samuel uses a trusted personal client and keeps its terminal under his control.
  No particular laptop is required.
  Recover its resident handle from an enrolled key, not from the failed workstation.
- sudo lets an operator run a fixed list of commands, with `NOPASSWD`, and
  nothing else. The owner of that list is
  [`sudoers-operators.j2`](../ansible/roles/gateway-runner/templates/sudoers-operators.j2)
  with `platform_mint_scripts` in
  [`defaults/main.yml`](../ansible/roles/gateway-runner/defaults/main.yml).
  Read the list there; do not trust a copy.
- Any other command makes sudo ask for a password. **That password does not
  exist.** Samuel cannot type it, and Bitwarden does not hold it. Never ask him
  for it, and never write a step that needs it.

Use `sudo -n <command>` so that a command off the list fails at once instead
of waiting at a prompt.

## Manual deployment cuts

Merge is source publication, not a deployment trigger (Platform #960).
CI (`.github/workflows/ci.yml`) runs checks only. No workflow plans, applies
or writes a journal (see **No runner route** below).

For each cut, the operator must name the reviewed main commit, target and
journal before running an existing gateway command. Keep independent
review, required checks, queue admission, the code locks and secret custody.
Record the actual source and result; verify the post-apply plan. A revert also requires its own explicit cut.

- **Host installation:** the existing admitted
  `sudo -n platform-role-self <full-reviewed-main-SHA>` fetches that main
  commit and runs the fixed gateway role under its exclusive lock. Gateway
  role, tools and check invocations require an exact full-commit YubiKey sitting
  at the installed owner; resolve tags/channels to their commit first. Other
  host jobs use only their existing installed, target-bounded wrappers.
- **OpenTofu:** existing ordinary hardware-key operator sudo forms apply
  and destroy-target are preserved. Their public installed command execs the
  installed platform-ordinary-provider parent, which selects only an activated
  exact source and starts the exact original provider child under live context.
  The parent is not a new sudo or certificate menu. It verifies the ordinary
  hardware SSH/sudo session, not ambient root (see Ordinary native admission
  below). Plan prompts, one-resource
  delete validation, locks and monotonic state floors remain in platform-tofu.
  Raw output remains an internal registered-child API; list-outputs is the
  ordinary redacted read. Ordinary non-hardware operators remain read-only.
- **Other modes (#1312):** standalone vultr-place-keys --commit SHA, --only
  and --to remain supported through the same installed parent, with fixed
  identity-state output and existing placement validation. Without --commit,
  the standalone command selects the verified successfully installed snapshot; the caller cwd/marker is not authority. Its
  source helper cannot be invoked directly. Existing fixed order placement
  owners retain their own runtime gates. New-state-key keeps its native gate.

- **No runner route:** the GitHub Actions runner, its OIDC plan gate and
  `apply-merged` are removed. No workflow plans or applies on the gateway.

This source change installs nothing and verifies no live command version.
If the installed wrapper, credentials or target admission cannot perform a
requested cut, stop and record that capability gap. Do not use a root shell,
widen a sudo rule, or invent a new controller to get around it. Old workflow runs
are not revoked by a source merge: reconcile pending or uncertain effects
under their existing Deploy before restoring the read-only workflow after
the separate #960 emergency stop.

### The box user sync

An Owner or admin puts a person on a box, or takes them off, in the Platform
console. The console writes only Keycloak (the account's
`/boxes/<box id>/operate|administer` groups). A root timer on this host,
`platform-box-users-sync.timer` (every 2 minutes), reads those lists for
every `login: arcforge` box and runs `platform-customer-gateway users <box id>`
when a list differs from the last one it applied. That job writes OpenClaw
`allowUsers` and the administrators on the box. Cloudflare Access does not
change: it keeps one rule per account.

- It runs the code of the last gateway role run, never newer main (a merge
  deploys nothing). A box added after that commit is synced after the next
  role run.
- It keeps only a SHA-256 per box, never an address, and prints box IDs and
  results only. Removing the last user closes the box. A missing group or
  no Keycloak answer runs nothing.
- A failed run waits an hour before the same list is tried again.
- Stop it: a role run with `platform_box_users_sync_enabled: false`.

### The batch run

Many agents merge. One batch run deploys all that they merged (piece E).
A merge deploys nothing by itself. An agent or a person starts the run.

- `sudo platform-batch plan <commit>` is the dry run. It changes nothing.
  It lists the files changed from the last good run to the commit, and the
  steps that a run would start.
- `sudo platform-batch run <journal> <commit>` runs those steps at the
  commit, in a fixed order: the role run first, then each dry run
  (`wazuh-manager-check`), then the security manager. It stops at the first
  step that fails.
- `scripts/gateway/batch-map.toml` gives each changed file its jobs. A file
  with no rule stops the run with nothing done. A file that deploys through
  its own record (a stack, a customer box, another host) is named in the
  receipt and runs nothing.
- Role-containing batches are held by installed code, regardless of candidate
  lane metadata. Use the attended exact role wire instead; there is no reusable
  batch approval token.
- Each other step must be in the no-stop lane of `scripts/gateway/lanes.toml` at
  that commit, and must not delete. If not, nothing runs.
- One run at a time: a second run waits in line, then deploys only what is
  still new.
- With no last good run, every batch job runs. If GitHub lists 300 changed
  files, the batch checks both complete file trees against their Git IDs.
  If either tree is incomplete or the lists disagree, the batch stops.
  Older installations still refuse large changes. Use the approved direct
  role update before asking them to compare a large batch.
- A direct role run outside the batch makes the last good run unknown (the
  role writes its commit to `/etc/arcforge/platform/box-users-sync.ref`),
  so the next batch runs every job. A direct security manager run leaves no
  mark: run a batch after it.
- After a manager update, the batch checks that Tailscale, the indexer,
  the manager and the dashboard are active. If that check fails, the
  last good run stays in place. A retry with a matching manager receipt
  checks the services again without repeating the update.
- When every step passes, the commit becomes the last good run
  (`/var/lib/platform-batch/last-good`). Each run writes a receipt in
  `/var/lib/platform-batch/receipts/`.
- `sudo platform-batch status` shows the last good run, the timer and what a
  run at main would do. The evidence field gives the SHA-256 hashes of
  the original last-good file and the receipt it names. A missing or
  unreadable pair gives no proof. An hourly timer writes it to the journal. It changes
  nothing.

The batch timer copies upstream's `update-team-server` cadence: every
6 hours at 05:17, 11:17, 17:17 and 23:17 UTC, with up to 10 minutes of
random delay. It is off by default.

- `sudo platform-batch timer on <journal>` and
  `sudo platform-batch timer off` make or remove
  `/var/lib/platform-batch/timer-on`. No role run is necessary. Turning it
  on is in the YubiKey lane: it needs Samuel's order and a sitting. Turning it off needs neither.
- While that file is missing, the timer runs nothing. The role never makes
  it, so a rebuilt gateway comes back with the timer off.
- A timer run deploys main's newest commit under the record that
  `timer on` named, and names it in its receipt.

Agents are in this loop only to start a run, and to repair a failed run
through a pull request. An agent never edits the live server.

### The order runner (not live)

Samuel's one named exception (account model design review Q1, 11 November
2026): a paid order is the order for one fixed job,
[`platform-order-runner`](../ansible/roles/gateway-runner/files/platform-order-runner).
It may change only `customers/<account>.yaml` (by a one-file pull request
from a branch `order-runner/<order id>` that the required check merges; the
preflight step `order-runner-scope.py` fails any other change on that branch), apply only an exact one-box plan in
that box's own state of `tofu/customers` (`tofu/customers@box-<box id>`) and
new box records in `tofu/console` (the box list may only gain records, and
the order's box is one of them), and run only the fixed
customer jobs. The order's product gives the box its build type through the
catalogue on main, and each build type has its own exact plan list: a
standard box may not make bare metal, and a team server may
not make a Linode. It opens and closes its own journal per order. A
surprise leaves the record open and stops that order; other orders go on. The
third stopped order, bad data from the console or `platform-order-runner halt`
sets the halt latch, and then no order runs. A reviewed pull request
(`platform_order_runner_resume`) and a role run resume one order or the latch.

Removing a paid box ends the service. [Retiring a server](operations/server-retirement.md) keeps that service and its subscription. Never submit a box removal to retire an old machine.

**An Owner's box delete** (platform#819; Samuel's card, 26 November 2026:
the Owner's confirmed delete is the order for that one box, with no go from
him). The account Owner deletes a paid box in the console: they type the box
ID again after a sign-in less than 10 minutes old (`ui/worker/routes/removals.ts`).
The same runner pulls the ask (`GET /api/runner/removals`) when no order is
in work, and checks it again at the point of effect: Keycloak has the asker
as an Owner now, the customer file on main holds the box with the ask's
order, and Stripe's subscription names that order. Then: a last
`backup-now`, the box's subscription cancelled at once (no proration, no
refund; the runner's Stripe key needs Subscriptions write), a one-file pull
request from `order-runner/removal-<id>` that moves the box from `boxes` to
`removed` in the customer file, the box's backup bucket taken out of the
box's own state (`state rm`: the bucket and its copies stay in R2), a plan of
that state that may only delete that box's own resources (never the bucket),
and a `tofu/console` plan that may only take that box out of the box list.
The backups, the backup passphrase in OpenBao and the box's Keycloak groups
stay. Its journal is marked `order-runner:removal-<id>`; a stop marks the ask
halted, and `platform_order_runner_resume` with the ask's ID lets it go on.

**An Owner's box resize** (platform#814; Samuel's card, 26 November 2026:
two bigger Team sizes, draft until he locks their prices). The account Owner
picks a bigger size of the box's build in the console
(`ui/worker/routes/resizes.ts`); only sizes in `tofu/console` `box_resizes`
are offered, and that list takes only catalogue sizes with a locked price.
The runner pulls the ask (`GET /api/runner/resizes`) after the box deletes,
and checks it again: Keycloak has the asker as an Owner now, the customer
file on main holds the box with the ask's order, the size is bigger (the
catalogue's `grows_from` and the build's plan list: up only), the
subscription is active with no discount, and in live mode the size's price is
locked. Then: Stripe moves the subscription's one item to the size's price
(`always_invoice`: the prorated part is charged now; a card that fails stops
the ask before the box changes), a one-file pull request from
`order-runner/resize-<id>` that gives the box its `plan` line, and a plan of
the box's own state that may only update the host's plan in place, applied,
then an empty plan. Vultr restarts the box once. The runner's Stripe key needs
Subscriptions write and Products read. Its journal is marked
`order-runner:resize-<id>`; a stop and a resume work as for a delete.

The gateway keeps no order state that a rebuild loses. The progress of each
order, its stop and the halt latch live in the console order record
(`runner_orders.progress` and `runner_halt`, `ui/worker/runner.ts`). The
runner signs each progress value with a key that comes from its own runner
token secret, and it refuses a value that it did not sign. A rebuilt gateway
with the same runner token reads them back, and each order goes on from its
last finished stage. `/var/lib/platform-order-runner/` holds only scratch:
saved plans, the host's copy of the halt latch, and a note of each built box
for `platform-box-users-sync`.

`platform-tofu` admits it (`PLATFORM_TOFU_JOB=order-runner`, root only, no
terminal) for four commands on the own state of one box
(`tofu/customers@box-<box id>`) and on `tofu/console` only:
`init`, `plan` saved under `/var/lib/platform-order-runner/`, `show -json` of
that file, and `apply` of that saved file (and, in the own state of one box
only, `state rm` of that box's own backup bucket for a box delete), with any `TF_CLI_ARGS*`,
`TF_DATA_DIR` or `TF_WORKSPACE` removed. The shared state of `tofu/customers`
(the support group, the build token) is closed to it. Every other raw command or stack is
refused, so the runner applies only a plan that its own checks have read. This
guards against the runner's own mistakes; it is not a boundary against root.

The role installs it as a root-only file with a pool of worker timers of
about 60 seconds (`platform-order-runner@<n>.timer`, three by default:
`platform_order_runner_workers`). Each worker takes a lease on one order, so
several orders build at the same time: each box has its own OpenTofu state
and lock, two orders of one account run one after the other, and only the
`tofu/console` stage runs one order at a time (an order that finds it busy
goes on at a later pass; a worker never waits for it under the role lock).
Nothing runs it: the timers stay
stopped while `platform_order_runner_enabled` is false, and each service runs
only when `/etc/arcforge/platform/order-runner.enabled` exists. The
activation journal sets both with one reviewed pull request
(`platform_order_runner_enabled: true` in `ansible/inventory/hosts.yml`,
group `gateway`): its role run starts the timers and
writes the marker. No person writes the marker by hand, and `false` removes
it at the next role run. The runner is in no sudo rule, so the same role run
shows its gates (task "Show the order runner gates"): `preflight: every gate
holds`, or one `blocked:` line for each missing gate (the enabled marker, the
halt latch, the runner API token file, a read-only Stripe
key). Both key files are placed as code, with no root shell:
`sudo -n platform-console runner-token main` copies the console API token
from the `tofu/console` outputs, and `place-key
order-runner/stripe-restricted-key` takes the Stripe key on stdin. Until the standing backup-key minter exists, stage 7 of
each order waits: the runner asks once on the order's journal for one
attended `mint-token mint <box>-gw-backups ...` (the line is in the comment)
and goes on at its next tick once the key file is there. Each stage's time is
on the closing comment of the record.


### First rollout from a pre-snapshot role owner

A pre-snapshot platform-role-self process cannot call the new finish_install
hook: replacing its file does not replace the Python code already running.
Treat the first cut as two recorded stages, not as successful source activation
after the first Ansible exit.

1. Name one reviewed full main SHA, the existing gateway target and Deploy
   record. Samuel uses his existing FIDO SSH entry (for example gateway-samuel),
   with a fresh connection, expected enrolled hardware-key fingerprint and
   actual PIN/touch authentication, then the existing fixed sudo command:
   sudo -n /usr/local/sbin/platform-role-self <SHA>. Verify this actual SSH
   session's invoker/authentication; do not infer it from SUDO_USER, a TTY or
   root-owned bytes alone. The baseline home-directory key-selection defect
   does not erase a proved fresh FIDO authentication for THIS connection; it
   does prevent treating all sessions of that UID as proved. The new role
   publishes hardened root-selected trust for future native admission.
   The prepatch certificate role-run wire is ungated and rejected in a
   sitting: it is not the first-stage physical code-adoption proof. Do not
   invent a window claim that its old owner does not consume, or use the
   not-yet-installed Haven client-refresh wire to bootstrap this route.
   This uses the same role installer and role lock, not a new installer,
   sudo menu or root shell. Collect its terminal receipt before proceeding;
   reconcile unknown/failed installation rather than assuming success.
2. Start a **new process using the newly installed owner**, with the **same
   SHA and target**, through a **fresh exact `role-run <SHA>` sitting**. The
   newly installed selector now requires that exact sitting, unlike stage one.
   This is the normal full role run again, not a root shell or a new operator
   target. The new owner must finish Ansible successfully and verify installed
   bytes/modes against
   that source and activate its immutable source snapshot. Collect this
   terminal receipt too. Repeating the same SHA passes the monotonic floor;
   it does not authorize an older cut.

Between stages, current, the installed floor, a box-user pin and a successful
old-owner Ansible exit are **not** source activation. Installed automation
selecting the new SHA must refuse without its verified receipt. Do not forge
that receipt, copy a marker, borrow an old SHA, relax custody or grant a shell
to bridge the gap. Stage two failing or losing verification leaves the new
source unapproved; preserve prior snapshots/shelves and reconcile through the
same admitted owner. A check run does not activate source. Once stage two
succeeds, use the existing target-bounded installed automation and its existing
runtime gates; data-only reuse does not need another code-install touch.
The existing 1646 environment plan/reconcile wires remain no-stop reads: their
selected SHA must already have an activated snapshot. Missing activation goes
through the role owner above, not a fabricated sitting for a read-only wire.
The environment apply keeps its existing runtime gate and saved-plan ID.

Offline proof: the [pre-snapshot main fixture](../ansible/roles/gateway-runner/tests/fixtures/pre-snapshot-role-self-main.py)
preserves the old main without an activation hook;
[test-approved-source.py](../ansible/roles/gateway-runner/tests/test-approved-source.py)
runs that main, then a failed and a successful new main at the same SHA,
with an actual fixture installer and real snapshot/receipt verification.
The historical selector admission fixture in test-platform-go-claim proves
old certificate role-run is ungated and rejected in a sitting; it does not
authorize initial code adoption or establish a physical SSH/key turn. Composed job-context tests run the actual
dispatcher, owner and mint-token Unix window for WARP profile/environment apply,
including missing/wrong/replayed entries and no-stop plan/reconcile.
Physical admission, root installation and production identity still require
the recorded rollout.

### Stable installed diagnostics and approval boundaries

`role-status FULL_SHA` selects `platform-role-self status FULL_SHA`. It uses
installed code only. It reads no credentials, downloads no source and runs no
Ansible. Its sanitized JSON reports the installed floor, full-role success,
activation and fixed dependency availability. A missing activation is a result,
not a reason to execute candidate code. Dependency `present` proves custody and
bounded readability, not provider permission or functional readiness.

Role failures report a fixed `phase` and `execution: not-started` before
candidate execution. Once execution starts, absent success means `unknown`.
Raw error text, paths, credentials and candidate diagnostics are not part of
this reader. Old job output has no new phase evidence. Installing this reader
once still needs normal hardware-approved code adoption. Later status reads
do not require source activation or another installation.

The cleanup check uses only `plan/stripe.env` and a GET-only client. It never
loads `apply/stripe.env`. Widgets plan uses read-only DNS, tunnel and R2 state
credentials. Bootstrap-plan still mints powerful temporary keys and stays gated.
RoboForge comparison uses the installed fixed GET adapter and two literal SSH
reads on the pinned team host. It never runs candidate Ansible. The build SSH
key and Access token stay in installed transport code, not a candidate playbook.
Apply, mint, access changes and enrollment keep their native gates.

Source changes prove no live credential scope. The coordinator must verify the
actual plan slots and installed bytes before accepting these lanes. See the
[boundary acceptance and legacy continuation gap](operations/gateway-approval-boundaries.md).

### Ordinary native admission is not ambient root

The ordinary sudo and native UID policy share one all-primary-and-backup
hardware eligibility macro. SSH trust for these accounts is selected only
from root-owned /etc/arcforge/platform/ordinary-ACCOUNT.authorized_keys;
user home/.ssh contents are not an authentication source. Full per-user SSH
configuration must be publickey-only, with no alternate CA, principals or key
command. Eligible accounts additionally accept only verify-required hardware
algorithms. Every configured primary and backup key is retained.

The installed native parent verifies kernel UID/audit SSH lineage, the bounded
classic sudo exec/monitor shape, exact argv/start ticks, real shared SSH socket,
and the role-published trust bytes. Root sudo, certificate/plain/mixed accounts,
su transitions and unknown process/PAM layouts fail closed. This admits a
hardware-authenticated SESSION, not a new physical touch for every command.
After trust/eligibility changes, reconnect over SSH: sessions authenticated
before the root-controlled policy cannot bootstrap effects. Actual native
sudo/SSHD/PAM/audit/connection qualification is a rollout prerequisite; a TTY,
copied SUDO_* or an eligible name alone never substitutes.

The Ubuntu 26.04 source adapter accepts only the stock root-custodied
/usr/lib/openssh/sshd-session image for both the post-auth user child and its
direct root monitor, with matching sshd-session: titles. The listener remains
/usr/sbin/sshd and must be the managed ssh.service MainPID. Pre-auth sshd-auth,
mixed images/titles, alternate paths/configs and arbitrary SSH ancestors are
not admitted. The source-derived fixture in
ansible/roles/gateway-runner/tests/fixtures/native-sshd-ubuntu2604.json records
official Ubuntu 1:10.2p1-2ubuntu3.8 source/patch hashes and the post-auth fork
and shared-socket contract. It is not live /proc or native-login acceptance;
classic sudo, PAM/audit and hardware-key eligibility must still be qualified
on the actual target. No version-string or process-basename fallback grants
privilege. The existing Ubuntu 24.04 monolithic shape remains supported.

Standalone vultr-place-keys without --commit selects the successfully
installed snapshot, independent of caller cwd or marker. Explicit --commit,
--only, --to and --dry-run keep their existing validated behavior.

## Protected Fergus token placement (source only)

The fixed ordinary hardware-only `platform-fergus-release-token place|reconcile
<FULL_SHA>` source is described in [the placement runbook](operations/fergus-release-token.md).
It adds no certificate/agent wire, no caller destination and no CI credential.
Attended private pipe input, exact live protection and publisher identity,
activated source, existing locks and native hardware admission remain required.
A global durable intent permanently prevents replay, including uncertain effects
and remote deletion. GitHub upsert has no CAS; managed writer exclusion is a
rollout prerequisite. Source support does not install or place anything; the
shared f02 coordinator retains attended full-role installation ownership.

## What an operator can run

At the time of writing (check the owner files above):

| Form | Use |
|---|---|
| `sudo -n platform-tofu plan tofu/<stack>` | Plan from any checkout |
| `sudo -n platform-tofu plan tofu/customers --reef-support-verify PLAN_SHA256` | From the reviewed Reef plan checkout, verify the retained Reef plan and shared state with read-only credentials. This check prints the saved receipt with `state_verified: true` on success. It grants no approval or apply permission. |
| `sudo -n platform-tofu apply tofu/<stack> FULL_SHA` | Apply activated source after verified ordinary hardware SSH/native admission and the existing plan prompt |
| `sudo -n platform-tofu destroy-target tofu/<stack> EXACT_ADDRESS FULL_SHA` | Same admission; the saved plan must delete exactly that one resource |
| `sudo -n platform-tofu new-state-key tofu/<stack>` | Print a new encrypted state passphrase file |
| `sudo -n platform-tofu list-outputs tofu/<stack>` | Read the stack's outputs (addresses, IDs). Each sensitive output shows as `<sensitive>` |
| `sudo -n platform-tofu plan\|list-outputs tofu/customers@box-<box id>` | The same read-only forms on the own state of one customer box ([tofu/customers](../tofu/customers/README.md#one-state-for-each-box)). It has its own lock, so it runs beside other boxes |
| `sudo -n platform-testbox plan main` / `sweep <journal> main [<plan id> ...]` / `show <run id>` | Internal test boxes: `plan` shows the plans, cost and Crabbox commands and calls no provider; `sweep` makes, tests and deletes one cloud box per enabled plan from main's code; `show` prints one run's manifests and the Crabbox machine lists taken after each plan |
| `sudo -n platform-island plan <main commit>` / `probe <journal> <main commit>` / `sweep <journal> <main commit>` / `show <run id>` | The staging island on Boat ([plan](plans/staging-island.md)): `plan` shows the Boat calls and cost and calls no provider; `probe` starts one small sandbox, reads what a box gets there and deletes it; `sweep` deletes every island sandbox that no run holds. Arc's wires: `1645 island-plan <sha>` (no stop), `1645 island-probe <journal> <sha>` and `1645 island-sweep <journal> <sha>` (YubiKey) |
| `sudo -n <script> ...` for admitted `platform_mint_scripts` entries (the internal context parent is not a sudo entry) | Mint or place a key (`mint-token`, `linode-mint-token`, `place-key`, ...), run a role or job (`platform-role-self`, `platform-openbao`, `platform-wazuh`, `platform-workstation`, `platform-customer-gateway`, `platform-staff-keycloak`, `platform-console migrate|stripe-values|runner-token`, `platform-order-setup vultr-keys|stripe-state-key|state-buckets|stripe-state-keys|state-setup|console-key-scopes|keycloak-host-key-scopes <main SHA>`, `backup-key <box id> <main SHA>`, `twilio-box plan|apply|release <box id> <main SHA>` and `twilio-box list`, `place-key|replace-key <slot>` and `remove-key vultr-owner`), staff Keycloak jobs |


These forms are internal registered-child interfaces, and **no operator can run them directly**:
`platform-tofu tofu ...` (any tofu command, for example `-var`, `-replace`,
`-refresh-only`, `state rm`, `init -migrate-state`), `platform-tofu output`
(`-json`, every value). Root alone does not grant these child interfaces. These sudo rules grant no ROOT shell (`sh -c`, `bash -c`) or execution of a
script by its path in a checkout. Ordinary unprivileged SSH shells remain available.

## Dedicated OpenClaw certificate operator (#781)

This is a separate, disabled-by-default arc-operator account, not a shared
samuel login and not an entry in platform_operators. Its own owner files are
operator-cert.yml and openclaw-operator-{sudoers,sshd}.j2 under gateway-runner.
Its root routes are additions that must be reviewed with this PR:

- Exact fixed job plus full 40-character lowercase reviewed main SHA, for
  example `role-run SHA`: only
  platform-role-self, Wazuh manager/status, and agents on prod-forge-gateway or
  prod-keycloak. Sudo argument regex independently excludes main aliases and
  optional flags. The forced command admits no shell, PTY or forwarding.
- Exact 781 device-pickup PID: root-owned platform-device-pickup returns only
  that live process/start-bound, short-lived root-owned 0600 approval record. Numeric
  PID only; no caller-supplied file/path. This deliberately gives the certificate
  operator a private sign-in link and comparable code, not a staff token.
  Never send stdout to job/CI logs. Native delivery requires the verified private
  audience and expected parent path. Compare the code on the Keycloak page;
  the page shows only the code (and the client name when Keycloak shows
  consent), not the job or parent path, which stay in the private message.
  Where a consent screen is shown, check the vendor-parent client name
  before granting access; deny any other client. Do not treat consent_required
  as a guarantee: Keycloak may reuse a prior grant or skip undisplayed scopes.
  The matching code detects stale links or typing errors, not their origin.

Haven and Aegis each have the source-defined `846 team-MODE SHA` lifecycle
scope: check/layout/apply/sandbox-test/restore-test via fixed platform-team-gateway.
Haven uses its own arc-operator account; Aegis retains aegis-operator.
Scope 846 is not approval: the actual queue/job, fresh fingerprint, worker
Deploy, private effect admission and the code locks remain prerequisites, not
checked by this selector. See the exact protocol
and activation limits in [operator route](gateway-operator-route.md#team-lifecycle-scope-846).
No arbitrary Tofu, mint, destroy, keys, model-login or arbitrary target is admitted.
The separate Arc-only `tofu-plan-console SHA`, `tofu-plan-keycloak SHA`,
`tofu-plan-customers SHA` and `tofu-plan-estate SHA` requests use a fresh
main-bound checkout and the existing read-only plan
sandbox, never direct platform-tofu sudo. The Arc-only
`1066 customer-check-c0test SHA` runs only
`platform-customer-gateway check c0test SHA` (Ansible `--check --diff` on the
test box; its secret tasks are `no_log`): no apply, `users`, other box or
`main` alias. They add no apply permission or
secret grant to Arc or Aegis; see the [bounded plan activation checklist](gateway-operator-route.md#bounded-read-only-console-and-keycloak-plans-1020).
Deploy gate step 4 adds Arc-only routes for the no-stop job types of
[`scripts/gateway/lanes.toml`](../scripts/gateway/lanes.toml), each at a full
reviewed main SHA and with no other argument: `tofu-plan-<stack> SHA` for every
stack but `bootstrap`; `customer-<mode> <box id> SHA` for the modes check,
apply, users, sandbox-test, backup-now and restore-test (never `model-login`);
`staff-keycloak-check|apply SHA`; and for OpenBao only the dry runs and
read-only checks (`openbao-playbook-check`, `-raft-playbook-check`,
`-unseal-playbook-check`, `-agent-check`, `-raft-check`, `-snapshot-check`,
`-transit-check`, `-gate`) and one apply, `openbao-agent SHA`
(`platform-openbao agent SHA`: the certificate sign-in agent on each machine in
`openbao_agents`). Run `openbao-agent-check` at the same SHA first. If the
agent apply stops Arc's own certificate, a staff operator repairs it on the
attended route. The other real OpenBao playbooks and every key step stay
with a person. A journal and the code locks still apply.

For `tofu-plan-github SHA`, installed `platform-reviewed-plan` first performs
a fixed read-only App inventory of Platform’s `leak-guard` environment, then
continues the existing sandbox plan. The embedded reader must exactly match
the selected reviewed main source. Its separate, repository-restricted
Actions-read token stays in installed code; the contents-read source token and
`plan/github.env` are unchanged. No new selector, sudo grant or App permission
is granted. Complete bounded inventory can report `absent`, `empty-default`
(the exact null-policy workflow default, unchanged on reread) or
`main-only-protected` (only the exact main branch policy, also reread). HTTP
errors never establish absence. Only affirmative null skips the unavailable
policy-list endpoint. The bounded receipt records repository, source, shelf
and inventory result; a separate plan receipt records the subsequent exit
code. Inventory success is not plan success or live protection activation.

This is a diagnostic precursor only. Installing its reviewed tool shelf is
a separate admitted live operation with its own journal. #1646’s environment
cut and #1981 remain held pending actual gateway App evidence and their own
review/admission; this source change does not release those holds, place a
key, activate leak-guard, publish Fergus or install a plugin.

**Consumed leak-guard environment reconciliation (#1646)**

The fixed Arc/Haven-only wire is
`1646 leak-guard-environment-reconcile SHA PLANID`. SHA selects the **new
reviewed main source installed on the gateway**, not the consumed apply's
source; PLANID is the original immutable manifest hash. Use the existing
journal/job route. This is a read-only diagnostic, not another apply sitting.

The stack lock and shared gateway-role lock remain held. Admission checks the
selected source against the current state floor and installed owner, validates
root-only manifest/binary custody and the binary digest, requires original
status `applying` or `applied`, and proves original floor → consumed source →
current floor → selected source ancestry on main. Observation does not require
an unexpired plan or equality with the original tool shelf. This exception is
**read-only**: an expired consumed record can be observed, never replayed.
Apply's expiry, shelf, state and one-shot guards remain unchanged. Reconciliation never marks the old job complete, rewrites
saved status, or advances the state floor.

Only `plan/github` credentials reach OpenTofu. The sole target is the existing
leak-guard main policy and its environment dependency. A private binary plan
with detailed exit status and private JSON produces a separate receipt:
`empty` (exit 0), `plan-error` (exit 1), `bounded-drift` (exit 2), or
`refused` for malformed, inconsistent or out-of-bound evidence. Nonempty
output changes, refresh drift (except the exact no-delay representation below),
deferred changes, imports, moves, replacements and unrelated mutations are refused.
The observation parser recognizes only one refresh update of the fixed
leak-guard environment whose sole difference is wait_timer null ↔ integer zero,
with both complete policies desired and all other fields (including computed
IDs) strictly identical. Unknown fields, active/invalid metadata, moves,
imports and additional drift rows remain refused. The receipt preserves
`drift_facts` and reports `recognized_refresh` with canonical `no-delay`;
it does not claim refresh drift was absent. This follows the pinned
[GitHub provider v6.13.0 source contract](https://raw.githubusercontent.com/integrations/terraform-provider-github/v6.13.0/github/resource_github_repository_environment.go):
Read uses `d.Set("wait_timer", nil)` when absent, while Create/Update uses
`GetOk` so integer zero is not set. This equivalence alone never verifies a
plan: exact desired no-op resource rows, exit 0 and independent live preflight
verification remain mandatory. The fresh apply-plan guard is unchanged. No arbitrary resource names, provider
values or diagnostics leave the private files. Only the two fixed addresses,
validated desired policy fields, allowlisted changed field names and actions
can appear. The existing actual-App reader separately verifies the exact
paginated live policy, including when the provider plan fails. Only an empty
plan **and** successful live verification yield `verified-read-only`; this is
not proof that the old apply job completed. Future applies use the same safe
post-plan classifier and still consume before any effect.

Installation requires the **full gateway role**, not just a tool-shelf update:
the forced-command selector is a separately installed plain file, and the
Arc-only sudo rule must also be installed. Source tests do not establish live
installation, credential capability or provider acceptance. No diagnostic
receipt releases activation, key placement or other explicit holds.

The separate Arc-only `1118 tofu-apply-<stack> SHA <add> <change>` runs
root-owned platform-reviewed-apply for `tofu/prod-forge-openbao`,
`tofu/grafana`, `tofu/stripe`, `tofu/console`, `tofu/clawrouter-access`, `tofu/keycloak`, `tofu/keycloak-host`, `tofu/vultr-identities` or `tofu/website` only. It applies the saved plan
only when it is exactly the journal's creates and updates, with no
delete, replace, import or move, then checks that a second plan is empty; see
[bounded reviewed apply](gateway-operator-route.md#bounded-reviewed-apply-1118).
`1196 stack-state-key-<stack> SHA` and
`1196 stack-keys-<stack> SHA` (clawrouter-access, clawrouter-router or
website) run the first set-up of that stack
(platform-stack-setup): its state key as ciphertext, and its plan and apply
key files under one device approval for the listed steps; see
[first set-up of a stack](gateway-operator-route.md#first-set-up-of-a-stack-1196).
`tools-run SHA` fills the tool shelf of a commit beside other jobs
(`platform-role-self tools`). `role-check SHA` runs the whole role in check
mode with its diff; candidate code still executes and needs a hardware turn.
Resolve release tags/channels first; all three require a full commit in both
sitting and invocation (see release channels in releasing.md).
On `prod-forge-gateway`, a role check with less than 10% of the root filesystem
available reports allocated bytes on the root filesystem and below
`/var/lib/platform-role`, the largest
role and check source copies, and the sources referenced by role markers,
box-user sync, the retained #1607 release, or visible process working directories,
executables and open file descriptors.

The root scan stays on the root filesystem. It reports known system directories
of at least 16 MiB. Their totals include private subtrees, but the report does
not print those subtree names. Directory totals overlap with their parent
totals. The difference between filesystem usage and the scan is a diagnostic
signal. It can include filesystem metadata, deleted files held open, files
hidden by other mounts, and changes during the scan. A timed-out or partial scan
is reported separately from the role copy inventory.
On a complete root scan, the customer gateway workspace totals break down
backups, imports, device data, and job directories. The job totals distinguish
source checkouts from temporary read and data checkouts. The report keeps
customer IDs and checkout paths private. Smaller directories and other files
are included in the remaining allocated bytes.

The report is a point-in-time inventory. An unreadable pin or absent process
reference does not establish that a copy can be removed. The inventory adds
no deletion step. For a read-only inventory, invoke the wrapper at most once
for a new reviewed commit. Reconcile refusals or uncertain runs from their
job receipts. The wrapper stages source before approval and replaces earlier
staging of the same commit, even when candidate execution never starts.

The #2296 cleanup runs before the rest of the approved full role on
`prod-forge-gateway`. It uses the eight named `check-<sha>` copies
from `direct-2296-disk-inventory-20261213`. It preserves the inventory
copy, prior rollback copy, pinned and retained sources, process references,
and mounted paths. Bare role copies remain outside its scope.
The cleanup records its own one-time receipt under `/var/lib/platform-role`.
The original #2157 receipt stays in place. A private mount namespace blocks
mount propagation during cleanup. The job moves eligible copies away from
their live names and rechecks process references before deletion. It checks
for at least 1.5 GiB currently available before continuing the role.
Consult the receipt after an uncertain result. The job also
reports allocated bytes visible in deleted, open files on the root filesystem.
Interpret that count alongside any unreadable process entries.
`keycloak-playbook SHA` runs `platform-keycloak playbook`: the customer
Keycloak role run at reviewed main. The gateway fetches the pinned theme JAR
with a read-only token and checks its SHA-256 (#1333). Lane no-stop, like
`staff-keycloak-apply`.
`keycloak-connector-install SHA` starts a second connector on prod-keycloak.
`keycloak-connector-failover SHA` tests public discovery with each connector
stopped in turn. The test restores one connector before it stops the other.
Start each as a detached job in an open journal. Each job requires a YubiKey
approval for its exact commit and command.
See [the connector drill](../ansible/roles/keycloak/README.md#tunnel-connector-drill).
`keycloak-connector-token-check SHA` verifies the saved token, OpenBao
version and original connector without changing any of them.
`keycloak-tunnel-rotate SHA` applies the fixed in-place Cloudflare secret
update. `keycloak-connector-token-sync SHA` reads the saved token, updates its
existing OpenBao entry with check-and-set, and loads it on the original
connector. It requires a detached job, open journal, and exact-wire YubiKey
approval. See [single-connector rotation](../tofu/keycloak-host/README.md#single-connector-token-rotation).
`keycloak-staff-status SHA` runs `platform-keycloak staff-status`: read-only,
it shows each managed application staff person in realm `arcforge` (enabled,
email verified, required actions). It sends no email. Lane no-stop.
`1166 keycloak-staff-invite SHA` runs `platform-keycloak staff-invite` with one
managed staff email on this session's input (plain form only). It sends the
stock set-up email once and is never retried. Lane YubiKey.
`1191 keycloak-mail-delivery SHA` runs `platform-keycloak mail-delivery`: it
copies the customer Keycloak management client and mail token from OpenBao into
`plan/keycloak.env` and `apply/keycloak.env`, which are the only key files the
plan and apply routes give `tofu/keycloak`. This is a bridge: at the switch of
`tofu/keycloak` to OpenBao stack keys (#756) these copies go. Lane one-sitting.
`1191 keycloak-bootstrap-delivery SHA` and `1191 keycloak-management-handoff
SHA` (both named go) make the first durable management client under the
count gate: the master bootstrap client goes into `apply/keycloak.env` only
for the count and the reviewed apply, then the handoff stores the new client
in OpenBao and puts it in both files in its place (tofu/keycloak README).
`1191 keycloak-bootstrap-regrant SHA` (named go) does the same delivery once
that client exists, for an apply that gives it a management role it cannot
grant itself (#1357); `1191 keycloak-management-handoff SHA` puts it back.
`1212 keycloak-host-key-scopes SHA` runs `platform-order-setup
keycloak-host-key-scopes`: the console's key job for the two tofu/keycloak-host
Cloudflare tokens, which adds the Access groups of the admin route (named go,
one device approval; the old tokens are deleted).
`1842 customers-key-scopes SHA` runs `platform-order-setup
customers-key-scopes`: the same job for the two tofu/customers Cloudflare
tokens, which adds Zero Trust Read and Write (their `[add_perms]` rows) for the
WARP device profile and Gateway log setting of Connect a computer (YubiKey
lane, one device approval; the old tokens are deleted).
`1842 warp-apply <box id> SHA` runs `platform-reviewed-apply warp
tofu/customers@box-<box id> SHA`: in the own state of one built box, exactly
0 add and 1 change, the gateway Access app's `allow_authenticate_via_warp`
turned on. Any other row or field stops the run. The account-wide WARP rows
(device profile, Gateway logging, enrol app and policy) are in the shared
state, through `1118 tofu-apply-customers`.
The fixed shared-profile route, `1118 warp-profile-plan SHA` and
`1118 warp-profile-apply SHA`, checks full and selected saved plans and applies
only the selected default profile. It permits the retired Access team Include
hostname repair OR the two exact description updates from #1997 on the current
hosts: `Agent boxes` to `Arc Forge gateway domains` and
`Arc Forge sign-in (tofu/keycloak issuer_host)` to `Arc Forge sign-in`.
Already-correct labels stay unchanged; unknown labels are not normalized.
The third host description and all other writable fields stay unchanged.
The c0test tunnel team rename remains disclosed and unapplied. The apply uses
the existing Arc-only wire, YubiKey lane, reviewed-source equality and shared
state lock; postapply drift stops the job without retrying the apply.
`1842 warp-session SHA` runs `platform-reviewed-apply warp-session SHA`: the
one account setting that a WARP sign-in on any Access app needs, the Cloudflare
One Client Authentication session duration (24h). Cloudflare refuses
`allow_authenticate_via_warp` until it is set (HTTP 400, code 12130). The job
reads the account's Zero Trust organization, writes back every field it read
(not the times or the computed `trusted_accounts`) with only
`warp_auth_session_duration` set, and reads it again; any other field that
moved stops it. If Cloudflare refuses that body (nothing written), it retries
once with the fields the provider writes. A duration already set is left alone. It uses
the tofu/customers apply key (Zero Trust Write). Run it once, before the first
WARP app change. Lane YubiKey.

**Cloudflare billing read (#2380)**

Use the direct Staff route only. Install the reviewed full gateway role,
including the secret register, and verify the active source and tool shelf
before the first read. A tools-only cut cannot install the register.
The token belongs to the platform
account. Select Account Analytics Read and Access: Users Read only. Restrict
the client address to the verified gateway egress and set a 90-day expiry.
Check the summary before creation. Record the activation and expiry in the
secret register. Never use a deployment key or grant R2 object access.

Feed the token once on private input to `place-key billing/cloudflare-reader`
under the OpenBao stack-write Staff approval. Use `--replace` only for rotation.
The read requires direct sudo with `SUDO_USER=samuel` and installed source.
The queue lane requires a listed sitting. The reader itself makes no separate
Staff request and does not establish foreground terminal presence. Run
`platform-order-setup cloudflare-usage SHA` with the installed main commit.
It prints current seat counts and yesterday's UTC R2 bucket count, sum of
individual peak payload sizes and observed requests. These are diagnostic
totals. They cannot establish billable usage or identify a payer. A null
payload or request total means no observations for that dataset. Zero requests
requires an explicit zero from the provider. Keep billing on hold and
recheck coverage. An empty window alone does not call for key rotation.

If initial setup fails, revoke the new token and verify its absence in
Cloudflare. Keep the reader disabled until a fresh replacement passes.
Before rotation, confirm the previous token is still active and restorable
from approved secret custody. Stop if it cannot be restored. If the new read
fails, restore the previous token via the same approved replacement route,
verify the restored read, then revoke the failed token and check revocation.
If restoration fails, keep the reader disabled and reconcile the journal.
On success revoke the old token and check revocation. No operator wire, scheduled
collection, customer debits or changes to Access seats are enabled here.

`822 seat-expiry SHA` runs `platform-reviewed-apply seat-expiry SHA`: the
same job for the account's seat expiry, `user_seat_expiration_inactive_time`
set to 730h (one month, Cloudflare's smallest value). Cloudflare then removes
a person from the paid Zero Trust seats after one month with no Access sign-in
and no WARP use; the next sign-in takes a seat again. A time already set is
left alone. Lane YubiKey.
`1212 keycloak-console-handoff SHA` runs `platform-keycloak console-handoff`:
root copies the console's two Keycloak admin keys (the `console-accounts`
client, output of `tofu/keycloak`, and the admin route's Access service token,
output of `tofu/keycloak-host`) into OpenBao `secret/keycloak-customer/
console-accounts-client` and `admin-api-token`, each `client_id` and
`client_secret`, with check-and-set 0. A second run keeps the same values and
stops on other values. Lane YubiKey.
`1191 tofu-count-keycloak|keycloak-host|grafana SHA` runs `platform-reviewed-apply
count`: steps 1 to 3 of the bounded apply (source, init, a saved plan with the
apply keys, show -json), then it prints each change's address and action and
the counts. It never applies and prints no plan text or value. It exists
because `tofu/keycloak` has no read-only Cloudflare plan key yet
(`keycloak-provider-plan`), and `plan/grafana.env` has no read-only Grafana
stack service account token yet (`grafana-plan-stack-read`). Lane one-sitting.
The separate Arc-only 1184 widgets-state-key|bootstrap-plan|bootstrap|mint|setup|plan|apply SHA
route runs only platform-gateway-widgets for Gandalf #1164. The bootstrap-plan
mode shows its full refreshed plan without apply before the live run. Bootstrap admits
ONLY the exact gateway-widgets bucket create in the full refreshed plan;
The stack admits ONLY its fixed tunnel rules and CNAME creates. It grants no arbitrary stack, target,
flags, path, counts, shared samuel login, Aegis or Wit operation. State-key
returns encrypted-only, repeat-stable custody for a later reviewed ciphertext
PR and role install. Four separately scoped state/DNS tokens retain attended
secret approvals; bootstrap's broad one-hour token is revoked after every run.
`1184 widgets-setup SHA` runs bootstrap (with apply), then mint, under one
device approval for the eight listed steps (the batch protocol of
`1166 order-state-setup`); its revokes use `--missing-ok`. When the only
pending file is a whole `bootstrap.pending`, setup ends its two tokens (one
approval) and runs nothing else. Lane YubiKey.
`1184 widgets-remint SHA` (the bridge, 15 Nov 2026) gives the plan and apply
Cloudflare keys the account's tunnel right (Read for plan, Write for apply):
under one device approval it ends each old key by its fixed name
(`revoke --missing-ok`) and mints the new one, then writes each env file again
with its kept R2 state fields. It runs only when both env files are there and
no pending file is; `remint.pending` stays if it stops part way. Lane YubiKey.
Cloudflare cannot scope Tunnel Write to one tunnel, so the apply key could change
every tunnel in the account; the 90 day expiry and the gateway address limit are
its guard. Samuel's order for remint must name that.
`widgets-plan` and `widgets-apply` then admit ONLY two creates: Gandalf's tunnel
rules in code (`source = "cloudflare"`; chat, the sandbox, then a 404) and the
widget CNAME. Nothing logs in to Gandalf.
`1184 widgets-finish-mint SHA` ends a mint that stopped part way: it runs only
when the one pending file is `mint.pending` and the job folder holds only the
four known piece files. Under one device approval it keeps each piece that is
there (a whole key: mint-token writes it only after Cloudflare made it), and
for each missing piece ends any token of its fixed name (`revoke --missing-ok`)
and mints it again. Then it writes the two env files and removes `mint.pending`.
An env file that is there already keeps its kind. Lane YubiKey.
A stopped batch prints `mint-token`'s last plain line (the same safe reason
as the token list).
`1184 widgets-reconcile SHA` is the one mode that runs while a pending file
blocks the route. It prints the names in the job folder, the token names and
ttl of the bootstrap marker, and the name, id, status, expiry and allowed
address of each `platform-1184-bootstrap` token (one device approval for the
parent read). It writes, clears and revokes nothing. A token list that fails
shows a safe reason: the exit code and the last plain line of `mint-token`.
`1184 widgets-clear-bootstrap-marker SHA` makes the same read (one device
approval), then removes `bootstrap.pending` only if the marker has its one
shape, the job folder holds no key file, the list is complete, and neither
token of the marker is active with an expiry in the future. In every other
case it changes nothing and prints why. It revokes nothing and retries
nothing; a revoke is a later reviewed step.
Source support is NOT a live order. See the [ordered setup and uncertainty
contract](../tofu/gateway-widgets/README.md#first-setup).
The separate Arc-only `1166 console-migrate|console-stripe-values|console-runner-token|console-account-values|console-metronome-values|console-box-status-values|console-pg-setup|console-pg-count|console-pg-copy|console-pg-copy-back|console-pg-backups|console-pg-restore-test|console-pg-restore|console-pg-backup-key SHA`
(and `1166 console-pg-restore-test-<stamp> SHA`, `console-pg-restore-<stamp> SHA` for one named copy)
and `1166 order-vultr-keys|order-stripe-state-key|order-state-buckets|order-stripe-state-keys|order-state-setup|order-console-key-scopes SHA`
and `1166 order-backup-key-<box id> SHA` run root-owned platform-console and
platform-order-setup for the first team server order: fixed modes at a full
main SHA. Root copies a value from OpenTofu state (or, for
`console-account-values`, from OpenBao) to its fixed file, or mints
a key with a person's device approval, and prints names only. The four
`console-pg-*` jobs call the console runner API for the move to Postgres
(#1909) and print table names, row counts and match flags only;
`console-pg-copy` writes only during the console write freeze, and
`console-pg-copy-back` (the rollback) only while the console is on Postgres
and frozen. The nightly copy jobs (#1918) list the copies, run a restore
test (temporary tables, rolled back) or restore into an empty database
(only in the write freeze), and print names, counts and match flags only;
`console-pg-backup-key` keeps the copy key in OpenBao and prints its
`key_id` only. The state
bucket job admits only creates of the `stripe` and `clawrouter-access`
buckets, and its 1 hour token is revoked when it ends. The key input job
(`1166 order-place-key-<slot>`, `order-replace-key-<slot>`) takes one
console-made key on the session's input for one fixed slot, and
`1166 order-remove-key-vultr-owner` takes the one-time Vultr owner key out
again. They grant no general platform-tofu, place-key or mint script; see
[first team server order jobs](gateway-operator-route.md#first-team-server-order-jobs-1166).
The separate Arc-only `1047 retire-worker-hooks SHA` and
`1047 retire-worker-connect SHA` run root-owned platform-retire-worker for
that one retired Worker and its custom domain in `tofu/retire`: three
`--job-approval` mints (state, read, write) that Samuel approves, then a plan that must be exactly
the two imports and two plans that must each be exactly one delete. No other
stack, address, option or Tofu command is admitted; see the
[tofu/retire runbook](../tofu/retire/README.md#fixed-retire-job-arc).
The separate fixed `846 team-tunnel-proof SHA` and
`846 team-tunnel-proof-cleanup SHA` operations admit only the disposable
Cloudflare registration drill under the same parent Deploy and lock gates; see
[the proof runbook](plans/team-tunnel-proof.md). They grant no production
tunnel, DNS, Access, customer or paid compute mutation.

Ordinary mint-token and linode-mint-token retain the existing outside
staff-approve.sh batch by default, including the accessor file and one sign-in
for up to 8 reads. Only explicit --job-approval (before the subcommand) opts a
single job into its own ceremony. It uses PUBLIC Keycloak client openbao-mint
and separate OpenBao jwt-mint/mint-parent role, never openbao-cli/staff.
The token has no default/general staff, secret-write or Claude-handoff policy.
Its distinct group may approve only the Cloudflare master and Linode parent
control groups; other kv-admin paths retain staff-approve only. Neither flow
exports a parent value or bypasses the existing guarded read.

The agent supplies both the link and the displayed code, so a matching code is
not independent proof that the link belongs to this gateway job. A false link
can still yield an approve-only token able to approve a waiting Cloudflare
master or Linode parent read. It cannot itself read a key or create that read.
A trusted code display outside the agent's writable channel would be needed
for origin binding. This residual risk is recorded on #781 for Samuel's
explicit decision; it is **not accepted by this source change**. Keep the job
route disabled until that decision and real consent-screen proof exist,
including a second sign-in by the same user. Verify that an attached scope
is displayed and that Deny releases no token. A one-off screenshot can pass
while repeat jobs show no consent; that is not acceptance. If the agent
substitutes a general openbao-cli flow, the isolated-client restrictions do
not apply; the matching code does not protect against that substitution.

Activation needs reviewed Keycloak client, root-token policy/CA ceremony,
verified public CA, inventory enable+CA, role run and authoritative Haven host
pin, in that order; a role run alone is not activation. Explicit inventory
platform_openclaw_operator_revoke=true with enabled=false denies new SSH
sessions and removes this account's trust and sudo. Shared root-owned helpers
remain inert so independent Aegis revocation cannot break Haven (or vice versa).
The separate default-off Aegis account uses platform_aegis_operator_enabled,
platform_aegis_operator_revoke and platform_aegis_operator_ca; it accepts only
aegis-platform-operator, signed through Aegis's own OpenBao role. Default false is
not revocation. Reconcile active jobs first; revocation does not kill an
established privileged job or rotate/delete the CA. The tracked acceptance
runbook gateway-operator-route-acceptance.md gives the ordered gates and source
proof; real login/ordinary-user checks remain a live Deploy requirement.
These are reviewed main-only stages of the approved827goal, not extra
requests. Preserve the code locks, required review/checks and each
worker-owned Deploy; actual YubiKey/PIN ceremonies remain necessary.

### Wazuh dry runs

After the reviewed role run, the certificate route accepts these fixed checks:

- wazuh-manager-check SHA
- wazuh-agent-gateway-check SHA
- wazuh-agent-keycloak-check SHA
- wazuh-agent-staff-keycloak-check SHA (the live job and the check work only inside a door window: tofu/staff-keycloak-host README, Door)
- wazuh-agent-openbao-check SHA, and the same for openbao-2, openbao-3, openbao-4, openbao-5 and openbao-unseal

Each check uses the same host, source validation and locks as its live job.
It adds only --check --diff to the existing playbook command.
Use the parent queue job fingerprint before each check; the job's locks apply.
The selector admits no other target, option or shell.

Ordinary operators can append --check to platform-wazuh manager or agents.
Checks skip enrollment and package-dependent settings when the package is absent.
They still read the Grafana output and render the agent configuration.
A failed read exposes its exit code, not its output or credentials.
A successful check is not installation, enrollment or telemetry acceptance.

versions.yaml owns the Ansible core version and wheel checksum.
scripts/install-ansible installs that wheel for gateway jobs and CI.
Ubuntu supplies signed runtime libraries and the first role run's bootstrap Ansible.
Later jobs select the checked wheel through the existing platform tools PATH.
A completed role run must precede queue checks and live jobs.

The fixed Wazuh status command includes agent enrollment, event timestamps,
audit heartbeat metrics and timer state.
It prints no event payload or archive key.
Deploy #728 defers archive uploads until the separate writer exists.
Grafana receipt evidence remains a separate acceptance check.

## Public application identity source

The existing `platform-keycloak` wrapper owns fixed public-realm operations:
keys, playbook, realm, migrate-management, check-management, master-events,
retire-bootstrap, staff-status and staff-invite. The updated source must be
installed by platform-role-self before those new operations exist live. See
tofu/keycloak/README.md for the realm-scoped credential migration,
non-destructive master-audit handoff and
private recovery gates. Ordinary realm work never falls back to master bootstrap.
The staff roster is declarative in the same stack; no root shell or parallel
console account-creation lane is implied. Source support is not live retirement.

## Maintenance host source

The separate Aegis host stays off under the revised #848 placement. Haven
performs maintenance through its own certificate identity and the bounded team
lifecycle route above; do not build Aegis as a prerequisite.

The retained platform-maintenance-gateway wrapper has a fixed Aegis target.
Its modes are check, apply, sandbox-test, backup-now, restore-test and model-login.
It uses the existing deployment owner for main ancestry, locks and transient secrets.
No caller supplies a host, file path, Ansible option or shell command.
The root-only deployment key stays on prod-forge-gateway.
The certificate dispatcher must explicitly admit its reviewed operations before Aegis can use them.
Installing this wrapper does not grant that dispatcher access or enroll a new principal.

## When a step needs something off the list

Put the change in code. Do not ask for a password.

1. **A one-off or a drill:** a variable default, a `count` switch or a new
   resource in the stack, merged by a pull request, then a plain
   `platform-tofu apply` at that main commit. Switch it back with a second pull request and a
   second plain apply, so `main` always says what is live.
2. **A new kind of root job:** a new `platform_mint_scripts` entry or a new
   `platform-tofu` form in the gateway-runner role, merged, then installed with
   `sudo -n platform-role-self <full-reviewed-main-SHA>` (a live change, with a journal).
3. **An output value:** `sudo -n platform-tofu list-outputs tofu/<stack>`
   for a value that is not sensitive. A sensitive value (a key) never comes to
   an operator: a mint script reads it with `platform-tofu output` as root.

If a README or script tells you to run a root-only form or to send a sudo
password, it is stale. Do not run it; follow the routes above and fix the
README in your pull request.

## Target 2 clock and cleanup decision (#814)

Keep `platform_target2_watch` empty outside the single approved test.
Use a reviewed JSON object with exactly four fields. The `offer` is the
entire Console `payg_test` object, including its dedicated database ID,
with UTC millisecond times. The `source` is the installed full commit for
the Staff decision. The `hold` is a fresh UUIDv4. The `key_id` is the
public identifier of the verified project key. Never include a secret.

Before checkout, review these four fields privately. Pass the object on
standard input to the matching reviewed checkout's
`python3 -I ansible/roles/gateway-runner/files/platform-order-runner target2-digest`.
Only the digest is printed. After D1 preparation and before clock activation,
use the admitted Staff operation
`payg-trial-cleanup SOURCE payg-trial-cleanup-814 ORDER BUYER HOLD DIGEST`.
Verify the completed journal. This decision neither starts the service nor
authorizes deletion of archives.

Bind that same object and the matching one-order candidate through a reviewed
full role. The clock verifies the private database, installed binding and
completed approval. A retry keeps the existing deadline and never resets
progress. Verify heartbeat and private observer independently before enabling
the offer. A watch file alone proves neither. A later role omitting the
object cannot cancel pending cleanup. After settlement verify the clock
has exited before disconnecting the dedicated store.

For #814 only, after the private clock and FX pin exist, before enabling checkout,
use the reviewed active source and the original order, buyer, hold and digest.
Run `payg-trial-owner SOURCE payg-trial-owner-814 ORDER BUYER HOLD DIGEST KEY_EXPIRY_UTC_SECONDS`.
The active owner check must use the cleanup source or a verified descendant.
Keep the original cleanup source inside the trial digest.
Only Samuel may confirm the dedicated Arc Forge Labs project, exact key ID,
Responses Write only, owner, expiry covering the trial, and independent reader
identity, sole usage scope, expiry and project eligibility. Stop if any cannot
be verified. Both unused-day filters must succeed. Empty results alone never
prove visibility. Check the distinct completed owner journal before admission.
Never enter keys as arguments. This decision cannot authorize removal.

Revoke the inference key and remove the trial server promptly. Preserve the
private pin, dispatch, stopped grant and rate through reconciliation. After
the UTC day closes and before settlement or store retirement, use
`payg-trial-day SOURCE payg-trial-day-814 ORDER BUYER HOLD DIGEST` with
the current reviewed source. Confirm exclusive use and revocation on the
owner dashboard. This attended job reads the same private reporting slot as
`openai-report`, which remains read-only. The only financial record it writes
is one matched day of evidence. No debit, payment, grant or deletion follows
from this receipt alone. An owner or day check marked `evidence-unconfirmed` allows
another attended check for the same inputs. Reconcile an interrupted start
before further action. Never count missing rows as zero.

## Target 2 Test inference custody (#814)

Only the isolated Arc Forge Labs project Target 2 Test
(`proj_1b1wJsNyXWbtiw1oTSPvnDE8`) is eligible. Verify the installed full role.
For this single sandbox trial Samuel approved a project key owned by Samuel.
Use **You**, the exact project above, the shortest suitable expiry and
**Restricted**. Leave every permission at None except Responses write.
Check the effective scope and expiry before issuance. The paid tenant service
account policy is unchanged. Never represent a user as a service account.
Stop if the provider would create a broad key first or cannot isolate the grant.
Never use an admin, shared router, reporting or other project key.

In the approved private operator terminal with recording off, run
`sudo -n /usr/local/sbin/place-key billing/payg-test-inference --private-terminal`.
Complete Staff approval and wait for the hidden project-specific prompt. Enter
the newly issued value only there. Verify root 0600 and check the provider's
public key ID, project, permissions and separation from the shared router key
independently before enabling traffic.
The prefix alone cannot establish ownership. Placement does not activate any
route. Never copy this key to Console, the customer machine or a chat.

On failure or teardown stop dispatch, reconcile outstanding requests, revoke
the dedicated key at the provider and verify revocation by ID. Preserve the
private usage receipts. A missing receipt blocks settlement. Never retry
issuance after an uncertain result or replace the stored key.

## OpenAI service account custody (#2380)

Use the reviewed full gateway role to install the register and tools. Verify
the active checkout, register, shelf and journal. The slot alone enables no
provisioning, model calls or credit deductions.

Confirm the organisation, immutable project ID and required permissions with
the owner. An organisation admin key can have wider access than a project key.
Review its effective grants before creation. If the intended permissions
cannot be isolated, stop for owner review. Keep inference, reporting and
provisioning credentials separate. No admin key belongs in a tenant grant,
the shared boxes file, Console, a customer machine or a worker environment.

Use the installed `platform_mint_scripts` operator route with private input to
`place-key billing/openai-provisioner`. This slot is intentionally outside
`platform-order-setup`. Require the existing OpenBao
stack-write Staff approval before input. Confirm the fixed destination and
root-only file mode without printing the value. Record the actual scope and
dates in the register. Use --replace only for an approved rotation. If
placement or verification fails, revoke the new key at OpenAI, verify
revocation and keep provisioning disabled. Do not overwrite a working key
unless its previous version is recoverable through approved custody.

For first placement use the installed operator route in a private terminal
with no input recording. Check the installed release and confirm the approved
organisation, permissions and expiry before opening the key form. Run
`sudo -n /usr/local/sbin/place-key billing/openai-provisioner --private-terminal`.
Complete Staff approval. Wait for the hidden OpenAI admin key prompt before
creating the key. Paste only into that prompt and press Enter once. Stop if
the terminal echoes input or the command does not confirm root 0600. Keep
the receipt free of secrets. This command never activates provisioning.

## OpenAI reporting storage

The reporting key has no automatic activation. Keep the provisioning
key separate. For reporting, verify the intended organisation and a distinct
key ID with only `api.usage.read` in OpenAI. The key format cannot prove scope.
Stop if any other permission is present or the scope cannot be confirmed.

After a separate reviewed installation and owner approval, use the attended
operator route above with
`sudo -n /usr/local/sbin/place-key billing/openai-reporting --private-terminal`.
Wait for the Staff approval and hidden usage read-only prompt before entry.
Only the owner enters the key. Stop on recording, echo or a missing root 0600
confirmation. No ordinary stdin, replacement or tenant distribution is allowed.
Verify provider permissions and expiry again before any use. On failure,
keep reporting disabled and reconcile placement before any owner revocation.

### Metronome production prepaid credentials

Verify the installed role, register and private operator terminal first.
Use the same attended operator route with a fresh Staff approval for each
first placement. Only the owner enters a token after the matching hidden
prompt. Stop on recording, echo, wrong role or missing root 0600 confirmation.

* `sudo -n /usr/local/sbin/place-key billing/metronome-reader --private-terminal` takes a Production Reader token.
* `sudo -n /usr/local/sbin/place-key billing/metronome-ingest --private-terminal` takes a distinct Production Ingest only token.

Verify the workspace and both roles with the provider. File syntax cannot
prove permissions. Leave the old ClawRouter meter and sandbox credentials
untouched. No replacement, ordinary stdin, customer distribution or automatic
activation. On failure stop and check placement before revoking an unused
token. Keep the files on tools rollback. Only one sender may own a usage period.

### Verify the production Metronome product and metric

Use the attended Samuel lane `order-setup.metronome-catalogue` after verifying
the production Reader role, installed shelf and full commit. Run
`sudo -n /usr/local/sbin/platform-order-setup metronome-catalogue SHA`
with that commit. Only the installed Reader file is opened. The fixed
product lookup checks the divisor and service grouping. The metric lookup
checks the event filter, sum and four services. Stop on any mismatch.
Success does not verify the rate card, customer eligibility, balance or sender.
No identifiers, raw provider responses or credentials belong in the receipt.

### Verify one customer-level Metronome credit

Use the attended Samuel-only lane `order-setup.metronome-credit`. Verify the
production Reader role, installed tool shelf, full main commit and approved
Console owner mapping first. There is no separate Staff approval for this
read. A funding decision still requires its own Staff approval.

Run `sudo -n /usr/local/sbin/platform-order-setup metronome-credit SHA`
using that full installed commit and a private, non-recorded pipe. Send one
ASCII JSON object (at most 1024 bytes) and close stdin. The exact fields are
`account` (Console organisation ID) and seven lowercase UUIDs named
`customer`, `contract`, `grant_id`, `credit_product`, `usage_product`,
`aud_unit` and `rate_card`. Take these from the verified private inventory.
Keep identifiers out of arguments, logs, chat and approvals. Do not send
credentials. The command opens the existing production Reader file.

The job checks the fixed shared product and metric, fiat AUD pricing unit,
customer alias in both directions, one eligible active monthly contract and
one funded customer-level SPEND credit. It rejects incomplete attribution
and competing balances. Only the pinned source bytes for approved_credit,
metronome_award and customer_credit run from the retained immutable snapshot.
Review and update their digest pins when changing those modules.

The receipt contains original and remaining AUD in units of 10⁻⁸ and UTC
observation and validity timestamps in milliseconds. Treat it as evidence
only. It cannot reserve funds or prove the absence of outstanding holds.
Stop on refusal or expiry. No customer, contract, credit, event or wallet
changes are made. This read does not verify external collection settings.

### Read OpenAI reporting totals

After installing the reviewed full role and verifying the register and tool
shelf, use the direct Samuel operator lane `order-setup.openai-report` in
the attended sitting. Run
`sudo -n /usr/local/sbin/platform-order-setup openai-report SHA` with the
full installed commit. The reader checks direct sudo and the installed floor.
There is no separate Staff approval per read. Do not use the provisioner.

For the single Target 2 trial only, the same attended reader accepts
`sudo -n /usr/local/sbin/platform-order-setup openai-report SHA target2`.
It reads the approved private trial record in read-only mode. The caller
cannot choose a project, key or date. Both requests filter to the dedicated
project, key and UTC day. The job prints only the period, completion status,
matched count and USD total. No other job receives the reporting credential.

An empty day cannot prove visibility. A new key with no use cannot pass this
check before the first reply. Verify owner scope separately. Do not create
a second model call for this check. An open day's observations are provisional.
After the day closes, require the one exact text usage match and supplier
amount. This read authorizes no debit. A missing or different record needs
reconciliation against the original dispatch.

Without the trial argument, the job reads the [Costs](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs)
and [Completions usage](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/completions)
reports for the last seven complete UTC days. It prints a single summary
with Unix seconds, observed USD, completion request count, day and group
counts, and counts of groups with both project and key IDs. Null means no
rows. Costs include other products, so never divide by completion count.
No key IDs, raw reports, payment actions or customer deductions are emitted.

Accept only exit zero with both reports and seven distinct days each.
On a failed or partial read stop and check the status, scope and coverage.
Never substitute zero or retry with a broader key. To roll back, stop using
the command and restore the previous reader code through a reviewed change.
Keep the existing protected credentials and expiry records intact.

## Internal activation inputs

Use the existing `place-key` owner for non-secret deployment inputs.
Send one value on stdin through the authenticated operator connection.

- `TF_VAR_hostname`, `TF_VAR_widget_hostname`, `TF_VAR_staff`,
  `TF_VAR_support_email` and `TF_VAR_staff_identity_provider_id` belong only
  to `plan|apply/maintenance-gateway.env` or `plan|apply/work-gateway.env`.
- `TF_VAR_application_staff` belongs only to `plan|apply/keycloak.env`.
  It takes the existing roster schema: email keys with first_name, last_name
  and enabled fields. It cannot set passwords or assert email verification.
- `TF_VAR_internal_account_owner` also belongs only to `plan|apply/keycloak.env`:
  one roster email, the Owner of the Arc Forge account (`tofu/keycloak` internal.tf).
- These files must already exist with protected credentials.
  The command preserves unrelated fields and requires `--replace` for an existing input.
- For work-gateway, use team.arcforge.space for TF_VAR_hostname. The required
  TF_VAR_widget_hostname must be a separate single-label arcforge.space origin;
  Samuel selected team-widgets.arcforge.space for that separate origin.
  Maintenance inputs remain in arcforge.au. Staff emails and the application
  issuer accounts.arcforge.au do not move.
- Team Cloudflare DNS/Zone Read grants target the arcforge.space zone ID only,
  not arcforge.au or all zones. Keep the existing account permissions and
  separate plan/apply custody; this domain choice authorizes no mint or grant.
  The work-gateway state bucket name remains unchanged.
- Supply reviewed identities and origins. The command checks their format.
  The stack still checks issuer selection, support membership and lifecycle rules.
  A successful placement does not prove authorization or sign-in.

This extends no provider-secret read, public route or private infrastructure grant.
Use the source-owned profile-adoption operation for the captured profile JSON.
Never copy an apply credential into a plan file.

## Retirement backend read key (#199)

The Haven-only command is `199 retire-read-key SHA`.
This separate job requires owner authority and one device approval.
It creates a one-day, gateway-bound read key for the retirement state bucket only.
It writes only the two S3 fields to the absent `plan/retire.env` file.
It creates no apply or provider key and changes no state.
Use `job-start in JOURNAL 199 retire-read-key SHA` and retain the job ID.
The setup and mint tools must match the selected main source.
An existing file, attempt marker or name collision stops the job.
Never retry an unknown result or revoke an existing token to clear a collision.
The mint tool can delete only its new token if its file write fails.
After a stopped attempt, Samuel can request one new approval with `199 retire-read-key-resend SHA`.
This separate command retains the original root-only reservation.
It reserves one extra attempt before the device flow starts.
The destination must remain absent.
The mint owner checks all token names before creation and refuses a collision.
Neither reservation is removed.
A failed resend has no further retry route.
The same source checks, locks, scope and device approval apply.
Never use a resend to clear an uncertain result without first checking the original job.
See the [retirement runbook](../tofu/retire/README.md#missing-backend-read-key).

## Legacy Stripe retirement (#1266)

Haven-only `1266 stripe-cleanup-check|apply SHA` retires only the source-defined
legacy inventory and protects all eleven #1238 objects. See the
[scope, custody, admission and no-repeat recovery contract](operations/stripe-cleanup-1266.md).

## What Samuel does by hand

Samuel's hand steps are the tool gates below. Ask for them all in one
message, with a direct link and the click steps. Never ask for a go line or a
typed yes.

| Step | When |
|---|---|
| identity@ Google sign-in with his YubiKey on workstation-01 | A one-hour Google token for a GCP stack (`scripts/gcp/place-token`) |
| Bitwarden unlock on workstation-01 | The `forge-agent` key for gateway SSH (Bitwarden SSH agent), and a key read by `bitwarden-guard` that is not in OpenBao yet |
| YubiKey sign-in in the window that `scripts/openbao/staff-approve.sh` opens (with `--expect`, no typed `yes`) | One batch of `mint-token` and `linode-mint-token` runs, at most 8: each run reads the Cloudflare master or the Linode parent from OpenBao once |
| A provider console click (for example **Copy** on a new Tailscale OAuth client) | Only where the provider has no API; `scripts/gateway/place-copied` then moves it with no paste |

### Rehearsal before the run

Run each job's rehearsal before the run and before any device approval. Run
each one as a job in the order's journal (`job-start in <journal> ...`), so the
gateway keeps its result. A fault then shows before the run.

1. **Plan:** `sudo -n platform-tofu plan tofu/<stack>` for a stack job; write
   its add, change and destroy counts.
2. **Dry run:** the job's check mode, which shows each change and makes none:
   `platform-customer-gateway check`, `platform-team-gateway check`,
   `platform-wazuh ... --check`, or for OpenBao `sudo -n platform-openbao
   playbook-check|raft-playbook-check|unseal-playbook-check|agent-check main`.
   A check step holds the same locks as the real step. A step with no check
   mode (a script step such as `init`) writes `none:` and the reason.
3. **Route check:** on Arc's fixed route, send `admit <job>` (for example
   `admit wazuh-manager <main sha>`). It runs nothing. It checks the route,
   the account and that sudo allows each command (`sudo -n -l`). Exit 0:
   admitted; exit 3: sudo refuses a command, so a route is missing; build it
   first (a pull request and a role run).
4. **Key scopes:** `scripts/gateway/queue-check preflight <record>`.

A fix found here goes into the job's own files and runs under the same order
(see "The order and the journal").

### Attended support order ledger (v0)

Record the installation request on the gateway with
`job-journal-support <target> <source>`. Use `brtnrg` for the pilot or
`new-customer-vps` for the new build template. Supply the full reviewed
main commit. The command records the stated source. It does not verify Git.
The ledger needs no chat link or transcript. It records the operator
certificate identity when available, time, target, purpose and source.
Use `job-journal-list` and `job-journal-read` to see the entry.

A recorded request has zero jobs. It cannot open an ordinary deployment
journal, admit a command, start SSH or stand in for a YubiKey decision.
Installation and live session receipts are separate. Until a dedicated
installer is admitted, the ordinary deployment rules below still apply.

### The order and the journal

There is no go line, and Samuel never types one (Samuel, 26 Nov 2026). His
instruction that names a target is the order: it covers code, deploy and verify
for that target. At run time the gateway itself holds a YubiKey job, a big
delete or a key read until Samuel's YubiKey approval; no agent chooses to
invoke it or can skip it. The records are a
journal and receipts, and like upstream `update-team-server` the gateway keeps
them itself, on disk. There is no GitHub deploy issue (Samuel, 26 Nov 2026).
Steps:

1. Write the order's **record**: a TOML file in your own scratch, not in git.
   `queue = "<journal name>"` (lowercase words and dashes, such as
   `2026-11-26-hubspot-example`). Each `[[job]]` lists its commands, own files,
   expected plan counts, deletes (one word each), resources, key scopes,
   sign-ins and hand steps.
2. Open the journal on the gateway: `job-journal-open <journal name> <link>`,
   where the link is Samuel's instruction (or the journal this one resumes or
   splits). Never write a line for him to type. The gateway writes the link,
   the time and your certificate's key id. A name is used once.
3. Run `scripts/gateway/queue-check preflight <record>` and each job's own
   preflight (`--preflight` on a mint, a plan, a check run). Fix every
   failure first. The preflight refuses a key that misses a scope its
   resources need, for example `events:read_only` for a Linode box delete.
   Then bind the order: `queue-check order <record> --order <link> --main
   <main now>`. Keep its JSON for `queue-check job`; the sitting takes its
   digest.
4. Before each job, run `queue-check job <record> <id> --approval <json> --head <newest main>`,
   with `--plan ADD,CHANGE,DESTROY` for a plan job. A job whose `wire` names a
   commit takes `--head <that commit>` instead, even when main has moved: the
   device approval covers that exact wire. Exit 0: run the job at that commit.
   A fix merged in the job's own files still runs under the same order: exit 0
   lists the changed files; write them in the journal. A plan job with such a
   fix must pass `--plan`; it may add no more than its `plan` adds and destroy
   no more than the deletes it lists. Exit 3: the fix adds a resource, or the
   job's table changed: bind again. Exit 4: stop; nothing runs.
   Run queue-check in a full clone with `origin/main` fetched (`git fetch
   origin main`): `--head` must be the approval's base or later, and on main,
   or the job stops (exit 4). For a `platform-tofu` plan job, check out the
   commit, run the plan there, then pass its counts as `--plan`. Give each
   gateway script the commit that exit 0 names, not `main` (`sudo -n
   platform-wazuh manager <commit>`). The job is then pinned: it runs only the
   commit you checked, and a merge after the check cannot change it. The
   script refuses a commit that is not on main. `platform-tofu apply` and
   `destroy-target` take that commit as their last argument and fetch it
   themselves; they never run your checkout. Every other `platform-tofu` mode
   (a plan) takes no commit: it runs your checkout, so run it from a clean
   checkout at that commit (`git rev-parse HEAD` is the commit, `git status
   --porcelain` is empty). A job that merges a pull request inside its own
   steps runs `queue-check job` again after that merge and uses the new commit.
5. For a job's key reads, give `staff-approve.sh` the reads from the record:
   `queue-check reads <record> <id> ... --approval <json> > reads.txt`, then
   `scripts/openbao/staff-approve.sh --expect reads.txt --count <N>`. Samuel
   signs in with his YubiKey; there is no typed `yes`. The script approves
   only when the waiting reads are exactly those reads.
6. Start each job in the journal: `job-start in <journal name> <command>`.
   The gateway writes the job's command and who started it, then its exit code
   and the last 40 lines of its output: that is the receipt. Read it with
   `job-journal-read <journal name>`; `job-journal-list` lists the newest 50.
   Close the journal with `job-journal-close <journal name> done` when every
   job is verified, or `stopped` when the order ends early.
7. When a job stops, fails or shows an unexpected change, find the cause
   before you report. "Stopped" or "did not work" is not a report. Use only
   read-only steps that your account admits: the job output (`job-read <id> 0`
   on a certificate operator route, or the run's own output), the plan, the
   check or `--diff` output (a role job: `role-check <commit>` for Arc,
   `sudo -n platform-role-self check <commit>` for staff), and the source at
   the job's commit. Do not hand-patch, and do
   not run the job again. Post this in the journal, and give it to Samuel:
   - **Step:** the job id, its commit, and the task or command that stopped.
   - **Error:** the first error lines, as printed (names and ids only, never a
     secret value).
   - **Evidence:** the diff lines, the file, the key name or the count that
     caused it. Names and ids only: a diff can print a templated secret, so
     cut any value.
   - **Cause:** the likely cause, with the source file and line. Say
     "not known" when the evidence does not show it, and say what read would.
   - **Next:** the smallest fix (a pull request) or the next order.

**Window mode** is the switch for a faster queue: `mode = "window"` on the
record. A job then runs at any checked main commit from the approval's base
on, with no files check, until the journal closes. The window has no
clock by default; `--hours <N>` (1 to 12) adds one. A
plan job always passes `--plan`: the plan may not add more than its `plan`
adds, nor destroy more than its job names. Because there is no files check,
merges wait for the queue owner while a window is open ("Locks and merges").

### Lanes

[`scripts/gateway/lanes.toml`](../scripts/gateway/lanes.toml) gives each job
type one lane. The lane says only what the gateway needs at run time. No lane
needs a typed line.

- **no-stop:** runs under the order with no sitting.
- **one-sitting:** Samuel at his hardware key, once for the queue.
- **YubiKey:** the job's exact wire must be listed in a sitting, so it runs
  only after Samuel's one device approval: a delete, a new cost, a new
  supplier, customer data or a first run. A job with no `type`, or with a
  delete, is in this lane. (The lane keeps its old name until the gateway
  tools are moved; it never means a typed go.)

`queue-check job` still checks each job before it runs, in every lane.

### Locks and merges

The lock is in code. `platform-role-self` holds
`/run/platform-tofu/gateway-role.lock` alone, because a role run changes the
tools every other job uses. Every other job (`platform-tofu`,
`platform-openbao`, `platform-wazuh`, `platform-workstation`,
`platform-console`) holds it shared,
plus a lock for its own stack or target.

The locks are the only rule for which jobs run together, for every caller:
an operator at a workstation, Arc or Aegis. There is no
separate slot and no hand ordering. Jobs with no shared lock run at the same
time. A job that meets a taken lock waits in line: it prints
`waiting: <who> holds <lock>`, starts by itself when the lock frees and prints
`got <lock>`. After one hour (`LOCK_WAIT`) it stops with nothing done and says
so. A short API-only read takes no lock.

The lock gives no order between jobs that wait for the same lock. If one job
needs another job's result (a check that needs a role run first), run them in
one session, one after the other.

A job takes its target's lock first and the role lock second, so a job that
waits in line holds no role lock. A role run waits only for jobs that really
run. While it waits it holds a marker (`gateway-role.intent`). A new job
checks the marker before its first lock, while it holds nothing, and waits
behind it, so new jobs cannot keep a waiting role run out. A step inside a
running job (a box job's `platform-tofu output`, an order runner tick's
OpenTofu run) does not check it, because the role run already waits for that
job. Only jobs that were already running delay it; one that runs for more
than an hour (a customer build) can still make it reach its one-hour limit.
A job that takes a second lock inside its run (a customer job's own OpenTofu
stack) can wait for that one too, while it holds its first lock.

A customer or team box has one lock, used as a read and write lock by
`platform-customer-gateway`. `check` only reads the box, so it takes the lock
shared, in its own temporary work folder: many checks of one box run at the
same time. Every other mode writes and takes the lock exclusive. On a
customer box, `users` and `backup-now` run only their part of the playbook
(Ansible tags `preflight,config,checks` and `preflight,config,backups,checks`),
so they hold the box for a short time. Users, model sign-in and a full set-up
all write the same OpenClaw config file and restart the Gateway, so two writes
to one box never run together. Writes to different boxes run at the same time.

With the plain form, Arc and Aegis get a job's stdout only when the job ends,
and never its `waiting:` line. With `job-start` (#1170), the job runs on after
the connection closes and any session reads its full output, lock lines
included, while it runs ([detached jobs](gateway-operator-route.md#detached-jobs-and-live-output-1170)).
A job that stops at the limit exits nonzero and nothing ran; the operator
route still reports any nonzero exit as "reconcile".

`queue-check job` checks newest main (or, for a job whose wire names a commit,
that commit) and the window when a job is sent, and names that commit. The job runs that commit (it is pinned), so it runs the
checked code even if main moves or the window ends while it waits in line.
Send a queue job when its slot comes.

In queue mode, merges do not wait for the queue. A job that is checked or
running keeps its pinned commit, so a merge cannot change it. A merge that
changes a path in a later job's `files` is an in-scope fix: that job runs
under the same order and `queue-check job` lists the files for the
journal. A plan job with such a fix must show its plan, and a plan that adds a
resource pauses (exit 3); so does a change to the job's table on
the record (a new target, command, delete or plan). queue-check sees only the
`files` on the record, so list every path the job runs (playbook, roles,
inventory, stack). Tell the queue owner before you merge a change to a queued
job's `files`; the owner checks it against the approved scope.

In window mode there is no files check, so merges still wait: merge to
platform `main` only what the queue owner allows until the journal closes.
Merges do not start an apply. An operator plan takes the shared role lock;
an exclusive role run refuses it, and it refuses an exclusive role run. Every
manual deployment is a gateway job with its own journal.

### Tool shelves

Each role run puts the gateway tools on a shelf of their own,
`/opt/platform-tools/releases/<id>`, and then moves one link,
`/opt/platform-tools/current`, to it. The id is a hash of the tools, so a
role run whose tools did not change reuses its shelf and changes no file.
`/usr/local/sbin/<tool>` and `/usr/local/libexec/platform-runner/<tool>` are
links through `current`, so `sudo -n platform-tofu`, the sudo rules and the
unit files keep their paths. A job finds its own shelf once when it starts.
From then on it calls the tools of that shelf, by path and by name (its
`PATH` has the shelf first, and repo scripts get `PLATFORM_TOFU`). So a role
run that moves `current` does not change the tools of a job that runs.
`platform-role-self`, `platform-github-token` and `platform-plan-source` are
also plain files at their fixed paths, so a role run works even when
`current` is broken. `platform-tofu-source` (the fetch of `apply` and
`destroy-target`) is only on the shelf. Old shelves stay; no task deletes one yet. A role run
that changes a tool adds a full new shelf, so the gateway file watch (rule
100312) reports each file of it.

A commit that changes only gateway tools needs no exclusive role run.
`sudo -n platform-role-self tools <commit>` takes the role lock shared, so
other jobs keep running, plus its own `gateway-tools.lock`. It runs the rest
of the role in check mode first (`--check --skip-tags shelf`). If that check
fails or shows any change (a unit, a sudo rule, a package, the pinned
Ansible), it stops with nothing done and says the commit needs a full role
run. Otherwise it runs only the shelf tasks (`--tags shelf`): it fills the
shelf, moves `current` and moves the box user sync to that commit. Jobs that
already run keep their shelf; jobs that start later get the new one. It is a
role run like any other: it needs its own journal.

### One sign-in for a batch of mints

Plan every mint of a step together, so that Samuel signs in once:

1. List each mint command in the journal.
2. Run each command with `--preflight` on the gateway. It checks every input
   that needs no API call and reads no key. Fix every failure before step 3.
3. On workstation-01, start `scripts/openbao/staff-approve.sh --count <N>`.
   Samuel signs in with his YubiKey.
4. Start the N mint commands on the gateway together. Paste each waiting
   accessor into the waiting script: `cat /run/arcforge-mint/*.accessor` on
   the gateway lists them (one file per job, #694).
5. The script shows each path. With `--expect`, it approves only the listed
   reads, with no typed `yes`; without it, Samuel types `yes` once. Each job reads its key
   once; the staff token is revoked.

This batch route is the default. Only explicit `--job-approval` (#781), on either
`mint-token` or `linode-mint-token`, starts sign-in inside one job instead;
it then needs one sign-in per mint.

`mint-token --job-approval approval-test [--parent cloudflare|linode]` is the
phone acceptance job for that route. It runs the same openbao-mint device flow
and writes the same root pickup record for the parent path, so
`781 device-pickup <pid>` works for it, but it never signs in as the gateway,
reads or approves a parent, or calls a provider. Grant prints
`{"approval_test": "granted", ...}` and revokes the approve-only token; Deny or
an expired code releases none.

Never approve a read outside this script, and never more reads than the list holds.

Without `--expect`, ask for the `yes`, or relay a device code, only when the window shows it: the
script has printed every path and waits at `Approve these N reads? Type yes:`,
or the job has printed its code. A `yes` typed before that goes to the wrong
prompt and does not count, and a device code expires while it waits. Post such
an ask at once, as a live-timer ask, with the time it expires.

### One touch for a chain of key jobs (key window)

Samuel chose a 30-minute key window on 15 Nov 2026. One YubiKey approval then
covers a listed chain of named key jobs, so he does not sit through one
approval for each job.

1. Arc opens the window with a `sitting` line (see the device approval gate below), with
   1 to 8 different entries. The plain `key-window <ENTRY>,...` line is gone:
   a window without the sitting's YubiKey wires would spend the approval and
   still leave each YubiKey job unable to run. The forced command runs
   `platform-key-window`. It checks the list and becomes its shelf's
   `mint-token --job-approval window <list>` (same process id). It prints `mint-token: approval process <pid>` and
   `mint-token: this one approval covers job N of M: <entry>`, so the approval
   message lists every job. Lane one-sitting.
2. Samuel approves once. The window reads the Cloudflare master once and holds
   it in memory only. It opens the root-only socket
   `/run/platform-key-window/socket` and prints `{"window_ready": ...}`.
3. Arc starts each listed job with its own route and its own lane. A YubiKey
   job also needs its wire in the sitting.
   The job's `mint-token --job-approval` child asks the window first. The
   window gives the master only to a root caller (`SO_PEERCRED`) that is a
   `mint-token --job-approval` child of the entry's own tool, run from a
   root-owned tool path with the entry's exact arguments (a full SHA may
   follow). The asker must have no sudo variables (a person's
   `sudo mint-token` never qualifies), and the asker and every process up to
   the tool must run with all uids 0. Each entry gets the master once. The child prints
   `the open key window covers this job; no new approval`.
4. The window closes when every entry had its turn, or after 30 minutes. It
   prints `{"window_closed": ..., "used": [...], "unused": [...]}`, removes the
   socket and drops the master. A job that is not listed, or that comes after
   the close, asks for its own approval as before.

The entries are the table `WINDOW_JOBS` in `scripts/cloudflare/mint-token`:
`order-state-setup`, `order-console-key-scopes`, `keycloak-host-key-scopes`,
`bootstrap-apply-revoke`, `widgets-setup`, `widgets-finish-mint`, `widgets-remint`, `stack-keys-clawrouter-access`,
`stack-keys-clawrouter-router`, `stack-keys-website`, `stack-keys-chatwoot-host` and `clawrouter-rotate-admin-token`. The window
mints and changes nothing itself. It adds no job and no scope: each job keeps
its own fixed steps and its journal. Only one window can be open: it holds
`/run/platform-key-window/lock` from before its approval to its close. A new
window removes a socket that a killed window left. The Linode parent and OpenBao's own sign-ins are not in
the window.

#### Read the window, and close it early (#1676)

The window keeps its own record, `/run/platform-key-window/state.json` (root,
`0600`). It holds the phase, the process id, the list, the digest and the turns.
It never holds the device link, the code or a key. Two Arc lines read or stop it.
Neither reads a key or needs a go:

| Line | What it does |
|---|---|
| `key-window-status` | One JSON line, `window_status`: `none` (no window since boot), `waiting` (the device approval is not recorded yet), `open` (the approval is recorded: `approved_at`, `until`, `used`, `unused`), `closed` (`reason`: `all used`, `time limit`, `cancelled`, `not approved` or `stopped`) or `gone` (its process ended with no close). |
| `key-window-close <pid>` | Stops the waiting or open window that process `<pid>` runs. `<pid>` must be the window in the record, with the same start time, and the process must be `mint-token --job-approval window`, so a close never stops a newer window. Exit 0: closed; 5: no such window, nothing changed; 4: it did not end in 15 seconds. |

Before a new sitting, read `key-window-status`, not the clock. Only `waiting`
and `open` hold the lock. A second sitting while one holds the lock is refused
before any approval ("another key window is open"), so two codes are never
both live for one gateway.

When an open window has turns left that are still wanted, run the jobs. Do not
open a new sitting. To start again at once (a wrong list, a code that went to
the wrong place, or a lost approval message), close the window with its pid,
read `closed` with `reason: cancelled`, then open the new sitting. A close
drops a waiting window's device code: the process that polls for it ends, so a
later approval of the old code reaches nothing and opens nothing. A close of an
open window gives no more turns. A job that already had its turn runs on. The
window exits with code 6 and prints `{"window_closed": ..., "reason":
"cancelled"}`.

### Posting the approval link

A sitting prints a device link and a code (`ABCD-EFGH`). Post both to Samuel
the moment they appear: a code lasts about 7 minutes (two expired on 17 Nov
2026 because the link reached him late). He checks the code and that the client
says **vendor-parent approval**. A tool that holds its output until it exits
hides the link: run it in the background, write its output to a private file,
and read the file every few seconds. Do not expect a YubiKey step before the
gateway asks for one. After the approval, check that the job went on.

### The device approval gate (#1306 step 1)

Samuel chose "Yes, everyday infra" on 15 Nov 2026. A typed sentence is not a check that
code can verify, so there is no typed go. The gateway runs a **yubikey** job only when the open window lists that
job's exact wire command. The window opens after Samuel's one device approval for the
sitting. A sitting that has key jobs too still has one touch.

1. The order. `queue-check order` adds `digest` to the approval JSON. The digest is
   SHA-256 over the queue, mode, order link, base, until and job fingerprints. In the record, each
   YubiKey job names its exact gateway command (`wire`), and a key job can name its
   `key_window` entry; a wire that runs a key-window job must name that entry, or
   `queue-check sitting` refuses (the job would ask for a second approval).
   `queue-check sitting <record> --approval <order output>` prints the one
   gateway line that opens the sitting:
   `sitting <entries>|- <digest>|- | <wire> | <wire> ...` (at most 8 entries and 16 wires).
2. The sitting. The forced command checks that each wire is a YubiKey route, and that no
   wire is listed twice. `platform-key-window` passes them to
   `mint-token --job-approval window`. The window prints the digest line and every job as
   "this one approval covers job N of M: ...". Arc's approval message lists all of them and
   names the first 12 characters of the digest. With key entries, the approval is the
   master read. With none (`-`), it is the device approval alone, and no key is read; the
   message then says so. Lane one-sitting.
3. The jobs. Arc runs each job with its usual line, within 30 minutes. For a YubiKey
   job, an installed owner claims after safe preflight, before protected execution.
   Other gated routes first run `platform-go-claim <hash>` (sudo). The hash is
   SHA-256 of `go:` and the wire. The window gives each listed wire one turn. It gives a
   turn only to a root `platform-go-claim` with exactly that hash, which sudo started for
   `arc-operator` (`SUDO_USER`). Only Arc opens a sitting, so only Arc uses its turns. Exit 5
   means the wire is not listed or had its turn. The tool then does not run.
4. Which jobs are gated. Each job type that is not a no-stop or one-sitting row of
   `scripts/gateway/lanes.toml` is gated, and so is a job type with no row. Two are not:
   the device pickup, which delivers approvals, and the 846 team routes, the
   coordinator's protocol scope. A test keeps the forced command's list the same as
   `lanes.toml`. The routes with no row today, all gated: `1266 stripe-cleanup-apply`,
   `1184 widgets-state-key`, `-bootstrap-plan`, `-bootstrap`, `-mint`,
   `-apply`, and `wazuh-alloy-pause`. The fixed cleanup check, widgets plan and
   RoboForge provider comparison have explicit no-stop rows. Aegis's gated jobs (`batch-timer-on`,
   `wazuh-alloy-pause`) wait for a sitting of their own: an Aegis claim is refused.
5. `admit <job>` reports "yubikey: the open window lists this job" or "no open window
   lists this job". It does not refuse on that: an agent admits a job before it asks for
   the sitting.
6. Admit first. The role owner validates locks, target, dependencies, exact source,
   floor and source layout before its claim. Safe failures spend no turn. The
   customer and widgets owners also validate their locks and source before claiming.
   Stripe cleanup completes GET preflight before its apply claim and write-key read.
   A claim still spends exactly one turn. Candidate execution, including Ansible
   check mode, can have effects. Never replay an uncertain or consumed wire.
   Reuse only the same unexpired wire that the window still reports unused.
   A `not-started` receipt does not regrant a consumed turn. Other gated owners
   retain their existing claim placement; this is not a blanket retry permission.

7. No way back past the gate. `platform-role-self` records the commit of each role run
   (`/var/lib/platform-role/installed`). Until its first run writes that file, it reads the
   role's own pin of the last run (`box-users-sync.ref`). It refuses a commit that is not
   that one or ahead of it, so an older commit cannot put back a selector or tool without
   the gate. With tools installed but no record, it refuses and a person checks the host.
   Only a new or rebuilt box, with no tool shelf, runs with no floor. The way back is a
   revert on main. What this does not cover: a newer, reviewed main commit can
   still change or remove the gate. The installer does not judge source. Independent
   review of each gate change is that control (#1306 step 1f).

The approval message comes from the window's own lines. Arc carries the message, so
Samuel reads the list before he approves. One approval can open only listed routes, each
once, for 30 minutes at most.

### OpenBao Raft commands (#743)

OpenBao-only additions to the existing fixed platform-openbao dispatcher:
- sudo -n platform-openbao raft-playbook <commit>: preflight main's unsealed
  transit seal, then serial role on the three production voters, never drill/unseal.
- scripts/openbao/staff-ceremony.sh --raft <commit>: workstation recovery-kit
  PIN/touch; pipes only the recovery key to fixed raft-staff on the gateway.
  Applies reviewed policies and registers host-local snapshot public certificates,
  then revokes ephemeral root. No arbitrary flags/hosts/files reach the dispatcher.
- sudo -n platform-openbao raft-check <commit>: read-only Raft peer table; succeeds
  only for exactly the three named voters with one leader. No token output.
- sudo -n platform-openbao raft-recover <commit> (#1216): outage repair, only
  when no voter is active. Stops the three voters, copies each Raft folder
  aside, writes peers.json with each voter at its tailnet name, starts -2 and
  -3, then main. No token or key; deletes nothing.
- scripts/openbao/staff-ceremony.sh --revoke-stray-root <commit>: recovery-kit
  PIN/touch; revokes every other root token (one a stopped run left valid),
  then its own.

These are source interfaces, not installed commands or live approval. Each needs
reviewed merged main, Samuel's order and a journal that holds them (see
"The order and the journal"). The locks set the run order; there is no
coordinator slot. A fix in the job's own files runs under that order.
Drafts and remaining gates: deploy-drafts/openbao-raft/record.md. Customer commands,
runtime secret-delivery changes (#756/#758) and bootstrap/logging (#748) have
separate owners; this section changes none of their command contracts.

### Stack keys in OpenBao (#756; source only)

Nothing is switched: no stack reads OpenBao, and the gateway has no stack-key
Agent. [Stack keys in OpenBao](stack-keys.md) owns the contract: where the
keys are, how `platform-tofu` reads a switched stack (root's
`platform-stack-keys`, never the old key file after the switch), the reader's
own Agent identity, `place-key --openbao`, `place-key --migrate-openbao`,
the mint writer and the steps of one stack's switch.
[Draft journal and queue](deploy-drafts/stack-keys-756.md) is not an
approval. No key file or provider key is removed by any of this. Commands
still take main; saved allow rules do not change.

### Separate c0test fresh reset

Arc-only `c0test-reset-plan SHA` (one-sitting) and
`c0test-reset SHA ID` (exact YubiKey wire) implement Samuel's scoped
2 December deletion of c0test backup objects and old VPS 110786270 only.
The preserving `c0test-rebuild` behavior is unchanged. The complete-module
refresh proof, durable no-repeat phases, purge verification and first-boot
contract are in [the operator guide](gateway-operator-route.md). No bucket,
WARP, tunnel rename, own-state migration or other box is admitted.

Reset check proof uses a reviewed source manifest and a private, provider-free
OpenTofu plan. It binds all 63 check objects to the actual plan inputs and
customer files. The supported context is the default workspace with c0test
alone in the gateway expansion. Team module expansions must be empty.
The helper refuses changed source, unsupported paths, missing evidence and
failed checks. A separate ledger can prove an unknown result without changing
its status. Provider-dependent proof requires matching effective inputs across
the exact host and module plans. The private state snapshot binds lineage and
serial through reset-only `state pull`. The proof plan is never applied.

The final saved binary remains the narrow host replacement plan. Post-apply
checks require a fresh state context. The preserving rebuild and global
all-pass guard remain separate. Source tests do not prove live provider
acceptance or authorize device approval.

### Privileged source installation and approved automation

Installing new privileged repository code needs the exact full-SHA YubiKey
wire at its installed owner, including role/tools/check: candidate Ansible
can opt out of check mode. Root/nested callers, environment names and candidate
lane metadata grant nothing. Existing review, CI, source floors, target and
credential restrictions remain. Release channels/tags must be resolved before
the sitting. The legacy 1066 check alias is retired; use customer-check c0test SHA.

After an attended successful role/tools install, the role owner verifies every
shelf tool and fixed selector/plain repair owner against the exact downloaded
source, including modes and root custody. It also checks that source did not
change during installation. Only then does it retain the entire source tree at
`/opt/platform-tools/sources/<SHA>` with a private successful-install receipt.
The source floor, `current` and `box-users-sync.ref` are selectors, not proof.
Snapshot contents and custody are rechecked before use; retained source and old
tool shelves are not deleted when current moves. `platform-go-claim` and the
approved-source reader join the plain repair island, so broken current does
not prevent an attended role repair. The forced selector remains the fixed
`/usr/local/libexec/platform-runner/platform-operator-command`, including its
active withdrawal decisions, not an sbin sibling.

Every target wrapper requires successfully installed source before executing
repository code, including check/read modes, migrations and nested jobs.
Missing or corrupt activation is a source-install prerequisite, never an
alternative attended candidate execution route. Only role/tools/check can
execute new repository code under their exact source-bound hardware wire.
A target hardware sitting grants its operation, not installation of its code.

Already-installed approved source can run again without an independent source
installation touch for each operation. Existing operation-specific permission,
credential and runtime hardware gates still apply; source reuse never waives them.
Local infrastructure permission-bearing placement (GitHub App trust/code keys,
Boat provisioning key, router administration, provider/trust credentials) uses
place-key's existing native OpenBao staff-approval sentinel before local input
or copying. Ordinary billing/model/mail product secrets are not newly gated;
OpenBao placement retains its native staff approval, with no second source touch.


Each job gets a new private mutable copy, never executes
providers or Ansible in the retained snapshot, and overlays only validated
customer data from its separate exact main commit. The installed snapshot's
form checker validates every customer file before Ansible: candidate Python,
templates, YAML executable content and path/type substitutions are rejected.
Order cuts and user-sync pins must name successfully installed snapshots.
New main is data, never a fallback source of executable order/stage-8 code.

Users sync selects dedicated customer/team users playbooks: access admission,
identity scopes, roster and durable roles only, through the already-installed
reconciler. It does not install plugins/config helpers, repair audits, provision
backup/router/Twilio secrets or run the team whole apply. Maintenance remains
excluded from automatic users sync; unrelated Arc-only hosts stay Arc-only.

Batches cannot install candidate code unattended. Exact post-success attended
receipts reconcile already completed steps; role reconciliation verifies current
installed bytes as well as the full-role receipt. Check-only observations do not
erase prior full-role success, and neither checks nor an early floor/pin creates
a new full-role success. No reusable batch approval token or fabricated last-good
file is part of recovery.

**Scope and acceptance:** this repairs repository SOURCE custody and its installed
owners, not every downloaded OS package, npm dependency, plugin or runtime byte.
Those artifact/update owners retain their own verification and approval work.
Local filesystem/process fixtures are not live gateway/YubiKey acceptance.
Before rollout, independently review the complete source patch, require CI, and
prove the installed route with real accounts, actual fixed paths/sudo rules,
wrong/missing/replayed source wires, ordinary paid orders/users/health and
unchanged unrelated host refusals. A source-only patch is not deployment proof.


#### Retained reset source integration (not live acceptance)

The preview remains **c0test-reset-plan SHA**. Unchanged original63, strict host,
root-output and full-state checks must pass before publishing a random private
bundle ID. Host ciphertext + actual show JSON are retained before the fixed
module refresh can overwrite reviewed.tfplan. The separately retained module
binary is proof-only and can NEVER be the replacement apply candidate.
R7's accepted primitive remains byte-identical; no bounds, initialized-link or
provider/tool refusal was relaxed. A fixed private companion binds R7's exact
manifest to crypto-tool identities, encrypted state-key configuration and SOPS
key bytes. These secret-derived fingerprints stay private and never enter
public receipts, logs or journal evidence.

**c0test-reset SHA ID** is the only apply wire. SHA-only apply refuses without
replanning. Arc/Haven only; the existing sitting/go claim binds this entire wire,
so another ID is another hardware grant. No mint/go protocol change exists.

**Independent actual-plan review is an external coordinator obligation, not a
new machine-attestation policy.** Samuel may independently inspect Arc's actual
retained plan. The coordinator must record Samuel's verdict for the full SHA
and opaque ID in the existing Deploy journal BEFORE requesting its exact-wire
hardware sitting. Code/source review, a successful viewer, or hardware possession
alone does not prove inspection. Neither owner nor viewer creates an approval
boolean or attestation. Root authorization proves exact-wire consent; it trusts
the existing coordinator/journal workflow for human review, as other reviewed
apply lanes do. A machine-enforced two-person verifier would require a separate
policy/security decision; this source does not invent one or silently waive
human review. No actual review or hardware authorization occurred in this work.

Samuel's own verify-required-key account alone may run **sudo -n platform-tofu
c0test-reset-view SHA ID** in his private, unrecorded attended terminal. All three
TTYs and SUDO_USER=samuel are required. A fresh selected archive first rebuilds
the pinned evaluator closure with the state encryption key and backend-only read
credentials. It then restores and verifies the private retained custody before
showing the fixed plan only to /dev/tty. No provider credential, provider write
key, certificate, forced command, job or agent sudo form enters this route.
Terminal nonrecording is a human operational prerequisite, not a
claim this source can machine-verify. Viewing records no verdict or wire grant.

Before the first floor or authority PUT, fresh retained proof, complete raw
state, old pin and full fixed custody must still agree. A cross-bundle O_EXCL
old-ID reservation is durably file/directory-fsynced before the one-way bundle
claim. The companion's applying verification rechecks immutable artifacts,
manifest, source/customer/module/template/initialized/provider/evaluator and
crypto identities, expiry, inherited exclusive customers lock, exact reservation
and phase. It accepts only the manifest's original floor or the selected SHA
at the defined transition; it NEVER treats read-consumed as fresh approval.
Owner proof revalidates current state/pin before the authority PUT and retained
host effect. Core then pulls state and shows a sealed copy of those EXACT host
ciphertext bytes, compares private JSON precisely and writes an independent
O_EXCL host-attempt marker BEFORE apply. Module bytes and caller paths cannot
select the effect. Lost/failed/timeout outcomes remain consumed forever, even
if Core never starts. There is no replay or resumption route.

After apply the unchanged strict fresh host/module proof, same-lineage serial
advance, exact new provider ID/IP, all-root output/type/sensitivity convergence,
purge-empty/token-revoked receipt, backup rebind, pin retirement/enrollment and
first-boot verification remain required. Only successful completion marks the
bundle applied. Independent review of the complete new source delta and U2's
native/bootstrap/host integration is still required before a live cut; nonempty
real disk masks still refuse. Fixtures do not make this deployment-ready.

**c0test-reset-reconcile SHA ID** observes consumed custody and the durable
old-ID phase without writes, retry/resume, floor rewinds, marker clearing,
provider plans, provider token issuance or purge actions. Historical expiry and unavailable Core do not grant retry.
Reconciliation still requires the retained successful-install snapshot and
current installed owners. A newer source floor does not block this read-only
path. Optional fixed observations use only existing plan read keys:
Linode GETs for the fixed old ID and exact c0test label, and backend-only local
initialization/state pull using only existing backend read keys and encrypted
state configuration. No providers/modules/plugins are loaded by the state
reader. Before any credential/key read, the current owner admits only the
exact reviewed complete customers versions-file content identity. Unsupported
historical HCL yields unknown, without decryption, Core or provider calls. The
backend/encryption configuration comes from fixed current-owner literals: the
shared customers R2 destination, PBKDF2 and AES-GCM only. Historical HCL is never
interpreted or copied into Core. Filtered provider inventories require every
row to have the exact requested label, unique positive integer ID, bounded
single-page/count metadata and agreement with the direct old-ID lookup; an
ignored filter or inconsistent/malformed row is unknown, never absence.
A missing binary, read credential, backend or provider yields unknown,
not permission to retry. A configured switched-key source uses the installed GET-only
platform-stack-keys owner with its existing OpenBao Agent read token; no login,
mint, renewal or revocation occurs. A refused switched read never falls back to
a legacy file; only the owner's explicit not-switched exit permits that file. Fresh provider/state observations and receipt-only purge/token
claims are distinguished. Reconcile also compares current public host pins with
the old/new recorded pin. It never asserts fresh bucket emptiness or re-tests
revocation with a revoked credential. It always reports retry=false,
approved=false and evaluator_readiness=false.

U2 consumes only the fixed private API:
Proof(..., state_reader=..., state_bytes_reader=...),
Proof.acquire_saved(host|module, bundle_id=ID, custody=..., show=...).
The owner supplies fixed callbacks, never an operator JSON/path registrar.
show returns actual private Core JSON bytes, not parsed floats. Captured plans
bind ID, slot, state generation, ciphertext/JSON fds and precise correspondence.
Proof.retained_host_copy(captured) supplies a sealed ciphertext memfd for that
same host handle only; module/foreign/stale captures refuse. U2 owns closing
the returned fd, native/schema/config/provider binding and both-ticket point-of-
use validation. The reset owner closes retained originals on every exit.
No original63 status or replacement-host mask is weakened. The effect/check
owner changes invalidate R3's old owner_sha256 closure: exact-delta review is
required, never silent hash repinning or reuse of unused-source acceptance.

## Fixed team server Git action

Use only the team server ID from the approved private inventory in place of `TEAM_ID`.

The installed customer owner supports `support-git-check TEAM_ID SHA` and
`support-git-repair TEAM_ID SHA PLANID` through the existing operator selector.
The repair requires a detached journal job and a dedicated, single-action
YubiKey sitting under Samuel's existing private staff identity.
It admits only the reviewed official `git`/`git-man` repair on the pinned instance.
It grants no remote shell or generic support-root membership.
See [the fixed action runbook](support-access.md#one-fixed-team-server-git-repair-source-only)
for installation, exact wires, honest notice failures and no-replay handling.

## One workstation file for the offline Staff stage in #2835

Keep the original agent stopped. Preserve both machines and all earlier
archives. The earlier restore is consumed. Check the old record with
`sudo -n /usr/local/sbin/platform-role-direct status stage-2835-restore`.
Require exactly the interrupted start at e1511715. Confirm the prior reader
was revoked or expired with the owner before proceeding. Never reuse its
temporary settings or restore command.

Compare the stopped source inventory and the offline workstation copy in
the private request. Require a matching compressed digest, intact databases
and matching receipt. Schedule the full reviewed release and a separate
attended file window with Gateway Deploy. Check active source, floor, CI,
pin and journals first. Require only the previous interrupted starts for
`stage-2835-restore` and `stage-2835-file` at e1511715 and 6ac5a822 respectively.
The old temporary receiver has no reusable checkpoint. Reconcile the earlier
process and locked account. Never replay either job or delete unknown files.

After an explicit release, run
`python scripts/gateway/stage-file.py FULL_SHA stage-2835-part1` in the
private Windows job terminal with the approved Ubuntu workspace present.
Check that the selected journal has no previous start. The sender checks the
archive before launching the installed gateway client. Only the named operator can run
`sudo -n /usr/local/sbin/platform-role-direct stage-restore FULL_SHA JOURNAL`.
The workstation touch and Staff approval are separate for each attempt.
The gateway checks the pinned instance and earlier locked account. It
refuses unexpected staging contents and needs no object storage access.

If interrupted, stop and reconcile both journals, the original process and
the destination. Only after separate approval and release, use the same
sender with `stage-2835-part2` on the same or a reviewed descendant release.
It requires an interrupted part1, no previous part2 and a private parts
directory containing a contiguous, incomplete prefix. A complete set,
existing offline tree or unexpected residue requires manual reconciliation.
No automatic fallback or further attempt is allowed.

The offline file job holds the destination lock through the final journal
write. It uses the tools and shared role locks only for setup. Before the
sender starts streaming, the job verifies the pinned receiver and session,
then releases both setup locks. The existing SSH child and in-memory code
finish the transfer on the original revision even if the gateway is updated.
Do not launch gateway tools or reopen the active release during the relay.
A gateway update can proceed during the upload. A job for the same box waits.
The workstation allows two hours for setup. At receiver readiness it starts
a separate four-hour deadline for the three-hour relay and final checks.
These limits do not extend Staff approval or permit a retry.

Only the destination creates the temporary receiving identity. The sender
verifies the SHA-256 of any saved prefix against the workstation copy,
then seals only the remaining 64 MiB pieces to the new public recipient.
The raw terminal uses bounded frames with OpenSSH escapes removed.
Only authenticated complete pieces enter the locked account's private
parts directory as mode 0600 plaintext. Preserve them for reconciliation. No password or private key crosses the link.
The receiver verifies the exact compressed hash before unpacking and checks
the complete tree and SQLite copies in isolation. Compare the 14 receipt
counts against the private record. No application startup or traffic
change is included.

On interruption or mismatch, stop. Read both job records, preserve the
destination and reconcile with the owner. Never repeat a started job.
Rollback removes the new command in a reviewed role release. Do not restore
the previous spent permission or discard the evidence.

### Isolated browser sign-in (#2835)

The browser origin completed at 03513a5b. Its command is retired. On the
named workstation route, verify active source, the completed web receipt,
unchanged sole owner, an unused stage-2835-identity journal and the protected
route to the same socket. With separate Staff approval run
`sudo -n /usr/local/sbin/platform-role-direct stage-identity FULL_SHA stage-2835-identity`.
Never replay a started job.

The installed OpenClaw 2026.12.17 browser profile lookup needs an outbound
Cloudflare identity GET. The job requires the exact previous configuration,
a healthy socket, an active private network with only loopback and external
TLS reachability. It tests a dedicated Unix socket before restarting the
same service. Only its user may connect. A per-request service sends only
the standard Access assertion to the fixed team identity endpoint over
verified HTTPS. It never follows redirects. The Node preload forwards only
that exact lookup. OpenClaw retains identity, email and role validation.
Recheck this transport contract before any runtime upgrade.

No public route, model, general network, new group or original source
changes. A successful journal proves local readiness only. Verify a fresh
signed-in session and existing history separately. On failure reconcile
the journal and host before any action. The installer attempts to restore
the prior web unit. For later withdrawal use reviewed host maintenance to
stop the writer, remove the identity override, disable the identity socket,
drain accepted instances, remove only the new identity files, reload systemd,
start the previous browser service and verify isolation and socket health.
Do not collect browser assertions or identity responses.

### Reconnect the staged history once (#2835)

The previous history job is spent. Its journal has only the start event
on 0e1a27e35c92a7e913d372b4270b6888e66e1a6b. Never replay it.
Confirm the exact active release, unchanged sole owner and unused new
journals. The same named operator uses two separate attended Staff approvals.

1. Run `sudo -n /usr/local/sbin/platform-role-direct stage-inspect FULL_SHA stage-2835-inspect`.
   Confirm the original service, isolation, protected socket and previous
   mask, both trees, empty schedules, no runs, and the specific difference
   in grant column order. The service keeps running. Use read-only SQLite transactions on live
   data and private copies checked for concurrent changes otherwise. Stop on missing evidence.
2. After the successful inspection receipt on this exact release and a
   separate maintenance window, run `sudo -n /usr/local/sbin/platform-role-direct stage-relink FULL_SHA stage-2835-relink`.
   The job repeats the inspection before changes. It preserves both
   existing trees and uses a third copy. Compare named columns including
   types, nullability, default, key position and generated column metadata.

The job stops the browser and writer while making an isolated working copy.
Only session groups and paused automation definitions come from the retained
machine store. No credentials, grants, profile assignments, pending runs or
delivery receipts are imported. Session path changes affect the copy only.
The old and new state directories exchange atomically. The previous tree
remains hidden from the writer by an independent persistent drop-in on both
success and rollback. A separate startup condition requires the volatile
attended marker during the exchange. On an interrupted reboot the host owner
must reconcile both directories and the service before clearing the condition.
The current login policy, private network,
disabled scheduler and model restrictions remain. Check the journal and
the signed-in agent, image, history and all 14 disabled jobs separately.
Never replay. On failure check the original directory identity, service,
drop-ins and socket before further work. Incomplete rollback needs the host
owner. Keep both trees and reconcile any new writes before later withdrawal.

### Standard customer readiness after the verified handoff

The named operator only, after the completed inspection and relink at c3883844. Use the
active full release, check its receipt and the unused stage-2835-standard
journal, then obtain an attended Staff decision through
`sudo -n /usr/local/sbin/platform-role-direct stage-standard FULL_SHA stage-2835-standard`.
Use the same launcher's `status stage-2835-standard` for reconciliation.
The separate journal preserves the existing 20 migration events.

The four progress messages check the protected writer and three trees,
read-only session and pause evidence, absence of the standard account,
group, home and profile marker, then minimum storage and kernel prerequisites.
Require the completed exit-zero receipt. There is no enrollment, package
installation, restart, tool enablement, login change or sandbox acceptance
under this job. On failure preserve the running service and all trees.
Do not replay. A separate reviewed adoption must repeat these checks, use
the customer role's isolation profile, validate the sandbox and permissions
and preserve all 14 disabled jobs before publishing a new writer.

### Prepare the isolated customer runtime beside the restored service

After a successful stage-2835-standard receipt at 3e26d864 and a fresh
reviewed full installation, the named operator may run
`sudo -n /usr/local/sbin/platform-role-direct stage-engine FULL_SHA stage-2835-engine`
once with separate Staff approval. Check the prior release and unused job
first. Require the end receipt with exit 0 and the same installed source.

This repeats the data and host checks, keeps both box locks and uses the pinned
build connection for a one-host play. It installs the customer prerequisites,
metadata filter, standard service account, rootless engine, filtered web
network, browser image and isolated loopback desktop. It does not move data,
start a new Gateway, install provider credentials or switch traffic.
No command here grants a shell. An interrupted installation may leave a
partial account or running desktop. Preserve the isolation marker, existing
service, SSH policy, all state and schedules. Reconcile before a separately
reviewed continuation. Never repeat the fresh install or remove an existing
home. Acceptance of actual chats and the later writer switch are separate.

### Check the interrupted customer engine preparation

After the one unfinished engine start at 6efbe9cf, verify the original
standard receipt, the new full installation and the unused check journal.
With separate Staff approval the same named operator runs
`sudo -n /usr/local/sbin/platform-role-direct stage-runtime-check FULL_SHA stage-2835-runtime-check`.
Check `status stage-2835-runtime-check` for completion. Do not replay any job.

The host check repeats writer, browser, retained history and paused schedule
checks. It reports fixed yes/no observations of package, account, home,
marker, daemon masks, the customer daemon process and host port 5900.
The probe never connects to Docker or the desktop. A zero can mean unavailable.
The unit-file flag checks only the named system file. The listener flags
cannot establish container ownership or isolation. Investigate other-5900=1. A successful inspection does not certify the sandbox or authorize
a switch. The original unfinished receipt remains intact. Reconcile any
missing result before planning a continuation. Do not remove the home,
start services, change routing or enable schedules under this action.

### Isolated browser origin (#2835, historical only)

The previous browser check stopped at its start record on 7bf9db1d. That
command is retired. Verify the existing request and inventory, single owner,
effective MFA and installed release before asking for a new approval. Check
the ten previous journal events, interrupted check and unused stage-2835-web.
The named operator uses the gateway launcher and a separate Staff approval for
`sudo -n /usr/local/sbin/platform-role-direct stage-web FULL_SHA stage-2835-web`.

The job ensures missing box groups without adding members. Empty groups can
persist if later checks fail. It requires one verified owner as the only
effective administrator. It stops the transient writer, preserves its marker
and excludes concurrent startup through a systemd conflict and starts the enabled isolated service with a
temporary browser configuration. The private config and restored archive
remain intact. A root-only Unix socket feeds a proxy inside the private
network. No host TCP listener, DNS, tunnel, provider login or channel change.
Check service, history, health and successful journal before publication.
The temporary roster requires a reviewed refresh when membership changes.
Model access still needs an approved outbound path.

On setup failure the installer attempts to stop the proxy and return to
the private service. Require host reconciliation on any incomplete receipt,
including a disconnect. Never replay. For withdrawal after publication,
withdraw the exact protected hostname first, preserving build SSH and the
terminal 404. Use reviewed host maintenance to disable the socket, stop
the proxy and service, remove only the web override and new files, reload
systemd and start the unchanged private unit. Verify private health and one
writer. Never restart the original source.

### Automatic private startup after launch (#2835)

The active private writer has a completed `stage-2835-launch` receipt at
`6ddfa77f`. The earlier launch command is retired. On an admitted descendant,
check that receipt and an empty `stage-2835-service` journal. The named
operator uses the workstation launcher, then the one-use direct command
`sudo -n /usr/local/sbin/platform-role-direct stage-service FULL_SHA stage-2835-service`
with a separate Staff approval. Never replay a started journal.

The installer verifies the same instance, active isolated writer and earlier
inactive units. It installs a root-owned helper and enables
`stage-2835-persistent.service` without interrupting the current process.
The current boot marker blocks a second writer. At the next boot the marker
is gone and systemd starts the service as the same unprivileged account.
It uses the same working copy, enforces network isolation, checks private
RPC and reads the history tables before signalling ready. Check the zero
exit receipt. On the next planned reboot the host owner must check service
readiness. Do not reboot just to exercise the install.

Before reboot the host owner can disable the new unit while the original
process stays live. After reboot stop the new service before any replacement.
Keep every data copy. No DNS, Access, provider login, public traffic or
scheduled work is authorized by this job.

### Historical private recovery after the interrupted start (#2835)

Both `stage-boot` and `stage-resume` are retired. Preserve the Linode, verified
transfer, all staged pieces and both earlier working copies. Require an isolated
start order, all 14 verified counts, the completed `stage-2835-part1` on
`4c141828`, one interrupted `stage-2835-boot` at `15f38fbe` and one interrupted
`stage-2835-resume` at `4cdaa4b0`, in order.
Check all three records with the installed direct status command and require an
empty `stage-2835-launch` record. After verified installation of a reviewed
descendant and separate release, the named operator runs through the launcher
`sudo -n /usr/local/sbin/platform-role-direct stage-launch FULL_SHA stage-2835-launch`.
Require a fresh hardware and Staff sign-in. Never replay a started job.

The host checks that both previous units are inactive or failed, both main
PIDs are zero and neither account has any processes. A second check immediately precedes private startup.
Unknown or active state stops recovery. The new service uses a fresh
locked account. A separate private-network preparation step verifies the
inventory, repairs the six links and creates the private configuration.
The copied machine database requests a client credential migration. Keep
its entire directory, including sidecars, under `retained-machine` in the
new account. Hide it from the service and let OpenClaw initialize a new
machine database. Old device pairings, jobs, session routing records and
machine settings stay offline. The agent stores, memories and conversations
remain in place. After RPC readiness, require nonempty conversation,
transcript, archive and memory tables. Do not run a general repair on the
original. On failure use only the reported stage or fixed error category.

The target creates a dedicated locked account and installs pinned Node and
OpenClaw packages without npm lifecycle scripts. It fetches just the six
project dependencies from the fixed upstream revision before copying data.
Both sides of the local copy run without root privileges. The new service
checks the entire inventory and databases before adding dependencies to its
working copy. Its new private configuration selects the agent with the CLI
history as primary. Neither a public route nor external chat, model
credentials, schedules or backups are installed. The original offline point
and staged pieces remain untouched.

Require the private network, RPC and six-link receipt, a zero exit and a
separate journal check. The transient service runs until stopped or rebooted.
A missing startup acknowledgement triggers a stop and state check. On lost
contact or any ambiguous result, do not replay. Reconcile the journal and
the unit with the host owner. For rollback the admitted host owner stops
`stage-2835-launch.service` and verifies it is inactive. Preserve both copies.
A role revert alone does not stop an already running service.

### Console #3045 comparison hold

The GitHub confirmation in the [release record](deploy-drafts/console-3045/record.md)
covers the bundle. It does not grant a gateway write. The read-only plan
for that source failed the self-hosted tunnel precondition and proposed
changing the CLAWS listing after a live registration. Do not disable the
precondition, copy apply secrets into the plan sandbox or apply that plan.

For the pinned Worker, the attended operator path stops before its ordinary
confirmation prompt. It checks the installed revision, stack contents and
closed predecessor and inspects two full plans under lock. Only a refreshed
listing containing the four expected records can supply the private
preservation input. The only allowed discrepancy in the first listing is
the missing registration. The second listing must be unchanged. Neither
plan is eligible for application. No new release receipt is opened.

The approved application source stays at the exact #3045 commit in the
[attended release record](deploy-drafts/console-3045/record.md). The installed
revision identifies the tools. Match the complete stack, customer and
catalogue trees to the approved source before initialisation. A matching
Worker alone cannot establish those inputs.

Prepare a fresh order only when the inventory discrepancy is understood.
Under the Console and publication locks, compare a new saved plan with
the reviewed source, current state, configuration and rollback target.
Keep both diagnostic plans out of the release. Require independent review
of the new plan and fresh hardware approval bound to that order. A prior
SSH login or a typed plan hash cannot supply a fresh hardware decision.

Record one durable start before the effect. A missing exit or a failed
verification holds the original order for reconciliation. The attended
operator verifies all postchecks in the release record before closure.
A separate post-deployment checker is tracked in #3055. The receipt
validator alone has no approval or deployment authority.

The #3060 asset refresh has a separate inventory-only stop. Only its
exact installed stack with unchanged customer and catalogue trees may
reach the initial listing diagnostic. It always exits before a second
plan, even if the listing passes. This does not change the #3045 release
pin or authorise publication of either bundle.

### Read-only stage identity comparison

Use the installed, reviewed revision with the single-use journal below.
Check status before approval. Keep the original provisioning and runtime
journals intact. A missing pin, multiple matching host keys, a different
algorithm or an unfinished comparison requires separate reconciliation.

    sudo -n /usr/local/sbin/platform-role-direct status stage-2835-host-proof
    sudo -n /usr/local/sbin/platform-role-direct stage-host-proof FULL_SHA stage-2835-host-proof

The provisioning owner checks the provider and workspace under the existing
locks. A fixed read compares the instance, static hostname, stable boot and
public Ed25519 file with the pinned provisioning connection. The Staff terminal
is constrained to that host key path and algorithm. No terminal is started.
The success receipt records agreement at observation time only. Recheck
identity at enrollment and at session start. Never treat this journal as a
grant, a saved host pin or proof of a working Staff endpoint.

### Register the staged machine identity

Run only after the comparison closed successfully. Use the active reviewed
source and the original operator. Check both journals before the fresh
hardware approval. Keep the single-use registration separate from login.

    sudo -n /usr/local/sbin/platform-role-direct status stage-2835-host-proof
    sudo -n /usr/local/sbin/platform-role-direct status stage-2835-host-enroll
    sudo -n /usr/local/sbin/platform-role-direct stage-host-enroll FULL_SHA stage-2835-host-enroll

The gateway repeats the live checks under the host and workspace locks.
The private completion row binds a stable machine digest to the observed
boot digest. No raw host identifiers, public keys or digests appear in
operator status. Require a successful end row and recheck both digests
before use. Treat any mismatch or missing completion as unresolved.
Do not replay a started registration. Registration changes no guest files,
routes, operator permissions or support grants. It cannot open a shell.

### Inactive support package after enrollment

The separate Staff job `stage-host-package` uses the fixed
`stage-2835-host-package` journal and the full installed release commit.
It requires the same Staff operator, distinct successful proof and enrollment
receipts, a fresh hardware approval, the existing host and state locks,
and matching machine and boot observations before and after the copy.

Check the selected source, prior journal and deployment window before use.
The job checks the six installed files against the reviewed package.
It refuses a nonempty destination or installed support units. If interrupted,
inspect the retained journal and reconcile any partial copy before further
work. Never automatically retry or remove files on a live host.

This job cannot start a service, create a login, authorize a session,
change routing or resume the customer runtime. A separate reviewed
operator path is still required.
