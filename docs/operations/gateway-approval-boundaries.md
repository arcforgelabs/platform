# Gateway approval boundaries: source and acceptance

This is source preparation, not installation or permission to run gateway jobs.
The shared recovery coordinator keeps live serialization, the existing activation
and its journal. No gate is bypassed by this document.

## Fixed read contracts

- Stripe cleanup check selects the existing `plan/stripe.env` slot. Its client
  permits GET only. The existing register describes Products, Prices, Coupons
  and Webhook Endpoints read, without write or customer/payment access. Apply
  completes that read preflight, claims its exact wire, then loads the distinct
  apply key before the durable one-shot write reservation. Pending/unknown
  reservations still block every later apply. No automatic regrant exists.
- Widgets plan retains the existing separate plan DNS/tunnel and R2 credentials.
  `stack_mints()` requests DNS Read, Zone Read, Cloudflare Tunnel Read and
  bucket-item Read. The registered child requires `PLATFORM_WIDGETS_PLAN=1`.
  The Tofu owner then loads `plan`, refuses apply and uses `-lock=false`.
  Bootstrap-plan is **not** a harmless read: it mints temporary powerful keys.
  Bootstrap, state-key, mint, remint, setup and apply keep their native gates.
- RoboForge provider comparison reads only the existing customer plan profile.
  Its Vultr key reaches only the fixed installed GET adapter, not job-tree code.
  The provider reader has one host, endpoint, bounded response and UUID result.
  The build Access token and powerful deployment key reach installed SSH
  transport only. Two installed literal commands read hostname and instance ID.
  They run without sudo, with the existing host pin and forwarding disabled.
  A pipe reader accepts at most 256 bytes within 120 seconds. It kills the
  private SSH/transport process group and reaps SSH on success or failure.
  No remote output can fill a temporary disk file.
  No selected Ansible, enrollment or arbitrary remote command runs as a read.
  A unique observation receipt remains evidence, never an enrollment grant.

These are source contracts, not verified live credential capabilities. Slot
names and `rk_live_` prefixes do not prove provider-side permissions. Vultr
plan credentials and the SSH build identity may remain powerful; keeping them
inside installed fixed readers is the read/credential split, not a claim
that those credentials lost their other rights. No new credential is added.

## Approval timing and diagnostics

Role run, tools and check validate locks, target, source readers, source lineage,
floor, download and layout before claiming. No candidate parser or plugin runs
in that phase. Candidate Ansible check mode remains privileged execution.
Customer and widgets owners also claim after safe locks/source prerequisites.
Some operation-specific checks remain within protected execution; a later
failure never restores a consumed wire. Other owners retain their existing
placement. There is no blanket replay or retry framework.

New role output uses fixed failure phases. Before candidate execution its
state is `not-started`. After the claim/execution boundary, failure or missing
terminal success leaves the outcome `unknown`. Only an unchanged, unexpired
wire that the original window still reports unused can run without a new
sitting. `not-started` itself is not authority to regrant a consumed entry.

`role-status FULL_SHA` reads fixed root-custodied metadata and activation. It
requires neither source download nor selected-source execution. Output contains
only hashes and fixed status labels. Missing dependencies or receipts are
results. The reader cannot recover phases from historical logs that lacked
them, fix dependencies, activate source or certify credential permissions.

## Legacy activation continuation: blocked pending authentic success proof

Current `full_role()` already calls `finish_install()` after a zero Ansible exit,
checks the source digest, verifies installed bytes/modes, retains the immutable
snapshot and writes the full-role success receipt. It needs no second full run.
Preserve that existing repair.

The pre-snapshot process is different. The historical fixture
`tests/fixtures/pre-snapshot-role-self-main.py` returns the Ansible code but
never calls the activation hook or writes `successful-full-role`. Its installed
floor is written **before** Ansible. `current`, the floor, the sync pin and tool
bytes can all match after a partial or failed install. They cannot prove a
successful first full-role run or its original hardware admission. The composed
`test_pre_snapshot_upgrade_requires_new_owner_same_sha_activation` proves this.

No installed root-custodied, process/target/source-bound terminal success receipt
from that historical owner exists in this source contract. Accepting a copied
terminal transcript, a new marker or an arbitrary journal would invent authority.
An Ansible task cannot prove that its parent later exited successfully. A new
unattended `activate` command would therefore be unsafe. None is added here.
The existing two-stage legacy route stays fail-closed until this gap is solved.
This does not authorize replay of the coordinator's active or uncertain job.

Required continuation design and acceptance:

1. Establish an authentic machine receipt from the original admitted owner or
   existing trusted supervisor. Bind the initial hardware grant, exact SHA,
   target, process/start identity and terminal full-role exit zero. Prove the
   supervisor's authority before choosing this route. Human prose is not proof.
2. Keep that same operation under the existing role lock. Reject absent,
   failed, interrupted or mismatched installation evidence. Reconcile unknown
   installation first; do not mint a substitute grant.
3. A fixed newly installed finalizer may only verify the retained original
   source digest and the actual installed manifest/files, then call existing
   `activate()`. It may not fetch source, run Ansible or deploy unrelated work.
4. Bind the continuation to the original single operation. Retain its initial
   hardware approval. Reject other SHA/target/source/receipt substitutions.
   A crash may only reconcile exact retained snapshot/receipt evidence through
   the existing activation logic; never repeat uncertain protected effects.
5. Prove old-process success → one bounded activation without another role
   execution. Also prove failed/unknown first install, tampered source, mode,
   owner, selector or shelf, wrong source/target and replay refusal.

The missing authenticated receipt/supervisor contract is the continuation blocker.
Source-only changes cannot safely reconstruct it after the old process exits.

Reaching the installed repair is a separate capability gap. The recovery owner
found no independently admitted installed installer. The existing role, tools
and check routes all select the same role owner and refused shelf verifier.
The fixed repair island lacks that minter. A future finalizer design does not
install itself or qualify a live route. Keep the existing recovery journal open;
do not repeat the successful first install, open another window or ask for
another key touch to solve this gap. Track both gaps in [#2056](https://github.com/arcforgelabs/platform/issues/2056).

## Offline source proof · 5 December 2026

The recovered patch was checked serially without live credentials or providers.
Paths below are relative to ansible/roles/gateway-runner/ unless stated otherwise.

- Stripe: files/platform-stripe-cleanup credential(), Stripe.call() and run()
  select the plan slot, reject non-GET/body use, and claim apply after preflight.
  tests/test-platform-stripe-cleanup.py: **21 passed**, 0.327 seconds.
- Widgets: files/platform-job-context Job._policy() binds plan to its read
  profile. files/platform-tofu raw() selects plan credentials and denies apply.
  files/platform-gateway-widgets planned() disables state locking for this read.
  tests/test-platform-gateway-widgets.py: **26 passed**, 0.695 seconds,
  including direct sudo denials.
- RoboForge: defaults/main.yml installs the fixed provider reader as 0700.
  files/platform-tofu roboforge-provider-id checks installed custody before
  reading the single plan value. scripts/vultr/roboforge-binding.py fixes GET,
  host, path, a 20-second request timeout and a 4 MiB response limit.
  files/platform-customer-gateway compare_roboforge_provider() fixes the pinned
  SSH command. bounded_observation() bounds pipe bytes and time, kills the
  transport group and reaps its child.
- tests/test-platform-customer-gateway.py: **121 passed**, 10.155 seconds.
  A further adapter HTTPS contract test passed separately (**1**, 0.008 seconds).
  It covers GET/host/path, redirects, provider refusal and oversized response.
  Real subprocess cases cover excess output, silence, closed stdout with a
  live process, a surviving pipe-holding descendant, nonzero exit and success.
- Role: files/platform-role-self main() claims after installed preparation.
  validate_role_source() reads layout as data, not candidate Ansible.
  source_status() emits fixed labels and hashes, including broken-reader status.
  tests/test-role-self.py: **44 passed**, 7.268 seconds.
  The added floor-failure variant passed separately (**1**, 0.031 seconds).
- tests/test-approved-source.py: **14 passed**, 0.939 seconds. This includes
  actual historical-main/new-main activation composition and refusal without
  an authentic initial success receipt. No continuation grant was fabricated.
- tests/test-platform-go-claim.py: **13 passed**, 0.639 seconds.
- scripts/gateway/test-operator-client.py: GoGate plus the three IntegrationTests
  cases for role/stack selectors, widgets and admission: **11 passed**,
  0.345 seconds. This covers role-status sudo allowance and main/tag/extra-arg/
  activate denials. The apply/mint/check gates remain.
- tests/test-platform-job-context.py: **9 selected cases passed**, 13.038 seconds:
  test_provider_id_uses_only_installed_adapter_before_any_candidate;
  test_real_sibling_wrappers_use_registered_provider_children;
  test_widgets_plan_requires_read_profile_and_rejects_apply_before_provider;
  test_sibling_mains_start_the_real_context;
  test_actual_c235hc_permission_owner_direct_and_nested_need_native_key;
  test_actual_classifier_preserves_noncertificate_native_operations;
  test_copied_environment_does_not_enroll_a_sibling;
  test_candidate_authority_and_snapshot_copy_drift; and
  test_no_public_start_registration_or_sudo_grant.

Parent review reproduced one diagnostic custody defect: status still imported a
source helper after its custody check failed. The repair skips that import.
The new missing/untrusted-helper regression and two existing status cases
passed together (**3**, 0.008 seconds). The regression failed before the repair.

Commands used: python3 -B -I FILE [Class.test_case ...].
Seven changed Python owners compile. Bash syntax and scoped git diff checks pass.
Existing unclosed-file ResourceWarnings remain in legacy fixtures.
They did not fail tests. No full gateway suite ran.
The uninitialized vendor test guide was read at its pinned upstream revision.
Offline results do not prove native sudo parsing, actual key rights, live SSH
behavior, installed modes or provider acceptance. Required CI and the
coordinator's independent review remain open.

## Live acceptance owned by the recovery coordinator

1. Reconcile the existing activation and every uncertain job first.
2. Review the combined exact-SHA cut with the independent reviewer. Install
   through the admitted full-role owner, native hardware gate and existing lock.
   A tool-only install cannot install the forced selector or sudo changes.
3. Verify fixed owner, selector, sudo rule, registered context and adapter
   bytes/modes against the exact reviewed source. Verify the activated snapshot.
4. Check actual provider-side rights for Stripe plan and widgets plan keys.
   Verify the Vultr fixed reader and pinned SSH transport. Do not print secrets.
   Prove read identities cannot reach apply-key slots or arbitrary commands.
5. Run the three bounded reads and `role-status` through their existing job
   route. Record sanitized receipts and confirm that no hardware sitting opens.
   Confirm that apply/mint/access/enrollment and candidate check still need
   their existing gates. No live write is needed for a negative admission test.
6. Exercise safe lock/target/source failure in a credential-free fixture.
   Verify the original window entry remains unused. A real uncertain effect
   is not a test fixture and must never be replayed.

Offline fixtures prove source behavior only. They do not prove installation,
native hardware admission, live API permissions or provider acceptance.
