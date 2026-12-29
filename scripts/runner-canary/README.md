# Gatewayless runner canary admission

## Choose compute before dispatch

GitHub keeps the workflow and approval record. The **Runner canary compute**
workflow resolves its matrix before allocating a runner. It needs no GitHub-hosted
bootstrap job. Same-repository ready PRs and manual `auto` use this order.

1. Use Blacksmith when `PLATFORM_CI_RUNNER=blacksmith`.
2. Otherwise use GitHub-hosted Ubuntu only with `RUNNER_CANARY_GITHUB_BUDGET=available`.
3. Otherwise use the explicitly funded `RUNNER_CANARY_FALLBACK` value
   `blacksmith` or `boat` (Boat's `boat-small`). An empty selection holds qualification.

Set the budget signal to `blocked` or remove it when capacity runs out.
This uses an operator signal. GitHub billing does not update it automatically.
Manual provider choices must meet the same eligibility rules. `both` means
GitHub and Blacksmith. Enable Boat only after approving that provider for
private source and confirming its runner label. Use isolated runners with no
ambient production credentials or network access.

Run `python3 scripts/runner-canary/compute_route.py qualify --github-blocked`
to check the fallback immediately from outside Actions. The command reads
settings and prints a recommendation only. For local checks, run
`bash scripts/runner-canary/qualify.sh` on a disposable Linux VM with a
clean source copy and no credentials. This runs the same fixtures as CI.
Never attach the operator workstation or gateway to an untrusted job pool.

Before requesting a grant, check the exact operation with the same selector.
Private plans, policy reads and all writer operations currently require
explicit `github` compute and confirmed budget. GitHub's `self-hosted` claim
cannot distinguish an approved provider from another self-hosted runner.
Adding a protected provider requires independent identity verification at
dispatch, grant and execution. Keep access flags off until separately approved.
A skipped job proves nothing. Never switch a granted run, replay an approved
write or retry an unknown outcome. Reconcile first.

## Private saved-plan access for GitHub jobs

`Read private runner canary plan` authenticates a manually dispatched job and
verifies its own saved plan. Staff approval and provider permissions are
separate. This workflow checks the file and removes it when the job exits.

Before setting the repository flag `RUNNER_CANARY_PLAN_ACCESS=enabled`,
verify the `runner-canary-production` environment restricts deployments to
`main` and the existing production deployers. Configure a Tailscale federated
client with Auth Keys Write limited to `tag:runner-canary-plan`. Bind it to
`workflow_ref=arcforgelabs/platform/.github/workflows/runner-canary-plan.yml@refs/heads/main`,
`ref=refs/heads/main`, `event_name=workflow_dispatch`, and the immutable environment subject
`repo:arcforgelabs@283047083/platform@1409878220:environment:runner-canary-production`.
Use the reviewed tailnet policy to allow its ephemeral `tag:runner-canary-plan`
device to reach only OpenBao on TCP 8200. Set the
client ID and audience as environment variables `RUNNER_CANARY_TAILSCALE_CLIENT_ID`
and `RUNNER_CANARY_TAILSCALE_AUDIENCE` in GitHub. The job uses OIDC for both
Tailscale and OpenBao.

The OpenBao owner configures a dedicated JWT auth mount
`jwt-runner-canary-github` with [GitHub discovery and issuer](openbao/github-discovery.json).
After installing the reviewed `platform-openbao` wrapper, use the existing
OpenBao recovery ceremony from the enrolled workstation with the full reviewed
main SHA and `staff-ceremony.sh --runner-github-only`. This one setup call uses
the gateway to reach OpenBao's private recovery listener. The command verifies
the mount and revokes its temporary root token. It sets no default role and
installs no job role. A failed configuration can leave an empty mount behind.
If verification refuses an existing mount, have the OpenBao owner inspect and
reconcile its settings before retrying.
The planner stores the reviewed
plan in the private pilot bucket at `plans/<grant-id>/<plan-sha256>.tfplan` and
records the digest in the private planning receipt. Give the planning operator
the bucket credentials through the approved route. Do not distribute them to jobs.

Dispatch from `main` with the exact grant ID and planning-receipt digest. With
the job waiting for environment approval, use the run ID and its exact commit
to render the OpenBao role and policy with `github_plan_role.py role|policy
<run-id> <commit> github`. Install the policy under
`runner-canary-plan-<run-id>` and role under
`auth/jwt-runner-canary-github/role/plan-<run-id>`. Store the grant, digest, Unix
expiry and a single-object HTTPS presigned GET as `grant_id`, `plan_sha256`,
`expires_at` and `download_url` at `runner-canary/github-plans/<run-id>` in KV.
Publish the pointer privately just before releasing the job, with an expiry
within ten minutes and a URL that expires no later. Remove the pointer, role
and policy after the job. Keep the plan and its URLs out of workflow artifacts,
run inputs and logs. A rerun needs a fresh dispatch and pointer.

## Hosted create and recovery

The hosted entry point uses the protected `runner-canary-writer-production`
environment. It has a separate workflow identity and OpenBao audience from
the plan reader. The writer checks a reviewed release list before entering the protected
environment and again after approval. Leave it empty until the attended Staff approval and database admission tools can
bind an exact request to `github-actions:arcforgelabs/platform`.
The original local tools require an enrolled host. The staged hosted
admission program below still needs live owner qualification.

The OpenBao role renderer accepts `--operation create|reconcile` for this
workflow. Its role name is `writer-<operation>-<run-id>`. Its only data
path is `runner-canary/github-writes/<operation>/<run-id>`.
The read-plan workflow cannot read either write path. Use a dedicated
Tailscale federated identity for each job below. Leave the separate
plan workflow and its client unchanged.

Both clients require the GitHub Actions issuer, their own audience,
`repository_id=1409878220`, `repository_owner_id=283047083`,
`workflow_ref=arcforgelabs/platform/.github/workflows/runner-canary-write.yml@refs/heads/main`,
`ref=refs/heads/main`, `event_name=workflow_dispatch` and the exact subject below.
Use distinct client IDs and audiences. Verify actual claims and effective
tag limits before enabling access. Stop if either identity can use the other
client or the provider cannot enforce these conditions.

- Release uses the immutable subject
  `repo:arcforgelabs@283047083/platform@1409878220:ref:refs/heads/main`.
  Limit Auth Keys Write to `tag:writer-proof`. Store the public ID and
  audience in repository variables `RUNNER_CANARY_PROOF_TAILSCALE_CLIENT_ID`
  and `RUNNER_CANARY_PROOF_TAILSCALE_AUDIENCE`.
- Writer requires the protected environment subject
  `repo:arcforgelabs@283047083/platform@1409878220:environment:runner-canary-writer-production`.
  Limit its dedicated client to `tag:runner-canary-plan` and `tag:writer-proof`.
  Store `RUNNER_CANARY_WRITER_TAILSCALE_CLIENT_ID`,
  `RUNNER_CANARY_WRITER_TAILSCALE_AUDIENCE` and the expected PlanetScale
  host `RUNNER_CANARY_JOBS_HOST` on the protected environment.

For create and remove each job joins before its independent release check.
The new tag reaches only writer-restore TCP 9444. Verify and reconcile use
a separate read-only release job without OIDC or network join, and retain
the plan-only writer join after preflight. The selected release job must
succeed with a nonempty issuer and the unused job must be skipped.
OIDC permission applies to a whole job. The network and identity alone
cannot prove the selected operation. The checker must independently verify
the exact original dispatch and the authorized operation on every request.

Before adding a release, review and qualify the independent per-run
custody issuer. A GitHub job can request its identity token at job scope.
The issuer must verify the actual run, operation, exact admitted grant,
Staff receipt and requested plan digest before releasing provider or
database credentials. Application checks after credential retrieval are
additional safeguards. Provision a short-lived create credential only for
one exact Runner A run. A Runner B record has separate read-only provider
credentials, plus the scoped database connection that can reconcile. No
write credentials belong in its record. Verify provider-side scopes and
lifetimes, and remove the exact run's path, JWT role and policy when done.

The intended issuer is an attended, trusted workstation. It checks the
pending GitHub run and the saved plan, asks Staff Keycloak for the
native YubiKey approval, and inserts the approved row using the
insert-only database login. An authorized OpenBao operator then
installs the exact run's role and publishes its custody record with
KV check-and-set zero. Use provider credentials that expire or can be
revoked at the provider. Removing an OpenBao record does not invalidate
credentials a runner already received.

The custody record pins the run and runtime commit, the operation and
expiry, the original Staff proof bytes, and the private plan receipt.
For create, it also names the exact presigned R2 object. The saved-plan
source can remain an ancestor of the runtime commit when main moves.
The writer reconstructs that exact source and checks the approved backend
and configuration digests. PostgreSQL checks the Staff deadline again
at reservation. The authenticated dynamic GitHub writer returns a
matching Linode create response only after Postgres confirms the exact
provider receipt. It permits GET of that one recorded instance and
checks its ID, label, region and size. The static rehearsal and
service.py keep the deliberate one-time reply drop. A hard process loss before exit
recording holds the job for reconciliation. A new run cannot repeat
its create. Runner B finishes only after the provider result and the
isolated OpenTofu state agree.

`admission.sql` installs or upgrades the private schema for Staff canaries.
Each admitted job owns one globally unique box slot. A reviewed deployment
must provide the grant, account, box slot,
plan digest, quote, cost ceiling, effect ID, state lineage and time window.
The two runner logins and separate writer login must be dedicated to this
pilot. Give runners execute access to `claim` and give the writer execute
access to `reserve_create`, `record_provider_receipt`, `record_create_exit`,
`can_reconcile` and `finish`. Keep all three off the admission
table. Only the writer has provider write access.

1. A runner claims its turn using its database identity. The writer obtains
   that runner identity from the authenticated transport.
2. The writer checks the Staff grant, exact plan bytes, quote and backend.
   It matches the retained Staff approval digest, cost cap and expiry
   against the admitted row. It commits `reserve_create` and receives an affirmative result before
   it can submit one provider create. An uncertain database or provider
   response keeps the permit spent. A new runner cannot spend it again.
   The relay commits the returned Linode ID in Postgres against the original
   grant, effect and generation before acknowledging the create or
   dropping the rehearsal reply. After OpenTofu
   exits and the relay has drained, the writer records that
   generation's exit. Lease expiry alone cannot permit a takeover while
   the old apply is active. An interrupted writer or unconfirmed exit
   requires operator reconciliation before any further actions.
3. The replacement looks up the original effect. The writer verifies the
   Linode ID and OpenTofu state against the admitted lineage, then records
   completion under the current claim. Recovery can continue after the
   create approval expires. Further provider writes need separate approval.

Apply an upgrade with the writer stopped. The migration refuses an existing
unresolved create and preserves completed rows and existing function grants.
The database owner grants the new `record_provider_receipt(uuid,name,bigint,uuid,bigint)`
function only to the approved writer login. For a separately reviewed state repair,
the owner can export `json_build_object('effect', effect_id, 'provider_id', provider_receipt_id)`
from the exact admitted grant with a recorded provider ID. Keep that export private.
The GitHub writer still needs verified workload identity and a way to recover an
apply whose process exit was never recorded. This schema keeps that slot held.

Grant the admitter `INSERT` only on the input columns in `admit.py`'s `INSERT`.
Revoke any existing table-wide `INSERT` grant when switching to column grants.
The insert trigger also rejects initial claim, intent, and receipt fields from
legacy admitters that still have table-wide `INSERT` during upgrade.

Run `test-admission.sql` only in a disposable PostgreSQL database after
`admission.sql`. It uses synthetic logins and grant data. Production
transport, credentials, deployment and provider calls are separate work.

`test-integration.py` uses that same disposable Unix-socket database and
the fixture roles. It requires `PGHOST` under a temporary
`arcforge-canary-db.*` directory, `PGDATABASE=postgres`, and
`PSQL_FIXTURE` pointing to the local psql binary. Run it as root in
disposable Linux so the two runner subprocesses can use distinct UIDs.
It exercises the assembled bridge, writer and database permit with a
substitute apply executable and synthetic provider readback.

`writer.py` is the saved-plan entry point for the service. Give it only a
trusted approval and private, initialized execution directory. Build the
saved plan there with the dedicated backend from the state PR. Use the
approved HTTPS state endpoint and a private environment. Copy the reviewed
`tofu/customers/runner-canary-credentials.tfoverride` into that checkout as
`runner-canary-credentials_override.tf` before initializing or saving the
plan. It makes the Linode and Tailscale inputs ephemeral for the pilot.
Supply them through `TF_VAR_` environment variables to each command and
verify the saved plan omits their values. Keep the customer checkout used
by ordinary builds on its existing configuration. Pass the runner
identity from the authenticated transport, never from the request payload.

Also copy `tofu/modules/gateway-edge/runner-canary-r2.tfoverride` to
`runner-canary-r2_override.tf` in that private checkout's gateway-edge
module. The disposable box runs no backup jobs and creates no protected
backup bucket. Its separately provisioned encrypted state bucket remains
required. Keep this override with the private checkout through cleanup.

Only the pilot override adds the Standard box to the private planning
inventory. It leaves the customer files and shared support group unchanged.
Set `TF_VAR_runner_canary_access` to
`{"account":"cggeyr","slot":"bgav8q","grant":"a12170db-2a1a-414b-8b88-96a48d72b2c1"}`.
Pass the same request UUID to `plan_guard.py --grant`. This identifies
the Staff request. Spend and execution still require separate approval.
Use workspace `box-bgav8q`. Stop if the account or box already exists,
including a removed slot. Never add a duplicate customer file.
Run `node scripts/runner-canary/test-inventory.mjs` with OpenTofu on PATH
for the local inventory and refusal checks.

The canary creates a
24-hour Cloudflare Access token used only by the box's SSH policy. The
existing support group is read by ID. Keep the canary token secret in the
encrypted per-box state and use the independent writer's public SSH key
for the host. Include the token in the same scoped cleanup plan.

Before opening Staff approval, run `plan_guard.py` with a new plan output
path and the independently reviewed account, slot, Linode label, region,
size, public SSH key, state endpoint and exact support addresses. The
trusted planning operator runs it with read-only credentials in a private
reviewed checkout inaccessible to either runner. Use the same approved
environment inputs throughout the run. The planner checks the initialized
empty state, backend, selected inventory and SSH roster before and after
planning. It refuses variable files or existing managed resources.
Its receipt includes the exact managed addresses, Linode label, region
and size, state lineage, and the plan, resource-change, backend and
configuration digests. Transfer the receipt from the trusted planner
into root custody as `plan-receipt.json` alongside the approval manifest.
The Staff verifier matches those terms before requesting approval. Keep
the original plan and raw JSON private. The checker
requires a create-only footprint inside the selected box module and
refuses retained provider inputs, moves, imports and reported drift.
The writer checks the backend and plan digest before it asks Postgres for
the permit. It only submits the checked saved plan. A refused permit
holds the job, and any uncertain apply result needs readback before a
receipt can be recorded.

Use `runner-canary.sysusers.conf` on the named Linux writer to prepare
three distinct accounts with one private socket group. Assign no login
key to the writer service. The `runner-canary.sshd.conf` match block limits
each runner account to its own root-custodied Ed25519 key and the fixed
`bridge.py` command. Install the public halves in the named authorized
keys directory and keep the private halves on their respective runners.
Verify the full active SSH configuration for both pilot logins and an
ordinary administrative login before reloading SSH. The bridge sends one bounded request on the writer's private
Unix socket. The socket identifies the caller by operating-system UID and
maps it to the enrolled database runner name. Requests contain the claim
generation and an optional operation name (`create` or `reconcile`).
The service and its configuration own the socket path,
UID mapping, plan and credentials. Use a runtime directory writable only
by the writer and a socket group containing just the two login accounts.

For reconciliation, supply separately scoped read credentials for Linode,
Cloudflare, Tailscale and the isolated R2 bucket. Keep the Cloudflare, R2
and Tailscale values in `tofu-read-environment.json` and the Linode value
in `linode-read-token`.
Verify their provider-side policies in the Deploy. The writer reads the
provider and state, then checks that a fresh OpenTofu plan has no changes.
The approved configuration must still match and every approved managed
address must appear exactly once in the isolated state.
It plans without writing an R2 lock and checks that state is identical
before and after that plan. Keep separately approved state writes out of
this readback window. It holds when no box is visible, multiple records
are visible, state and provider disagree, or the plan would make a
change. An absent state entry needs the separately reviewed adoption
step. Linode provider 4.7.0 can omit `firewall_id` on import. Verify
the actual attached firewall before any separately reviewed state
correction. A matching Linode ID alone cannot clear the hold.

`prepare-state-repair.py` can prepare that correction after an approved
import. Give it the private state export, original plan JSON, independent
Linode lookup, Linode's attached-firewall result for that exact ID, and
the writer's drop receipt. Pin the slot, effect ID, lineage, current serial
and original resource-change digest. It creates a private candidate and
prints its digest and changed field names. It makes no provider or state
API calls. Review the candidate against a fresh state pull before any
approved push. Keep OpenTofu locking and lineage checks in force, and
require an unchanged plan before marking completion.

During the service.py rehearsal, the service binds a short-lived loopback
relay and directs the Linode provider to it. The relay checks the writer's
pilot credential, permits only the matching firewall and one matching
instance create, and uses Linode's fixed HTTPS API upstream. It records
the successful provider ID before closing the downstream connection
without sending the create response. Replay is refused even when the
upstream outcome is uncertain. Completion requires the saved reply-drop
receipt to match the independently observed provider ID. The local relay
tests use synthetic requests. Verify the pinned plugin and full canary
plan against the relay before any production use.

The supplied systemd unit starts `service.py` as a dedicated writer
account. Install the reviewed Python files under
`/opt/arcforge/runner-canary`. Keep the initialized workspace and approved
saved plan under `/var/lib/arcforge-runner-canary`. Supply the approval,
retained Staff proof, OpenTofu inputs, writer database connection, and provider read credential
through the named systemd credentials. The service derives the workspace
from the approved slot and keeps the database environment separate from
the OpenTofu environment.

Run `runner_client.py create` on Runner A and `runner_client.py reconcile`
on Runner B. Each receives its own private `--config` with the approved
grant, writer host, pinned SSH host key file, SSH identity and PostgreSQL
service and password file paths. Postgres permits only A to claim the
first create and only B to claim after the writer records the create exit
and A's lease expires. A separate invocation can check a waiting claim.
For an unknown result, inspect the private receipt and claim state before
choosing the next action.

Keep the unit stopped until the pilot deployment provisions the distinct
writer and runner users, restricts SSH to the bridge, verifies the
installed gateway exclusion, and admits the exact plan. The unit does
not create accounts, credentials, the state bucket or a grant.

## Production admission

This route applies to one disposable Standard box for one dedicated
internal account and its verified Owner. Ordinary production work continues
through the gateway. Keep both runner identities separate from the writer,
and keep the writer's plan, provider credentials and isolated state off
their hosts.

1. Name the independent writer host and source commit in a private Deploy
   record. Verify the reviewed source is installed, the old gateway refuses
   this grant through both entry points, and no older gateway write for the
   slot is in flight. Remove the grant from gateway timer inventory.
2. Save the reviewed Staff grant and the exact one-box plan. Record the
   account, grant, slot, effect ID, plan digests, allowed provider changes,
   quote, cap, state scope and expiry. Include the deliberate reply drop
   only for the static or service rehearsal.
3. Use the existing attended hardware approval to bind that exact plan
   and cost to the named writer. A separate authorized operator verifies
   the approval before populating the admission row for that slot. The same
   verifier supplies the retained `staff-approval.json` through the writer's
   systemd credentials. Record the SHA-256 of its exact bytes in the row
   along with the approved cap and expiry in whole Unix seconds. The proof
   contains no token or login link. The writer checks the local hostname
   and the matching scope fields before serving. The deployed verifier
   must establish the proof's origin through the native Staff approval.
   The writer
   and runner roles cannot create or edit that row. Source merge, access
   to the Deploy record and Staff intake do not approve an apply.
4. On an uncertain reply, hold the create permit. Use verified discovery
   and the original provider ID for recovery. Any state push or teardown
   must follow its reviewed scope and recorded approval. Require matching
   provider and state evidence and a fresh plan with no changes before
   completion. Close the writer's access after verified cleanup.

### Native approval on the independent writer

Install `staff_approval.py` and the reviewed
`ansible/roles/gateway-runner/files/platform-reef-native-approval` helper
in the writer's root-owned program directory. The verifier uses the same
native direct callback and control-group unwrap as Reef. Reef keeps its
existing client, role and request path. The canary needs a separately
reviewed `openbao-runner-canary` Staff client, `oidc-runner-canary` mount and
`runner-canary-approver` role, with a single pinned Staff entity and fresh
passkey authentication. Keep the approver token limited to authorization
and self-revoke. The production Staff variables select the dedicated client for an attended apply.
The role name stays fixed. Its only policy is the scoped APPROVER_POLICY
from first_install.py. Use the reviewed configuration in `openbao/oidc-role.json`, replacing
`UNCONFIGURED` with the approved Staff subject only in private setup.
Qualify the voter with OpenBao 2.7.4's single-use unwrap behavior before
enrolling the writer.

Bind the short-lived writer requester to create and controlled read at
`runner-canary/data/jobs/<exact grant UUID>/*`, metadata deletion at the
matching prefix, and control-group request inspection. Give it no
approval, general secrets, or provider rights. The control group needs
one member of the pilot-only Staff group and forbids self-approval. The
policy template in `openbao/requester.hcl.tmpl` takes only the exact grant
UUID. Confirm the resulting policy and group membership before issuing
the requester. The proof test uses a disposable OpenBao with no live
network, credentials or Staff accounts.
The root-only settings file supplies the pinned entity and OpenBao voter.
The requester token stays in the root-only runtime file. No token enters
the receipt or the runner service environment.

With the exact saved plan available, the authorized operator runs the
verifier in an attended private terminal and checks the proposed terms.
It opens a fresh private Staff link and retains one approval only after
the native one-use response matches the waiting request. After verifying
the installed gateway exclusion for the same private Deploy record, the
authorized operator runs `admit.py` in the private attended terminal.
Give its separate `canary_admitter` Postgres login schema usage and
`INSERT` on the admission table. It needs no update, delete, claim or
provider permission. The root-only `admitter-pg-service` and
`admitter-pg-pass` files own that connection and stay outside the
writer unit. The approval settings also provide the existing pilot
writer's database login name. The command binds the retained proof,
checks the saved plan again and commits at most one row before expiry.
A prior proof,
changed plan or failed request holds the operation for reconciliation.
This draft supplies the writer-side verifier. Its Staff client, policy,
requester enrollment and installed browser flow still need review and
qualification before production.

## Attended GitHub admission (held)

Keep the release list empty until live qualification. The staged Linux workstation program
`hosted_admission.py` handles only the primary create. It does not start
a recovery job, approve the GitHub environment or mint provider keys.
The old local workstation prototype is superseded. Replan any receipt
without the grant field. Never add that field to an existing receipt.

Before activation the owner must qualify the separate Staff OIDC client,
native approval group and requester policy, writer federation, the Deploy
and old-writer exclusion in Production admission. Install the reviewed
modules and native approval helper in root-owned read-only locations.
Use isolated Python with the modules on its trusted installation path.
Use a dedicated operator login for /usr/bin/gh and private GitHub access.
Keep root-owned mode 0600 inputs in the existing CONFIG directory and
requester token in REQUESTER. The native file reader limits each to 4096
bytes. Keep ephemeral files on private memory-backed storage. Preserve
the non-secret receipts separately. Require the exact saved plan, checkout
at CONFIG/platform, approval.json and plan-receipt.json. In addition to
the existing Staff and database settings, bind runtime_sha, deploy,
plan_sha256, quote and cap in US cents and jobs_host to the approved
private record. Refresh only the deadline after dispatch.

For PlanetScale branch-qualified logins, pin the verified 12-character
branch suffix as `jobs_branch` alongside `jobs_host` in the private settings.
Use the full provider login (`pscale_api_<role>.<branch>`) in each custody
connection and the admitter's private libpq files. Use the PostgreSQL
`session_user` without the routing suffix for the reviewed runner roles,
`db_writer` and grants. Verify each login over TLS against the pilot database
and check the role and permissions before admission. Never infer the branch
from the host or reuse a different branch's credential.

An independently authorized OpenBao owner uses the existing JWT mount
and github_plan_role.configurations for the exact run, SHA, github and
create. Install its read policy and writer-create-RUN role. Give the
separate verifier and publisher only their respective policies from
github_custody.policies(RUN). Never grant role or policy administration
to either. Require KV v2 CAS, automatic deletion within ten minutes on
the two exact keys, fresh metadata and no inherited grants. Never change
shared mount defaults to achieve this. No token or role goes in GitHub
secrets. The production owner route for this installation is still pending.

Stage inspector-RUN and publisher-RUN plus one PART-RUN.json per bundle field in CONFIG.
Use a separate short-lived inspector with read access only to the exact
auth/jwt-runner-canary-github/role/writer-create-RUN and the three
sys/policies/acl/ entries named runner-canary-writer-create-RUN,
runner-canary-verifier-RUN and runner-canary-publisher-RUN. Never
give it KV access. Verify effective token grants and automatic deletion
independently. The inspector checks only the role and policy metadata.
Different token strings alone cannot establish separate identities.
The workstation checks the installed role and policy contents before
Staff approval, before database admission and immediately before custody
publication. Keep the installation fixed across this window. These reads
cannot prevent an administrator changing a role after the check.
On a refusal after database admission, reconcile the existing row and
the job before any further action. Never redispatch as a retry.
Use provider-qualified separate temporary R2 sessions including session
tokens, a presigned GET for the exact plan, separately revocable scoped
read and write credentials and limited PlanetScale logins. Check actual
provider scope and expiry independently. KV deletion cannot revoke them.
The admission login has INSERT only. The separate verifier checks the
actual native receipt and Deploy independently and writes only the
displayed digest record to github-admissions/RUN via KV v2 CAS zero.
Confirm verification before the Staff deadline. The publisher checks
that first version, validates the bundle, inserts the row, checks the
waiting job again and creates the first custody version. A KV read is
repeatable within its lifetime. The database permit enforces one create.

On any uncertain result leave GitHub pending. The authorized owner must
compare the exact grant, slot, effect and proof digest against Postgres,
the GitHub run status, OpenBao audit events and both KV versions. A
retained file alone never proves admission. Do not reinsert, redispatch,
overwrite, delete a reservation or repeat create. Hold mismatches for
independent recovery. Even on success revoke vendor credentials, retire
the exact role and policies, destroy both private KV versions and check
the cleanup receipt at job end. Record no credentials in the diary.

### Held owner adapter

`pilot_owner.py` cannot obtain owner access or run from a production command.
Never replay the first grant. Keep the writer off until live qualification.

1. Verify the installed source, private Deploy, approved digest, five voters,
   active node, exclusive lock, backup and independent audit. Use a durable
   private journal for the pilot. Never replace reservations. Separately
   attest prior issuance, including batch grants, both pilot policy assignments,
   inherited access, other operators and the inventory digest. A digest alone
   cannot authenticate the evidence.
2. Require clean Staff readback. Under a separate approval, `bind_staff`
   creates the dedicated mount, entity, alias, internal group and role for
   one subject. Keep the client secret private. Bind the returned entity in
   the approval settings. Require a KV v2 store enforcing CAS and ten-minute
   deletion. Only the approved `new_store` branch creates a missing store.
   Never change existing defaults. Precreating metadata turns the first
   create into an update. Stop and inspect partial setup, including any
   live role. Keep the existing two ACLs.
3. For this one protected dispatch, `issue` requires a fresh approved owner
   window of at most five minutes. Check the private plan, source, issuer
   qualification, exact Deploy and waiting job. In addition to the three
   job policies it sets up a metadata reader and a retirement rule. Stage
   nonrenewable requester, inspector, verifier and publisher tokens through
   separate private channels. Hold recipients for owner revocation and
   independent readback. Quarantine partial delivery. Never repeat issuance.
4. Run `supervise` in an independent process with only the eight-minute
   cleanup token. Require its acknowledgement before setup continues.
   The timer must survive issuer loss. Check for a stranded cleanup policy
   or credential on any handoff failure. Supply only a bounded local read
   of independently verified evidence. Reconcile the audit, job, database
   and provider revocation before attesting both metadata digests and the
   store UUID. Missing evidence preserves data. The two deletes are separate
   operations. Stop on uncertainty and inspect both. Verify all removals,
   wait for session expiry and confirm denial separately. The timer cannot
   revoke provider credentials. No live transport or new recovery is supplied.

Run `python3 -I -B scripts/runner-canary/test-pilot-owner.py /path/to/verified/bao`
with only loopback networking and verified stock OpenBao 2.7.4. Discovery,
GitHub, custody and expiry time are simulated. Live qualification is separate.

### One-time delegation for repeated jobs (held)

The earlier owner window is a single-run option. Do not combine it with
job_delegation.py. The delegated route is off. It cannot grant itself owner
access. Keep DELEGATION_SHA256 and ISSUER_QUALIFICATION unset and RELEASES
empty until an independent live qualification. Never replay the first grant.

**Once.** Require separate approval for this exact scope. Use the owner
adapter's private Deploy, lock, source proof, cluster, backup, issuance and
identity inventory, audit, independent rollback custody and time checks.
Check the dedicated Staff client, subject, group and two existing ACLs.
Use bind_staff only for an absent binding under its own reviewed scope.
Authorize the requester store separately if missing. Inspect existing
objects before any action. Reconcile partial work without retrying.

Install requires fresh names for six JWT mounts and their job roles,
five ACLs and a separate runner-canary-delegated KV v2 mount. No shared
default changes. The GitHub mount trusts GitHub discovery. Pin five
independently held RSA 3072-bit public keys for requester, verifier, publisher,
inspector and cleanup. Require separate authenticated signers with
non-exportable keys, no general signing interface and no access to each
other's keys. The existing requester can request approval for the fixed
pilot only. It cannot approve. Never deliver it to GitHub. Inspect the
mounts, config, ACLs, roles, accessors, store UUIDs, effective grants and
audit before releasing the owner. Revoke and prove denial, then verify all
services independently. An interrupted install might leave active roles.
Keep signers and the GitHub job disabled. Independent owner cleanup must
isolate those roles and reconcile the exact reservation before proceeding.

**Each job.** Keep the private plan, quote, cap, release check, protected
GitHub environment, Staff hardware approval and separate database gate.
Only GitHub create on main, first attempt, is covered. The signed run,
source and workflow revision select one custody key. Never use two
creates for one grant. A second qualification run must have no external
effects. A service signer can issue for other pilot runs within its lane.
It must independently verify the same signed approval, observe the exact
pending dispatch, reserve each run once and enforce the 15-second claim
and 45-second staging deadlines. Stock OpenBao validates signatures,
claims and expiry. It cannot enforce the private approval or detect a
replayed signed assertion. Exchange immediately in the isolated service
and never export assertions. Audit all exchanges.

Pin only the digest of the private installation record in reviewed source.
It binds cluster, entity, subject, delegated store, public keys, approval,
accessors, inspection proof and issuer qualification. Use stage with the
digest of the actual proposal, window and installation. Only acknowledge
arm from a running independent supervise timer. Inspect and compare the
proof before staging other sessions. Quarantine every grant until the
durable staged-RUN receipt is verified. A partial grant can still work
until it expires. On failure keep GitHub pending and reconcile. Never
redispatch. Keep the public keys in compact delegation-keys.json and the rest in delegation.json. Verify the combined digest. Deliver both files, staged-RUN.json and each private
session only to the configured consumer. The inspector must read the
same reviewed configuration before Staff, SQL and publication. The
independent verifier writes the signed-off result to the first delegated
path. The publisher reads that version and creates only the second.
Both writes require CAS zero. Provider scope, expiry, plan and revocation
proofs remain mandatory. No admin, gateway or new permission per job.

**Expiry.** Allow a 290 to 300 second approval. Requester, inspector,
verifier and publisher grants last 120 seconds. The writer gets a 60-second
read token. Even a new login cannot read a version after 90 seconds.
The independent 480-second cleanup grant has only metadata read and
delete rights for that pair. Verify provider revocation, job closure,
both matching versions, deadlines, durable journal and audit before
destroying either. Soft expiry alone leaves recoverable data. Hold
mismatches and interrupted deletes for reconciliation.

Run test-job-delegation.py with a verified OpenBao 2.7.4 binary as the
first argument and --expiry in an isolated network with loopback only.
It uses PyJWT and cryptography, temporary signing keys and fake identities.
It revokes the test admin before the first job. The clock for destruction
is simulated. The expiry case waits 93 real seconds without cleanup.
Live signers, authenticated service transport, hardware approval, provider
access and a separate installation rollback procedure still require
qualification. A passing fixture does not authorize production.

### Two protected access checks without a box

Keep the writer disabled until the independent issuer, signing services,
cleanup host, Staff proof and operator are qualified. The verify operation
uses the protected writer job, its exact GitHub identity, existing approval
gates and the same run-specific create **storage lane**. It never runs
OpenTofu, claims a slot or calls an admission or provider write function.
Do not treat the access check as evidence that a paid create succeeded.

1. Prepare two different short-lived PlanetScale logins. Neither may have
   schema access. Have an independent owner verify grants, branch, host,
   expiry and revocation. Pin the SHA-256 of each full ASCII login including
   the branch suffix, in order, in VERIFY_LOGINS. Keep logins private. Only
   one verify release for GitHub, the approved pilot, saved plan digest,
   Deploy and time window can be present. Never mix it with box releases.
   Review the source, issuer and installed delegation digests first.
2. The trusted operator dispatches verify with the approved probe_end in UTC epoch seconds, matching probe_sha256
   and binds the response to that exact request. The private approval window must have that same end. Check the pending job.
   Stage the same independent services. The service JWT operation identifies
   the installed create lane. Require purpose verify and the approved digest
   separately at every signer. Do not accept a create request for this job.
   No new grant, installer or permission change between the two jobs.
3. Require a fresh native Staff approval for the exact read-only check,
   probe digest, plan, run and commit. A verifier must independently validate
   it, then create the first admission version. The publisher checks the
   matching receipt before writing one verification record with CAS zero.
   Publish only the fields accepted by verify_job.py. Use a new private
   random 32-byte challenge encoded as lowercase hex, the SHA-256 of the
   exact Staff proof bytes, a presigned GET for the one saved plan and the
   dedicated probe login. Never send write credentials. Privately record
   the expected response digest. Require the normal GitHub approval.
4. Verify the run URL, job identity and response against those independent
   records. Check OpenBao, R2 and database audit for direct access, no
   gateway and no other credential use. Revoke the login, wait for expiry
   of the GET and prove denial. Check both version removals and session
   expiry. Retain the private retirement receipt before allowing the second
   probe. A single pilot journal reserves each probe at most once. On any
   uncertainty reconcile without another dispatch. Do not use a new
   journal to repeat a check.
5. Confirm distinct consecutive runs, credentials, challenges and Staff
   receipts with unchanged deployment, issuer, source, roles and key
   holders. Check uninterrupted audit coverage and no intervening admin
   action. Keep only run links and nonsecret outcomes outside the private
   record. The GitHub result alone cannot prove this.

The tests use local identities and simulated provider calls. The protected
operator, private signers and independently verified proof delivery remain
live qualification requirements. No release is included.

## First installation and release

The one-time owner adapter for first_install.py must be independently admitted.
It must attest separate short-lived identities, enforce an exclusive install
window, verify target and custody, reject inherited access, and durably reserve
a single use. Its reader must distinguish confirmed absence from a denial.
Never replay an uncertain attempt. The function only installs the two reviewed
pilot ACL texts. It cannot enroll the first owner or certify session cleanup.
The ordinary gateway service policy stays unchanged.

Keep ISSUER_QUALIFICATION unset until independent live qualification of the
per-run Staff issuer. Pin its receipt digest in a reviewed source change.
Before adding a tuple to writer_release.RELEASES, reviewers must verify the
private Deploy and SHA-256 of the independent issuer qualification receipt.
The tuple contains grant, plan SHA-256, operation, compute, Deploy number,
receipt SHA-256 and UTC start and end in epoch seconds. Require a separate
entry for each operation and provider. The one-hour maximum bounds the
reviewed dispatch window. This is a source review record, not cryptographic
verification of a live issuer. The protected environment, exact job identity,
Staff approval, per-run custody and database checks remain mandatory.

### One-shot service for the two pilot policies

The service runs on one independently admitted Linux installation host.
It opens no port and needs no gateway connection. Keep the unit uninstalled
until the deployment owner has verified the release, target, exclusive
maintenance window, global one-use record and two independently enrolled
short-lived sessions. The installer cannot create its own administrator,
issue tokens or verify emergency root removal. The inspector checks only
the policy texts. A separate authority must verify token cleanup.

The owner must place the reviewed files listed in install_service.release_digest
under /opt/runner-policy-install, owned by root and read-only to the unit.
The unit itself must also be reviewed and installed root-owned mode 0644.
Use the trusted deployment record to pin the digest of the ordered file
hashes, computed from the reviewed source outside the installation host.
Pin the current leader by node number (1 through 5) within the expected cluster.
The logical target stays prod-forge-openbao. No hostname input is accepted. A standby,
redirect, untrusted TLS chain or different cluster stops the attempt.
Do not follow a redirect or change the target to get past a refusal.

Systemd supplies a private plan, runner-pilot-installer and
runner-pilot-inspector from a protected ephemeral directory. The plan
contains only target, node, cluster, grant, deploy, start, end, writer, reader,
release and digests. The writer and reader are separate entity UUIDs.
Both must be issued within the same five-minute maximum window and have
absolute session limits inside it. Require the corresponding single policy,
independently verify its complete text and all role bindings before use,
and exclude inherited or unrelated privileges. The installer needs update
and the inspector read on the two exact policy paths. Both need self-lookup
and self-capability checks. Never send token values through workflow inputs.

The unit locks a single persistent state directory. It records a reservation
before the first mutation and uses create-only version checks on the server.
The lock is local. Keep all other installers excluded externally. A reserved
or verified record blocks replay even after reboot. Preserve the records.
On interruption independently reconcile both policy versions and session
expiry. Never retry to discover the outcome. A verified record proves
policy readback only. It does not release the GitHub workflow.

### One gateway enrollment for the two policy logins

Finish the reviewed five-voter upgrade to 2.7.4 before enrolling either role.
Both enrollment and installation check the active server version before
reserving a change. The create-only version `cas` must be the number zero
in both the policy and the request. A 2.7.3 string-valued rule must not be
reused. A refusal stops the attempt. Check the journal and policy versions
before any recovery. Do not relax the exact policy allowlist or retry a write.
The version check complements the deployment record for the checksum-pinned package.
It cannot establish package provenance, owner access or revocation.

The installed `platform-openbao` operation `runner-enroll` takes an exact
reviewed main commit and runs under the gateway OpenBao lock. It requires the direct human operator and the exact hardware approval
for this operation and commit. Forced machine commands and nested
machine requests are refused. It accepts
no stdin, SOPS material, root token, user-supplied role text or CLI identity.
It creates two named ACLs and two JWT role bindings. It is a delegated
configuration operation. It cannot create the initial owner or change
the authentication mount, Staff account list, gateway permissions or writer
release. Do not mistake either login for a root-token auditor.

The deployment owner must first independently approve the finite
runner-enrollment-owner session, the isolated jwt-runner-install mount
and its ES256 verification keys. Require an exclusive maintenance window,
fresh empty role names, no policy consumers or inherited privileges, and
evidence of independent control for both identities. Confirm the Staff
issuer and actual subjects, unique fresh JWT IDs and expiry against the
signed login records before sealing the plan. Allow for the full 120-second
session lifetime after the last possible login and require that deadline
within the approved window. Confirm an independent cutoff and cleanup route
before enrollment. Role bindings persist until removed by the owner. Never derive these from
an email, a Google login or an unverified token. The two identities are
the writer and readback identities. They are separate from code review.
No second human PR vote is requested by this operation.

Only the trusted deployment owner stages the protected, short-lived
plan and owner session in memory. The plan binds the source, service
release, Deploy, grant, active node, cluster, owner, time window, mount
configuration digest and the two signed login records. Each record contains
`subject`, `jti`, numeric `iat` and `exp` in epoch seconds and `address`
as a single verified Tailscale IPv4 address. Verify the signed records
before staging these fields. A 300-second Staff JWT can be issued before
the window. Wait until at most 170 seconds remain before opening the
five-minute window. Allow ten seconds for clock differences in addition
to the full session lifetime. Enrollment checks the full mount
configuration against the reviewed Staff pins. The authorized
owner must independently limit access to those four objects, verify
mount trust, prevent concurrent role edits and ensure that the temporary
files are removed even if the gateway disconnects. OpenBao JWT role
writes lack the ACL create-only check. The local lock does not exclude
other administrators. The token ID binding limits which login can be
exchanged, but does not make a JWT single-use. The reservation makes
the gateway operation single-use.

Preserve the reservation on interruption. Reconcile the four objects,
login expiry, any issued sessions and revocation independently. Never
replay a partial attempt. An enrollment receipt proves configuration
readback only. Subsequent installation runs directly with the two short
sessions. The writer needs separate per-run issuer qualification.

### Independent GitHub readback for a supervised first install

The protected plan workflow has a separate verification mode. Its only
OpenBao grant is read on the two pilot policy paths. It cannot replace a
local session in the two-Staff installer above. The supervised installer
must first check absence and exclude other consumers and competing writes.
This job checks only the result. It cannot prove root revocation.

Keep the repository variable `RUNNER_CANARY_POLICY_READBACK` off outside
the attended check. Use the protected `runner-canary-production` environment,
GitHub compute and the first manual attempt on reviewed main. Pass the
pilot grant, an empty plan digest and `verify_target` in the form
`DEPLOY-VOTER-SHA256`. Hash the lowercase cluster UUID without a newline.
Capture the request and exact run ID from a single trusted dispatch.
Check the main SHA, pending environment and reviewer team, and that
`verify-policies` is the only eligible job before authorizing any login.
GitHub's workflow identity alone does not prove the dispatch inputs.

The authorized owner must bind only that run and SHA using
`github_inspector.configuration` on the existing GitHub JWT mount.
It returns the name for both role and policy, the role and the ACL text.
Exclude inherited access. Never mix this run with plan or writer grants.
Approve the environment only after confirming the two writes. Check the
receipt against the trusted dispatch and reviewed policy hashes. Remove
the per-run role and policy, turn off the variable and allow issued batch
tokens to expire (at most 60 seconds after the final login). A failure or
missing receipt needs independent reconciliation. Do not replay writes.

### Supervised first grant for the pilot

The separate `runner-first` operation uses the existing emergency ceremony
on the main cluster once. Keep ordinary gateway permissions unchanged.
Only the direct human operator can use it. It requires current installed
main, the OpenBao lock and a hardware approval for both the exact source
and the SHA-256 of the canonical private plan. The delegated two-Staff
operation remains separate. Never run both for the same installation.

Before approval, an independent operator must check the actual dispatch
and inventory evidence. A hash alone does not establish either fact.
Check all of the following before opening the recovery kit.

* Verify all five voters and a new backup on leader 1. Check clock sync
  and confirm the cluster UUID independently. Stop if leadership changes.
* Confirm an exclusive maintenance window. Bind the reviewed inventory
  scope, issuance history and exclusion of other administrators and
  reconcilers through cleanup. Include evidence covering outstanding batch
  tokens, which the live token list cannot enumerate. If their scope or
  maximum lifetime cannot be established, stop. Do not treat an empty
  source search as proof of the live state.
  For this pilot, first_install.py pins a fresh, public 192-bit random
  suffix and its creation time. All five policy names include it. Three
  temporary names also include the protected run ID. Older tokens for
  the old names get no rights from these policies. Check for issuance
  against the new scope from SCOPE_CREATED_UTC, **before** publication,
  through the exclusive window and cleanup. Include evidence for any
  issuer that can assign arbitrary names. Stop on gaps in that evidence,
  unaccounted batch issuance or prior use of the scope. Never reuse it
  for another setup. Keep the live role, wildcard, alias, identity,
  policy, token and competing-writer checks. Do not add legacy aliases.
* The first owner session checks live metadata before any grant. It reads
  auth mounts, certificate and JWT roles, token roles, token accessors,
  identity groups, entities and aliases. It rejects unrecognized mounts,
  conflicting references, an existing inspector identity for the run,
  missing reads and additional root sessions. The local receipt contains
  counts only. A failed check consumes the attempt and requires verifying
  revocation even when no grant was created.
* Keep the protected GitHub verification job waiting. Check its immutable
  dispatch, environment and identity as described above. Do not approve
  any other job. Use an independent read of the Staff signing keys, signed
  subject, group, client, audience, JWT ID, issuance, expiry and workstation
  address. Keep the exact signed JWT ID, including Keycloak's optional
  six-character context and colon. Only the collision check compares
  UUID suffixes. Never strip the prefix from the plan or role binding.
  No bearer token or email address belongs in the plan.
* Bind the source, service release digest, Deploy, pilot grant, cluster,
  node 1, window, run, Staff login fields and digests of both evidence
  records. Use canonical sorted compact JSON. The workstation must
  independently validate this packet before the hardware ceremony.
  The gateway checks its exact digest and limits but cannot authenticate
  external evidence by hash. A release needs separate workstation proof.

The approval name is `2059 openbao-runner-first SOURCE PLAN_SHA256`.
Use the direct human SSH terminal for `platform-openbao runner-first-approval`
with the exact source and digest. This starts a single approval without
key entries. The installed helper checks the job PID, start time, Staff
origin and foreground operator before showing the private link. Keep
that terminal open. Use a separate non-PTY session for the input pipe.
Never deliver a recovery share through a PTY or the approval session.
The supervised gateway receives only the approved plan line followed by
the existing ceremony input through a private pipe. The plan contains no
policies, commands, bearer credentials, paths or destination overrides.
The root-only journal under `/var/lib/platform-openbao/runner-first`
reserves the attempt before recovery. Never repeat a partial run. A
connection loss after issuance can still leave an unknown non-expiring
root token. This needs the explicit supervised exception and an independent
audit observer. Never start without an available reconciliation owner.

The parent checks the two final names are absent, arms an independent
one-shot retirement unit and sets up the per-run permissions. The Staff
login can create only the two exact reviewed policies at version zero.
The separate GitHub job reads those policies only. Confirm root
self-revocation and the subsequent denied self-lookup against the same
masked identity in the independent main cluster audit **before** using
the workstation permission. Confirm the direct Staff session has no
inherited rights. Use the signed workstation login for the two create-only
writes and revoke it immediately. Confirm that session closed separately.
Verify the protected job and compare the signed-off dispatch with the
receipt. This is not a release of the provider writer.

The independent cleanup unit receives an in-memory, nonrenewable batch
credential lasting seven minutes. It can inspect and remove only this
installation's temporary ACLs, JWT roles and dedicated Staff mount. It
has no rights on the two final policies, secret data or shared auth mount
configuration. It starts removal ten seconds after the window and removes
its own policy last. Keep the gateway session open after self-revocation.
Start independent revocation verification immediately while the dispatcher
waits for the matching six removals. Require the private retirement receipt and reconcile
the audit independently. Check `cleanup-uncertain` or `reconcile` on any
failure. Check the exact affected names even when no receipt exists. An
interrupted handoff can leave an unused cleanup ACL. An expired credential
cannot remove an object. Preserve changed or uncertain objects and the
journal for a separate reviewed repair. Do not delete the reservation.

### Direct control of the pilot read permission (held)

Use the dedicated Staff passkey client and approved subject. Only stop uses the workstation
address. Confirm actual hardware sign-in independently. Stop deletes just
the GitHub read policy. Restore can create only that literal policy at
version zero. Each role has two uses and at most 60 seconds. No production
command, credential, emergency action or general administration is included.

Require a reviewed deployment and exclusive lock. Authenticate the entire
installation, entity, workstation, accessors, store and source. Rule out
existing grants on these names. Independently cover both new roles and
both policies before calling install. A seven-role cutoff is insufficient.
Separately require an operator able to identify and revoke the exact temporary
admin even on loss of its first reply. Never replay a partial setup.

Call attended with a private display, authenticated event digest and a
durable journal reserved exclusively for that event under a global lock.
The independent attest function must verify deployment, identity, action,
installation, audit and current evidence each time. Reconcile uncertain
results and missed sign-outs before continuing.

Removing the policy cannot stop new sign-ins. Independently pause GitHub,
issuance and signers. Before restore, require proof of continuous isolation
for at least 490 seconds plus expiry of all assertions, sessions and provider
credentials. Restoring early can revive existing access. OpenBao enforces
the literal permissions. Require an independently held restore host with a separate fixed /32. Only that host can use restore tokens. It must refuse login and token use until isolation and expiry are independently verified. It must have no shell or proxy for the Staff operator. Never use the gateway for this. Test denial from the workstation and any other host before activation.
Keep the writer disabled without independent isolation.

Run test-writer-control.py like test-job-delegation.py in an isolated network.
This test uses fake discovery and login responses, disposable service tokens
and a simulated pause. It waits for an old GitHub token to expire. It does
not prove hardware, live IP checks, independent rollback or key custody.

### Held pilot removal adapter

The protected workflow routes remove to removal_job.py on GitHub only.
Leave releases, issuer, delegation, observation and database pins empty
until independently qualified. For a separate removal release pin the
canonical digest of the verified retired creation observation, including
the first run, exact provider ID, state, original source and admission.
The publisher must use the existing one-run record with plan_pointer,
plan_env, read_env and write_env. The verifier binds the whole private
bundle to the separate Staff decision. Never pass credentials as inputs.
The runner checks the exact R2 plan, the live provider and state before
and after reservation, then requires advanced empty state and independent
empty lookups by ID and label. A timeout or missing result requires
read-only reconciliation. Never repeat the write. Do not create a pilot until the
separate removal route has been qualified. A read or reconciliation does
not count as the second write.

The private issuer in hosted_removal.py checks the first run, its Staff
request, the cleanup journal, installed delegation and exact saved plan.
One GitHub dispatch requires a dedicated removal release. The new request
binds a different run and needs a fresh Staff decision. Verify the independent
signer, admission database permissions and first-job retirement before
issuing anything. Never reuse a provider credential. The reviewed database
pin covers the host, branch and admitted writer role only.

Use admit_once only from the isolated admitter. The separate verifier must
attest the exact publication terms before publish. The hosted runner checks
the bundle again on receipt and before using the one-time SQL reservation.
An interrupted dispatch, admission, publication or write must be reconciled
before any further action. Preserve the immutable receipts and verify that
the provider, state and cleanup evidence agree. No live service, protected
workflow, database migration, owner access or grants are enabled here.

### Disabled writer engine

The independent host owns the dispatch journal. Keep one journal for the
pilot across releases. A create and its separately approved removal each
reserve an intent before their single GitHub POST. A missing reply leaves
that reservation in place. Investigate the original run and provider state
before any further action. Never delete or replace the journal to resume.

Each Google worker must run under its assigned account. The inspector
checks the installed policy. The requester obtains native Staff approval
before the verifier records admission. The publisher compares that first
version before writing the private bundle. Cleanup starts first and stays
active through expiry and independent provider retirement. The existing
45 second staging window includes Staff approval. An expired approval
stops the run. It does not permit a retry.

Keep the dispatch authority on the independent host, separate from the
attempt journal. Use a single provisioned database for all writers covered
by one control plan. Distinct configured targets can proceed concurrently.
A restore excludes every target. A timeout or process exit never releases
the reservation. The independent observer must sign retirement after the
executor has stopped. Do not copy a database to another active authority.

The service boundary still needs authenticated transport, independent
observation, provider issuance and retirement, and workflow deployment.
No module here is a release or a substitute for native approvals. Record
each GitHub run link only after provider and state readback, sign-out,
credential retirement and independent audit. Confirm that the same pilot
instance is gone after removal.

### Setup evidence for #2059

These helpers are disabled. Keep them out of the worker images and the permanent
server payload. They confer no approval, network access or account rights.

* Use owner_inventory only behind a separately authorized metadata reader.
  Preserve the existing Staff identity and both original policies. An absent
  binding or store requires separate scope.
* Have the independent witness record the before state, acknowledgement,
  readback and audit reference for each change while holding the same fence.
  reconcile_grant compares these to the reviewed delegation. Any uncertain
  write stops automatic action. A missing mount inventory needs separate
  reconciliation. Never repeat a disputed write.
* Only a reviewed temporary writer-grant-cleanup identity may receive the
  exact role_cleanup candidate. The broker must check installer shutdown,
  arm independent expiry, hold exclusive custody and bind the approved digest.
  Never grant policy deletion, mount changes or job reads. Retire on every
  outcome and prove denial and unrelated access continuity independently.
  Removing a role does not retire existing tokens.
* worker_registration uses authenticated unused Google job records, separately
  reviewed image digests and fixed public host data. Check the signed list
  against fresh records before spending the one Windows registration.

The Blacksmith qualification job also runs synthetic Console executor tests.
The separate Console owner checks the exact completed main run against
Blacksmith records with [the Console procedure](../release/console-route.md#compute-for-one-console-order).
This does not widen any canary operation or grant production access.
