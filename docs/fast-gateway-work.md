# Faster gateway work — bounded source plan (#787)

Status: design only, based on main 35242f3 (4 November 2026, UTC). Related: #785,
#781 and the #786 handover. This does not enable lanes, install tools, run
workstation code, or change an approval, merge or queue rule. The current
one-slot process rule remains in force until a separately reviewed cutover.

## First slice and its boundary

The first executable slice should be the existing five short gateway-command
unit tests, not the whole Actions runner. Their current owner is
.github/workflows/role-tests.yml:

- test-role-self.py
- test-platform-openbao.py
- test-platform-wazuh.py
- test-platform-workstation.py
- test-platform-keycloak.py

All are under ansible/roles/gateway-runner/tests, currently invoked as
python3 -I <path>. This is deliberately a subset, not a local replacement for
required CI or credentialed gateway plans. Do not duplicate their test logic.

No execution entrypoint is shipped in this design. Two decisions precede it,
both recorded on #787: (a) Samuel reviews the role-tests.yml extraction
(CODEOWNERS gives `/.github/workflows/` to him, and role-test is a required
check), merged on its own and not together with the #771 workflow edit; and
(b) Samuel names the approved disposable execution/image owner for the rebuilt
workstation. A script that merely trusts an --isolated flag,
checks /.dockerenv, or runs arbitrary workflow run strings is not isolation.
Adding it now would claim a safety boundary we have not established.

The maintained nektos/act project was checked (active, not archived). Reuse it
if an approved disposable guest can run the selected native job adequately;
it is not itself the boundary protecting Samuel's workstation credentials.
Do not install it, register a workstation runner, or expose a host container
socket to candidate code as part of this source task.

## Source decomposition, in dependency order

### 1. Share the native test owner, then add isolated local invocation

A focused change that Samuel reviews as code owner of `.github/workflows/`:

- Move those five native commands into one small repo-owned suite entrypoint;
  role-tests.yml calls it, so local and CI consume the same owner. Preserve
  the surrounding #771/OpenBao steps and required role-test check name.
- scripts/ci-local selects that fixed suite in an approved disposable guest.
  Do not parse-and-execute arbitrary Actions YAML, add eval/sh -c of workflow
  data, or silently omit a failing/unknown required step.
- Keep the trusted launcher outside the candidate checkout. Select an exact
  candidate commit and give the guest a source snapshot, not Samuel's home,
  working-directory bind, .git credentials, SSH/Bitwarden sockets, cloud
  config or inherited credential environment. Outside/fork code stays in
  secret-free hosted PR checks unless separately authorised.
- Use a pinned base image and prebuilt tool/dependency layer. Candidate tests
  cannot publish shared cache layers. Key cache identity on architecture,
  base-image digest, versions.yaml, dependency locks and suite-owner digest.
  Warm dependency cache is reusable; candidate writable state is per-run.
- No provider/Gateway access. Short unit lane has no external network; local
  loopback integration tests are a later explicit suite. Apply memory/process/
  time limits. Do not pass a host Docker/containerd socket into the guest.

Proof: same suite inputs/results in native CI and the disposable guest; a
synthetic failure must produce nonzero status without running later commands
as a false success. Verify guest home/env/socket/network denial, cache
invalidation and unchanged checked-out source. Record cold and warm elapsed
and setup times on the rebuilt workstation only after that environment exists.
No 1–2 minute performance promise is established by this design.

### 2. One Ansible owner: versions.yaml, with a complete locked install

Source currently contains three contracts, not proof of the installed host:
python.ansible-core 2.21.5 in versions.yaml; apt.ansible-core 2.16.3-0ubuntu2
(noble); CI 2.17.7; operators.yml installs an unversioned apt package.

Use the reviewed versions.yaml Python pin as the proposed target; do not
silently choose whichever Ansible is on PATH. First resolve its complete
hash-locked dependency set and supported Python/Ubuntu combination. Reuse
existing checksum installation patterns; never disable verification or
pretend the single top-level wheel hash locks transitive dependencies.

The same installer/lock should supply CI, the cached guest image and the
installed gateway toolchain. Keep bootstrap Ansible explicitly separate until
its replacement is proven. Changes to operators.yml/tool installation, PATH
and versions.yaml's old apt contract belong to this dedicated slice, not an
incidental local-runner patch. No production symlink or apt/global-pip change
is authorised here. Report ansible --version and executable path in proof.

Proof: synthetic render/task regressions for the two reported Wazuh failure
classes on the chosen exact Ansible, checksum/dependency rejection controls,
then a separately approved gateway installation/check. Do not claim version
parity from matching docs alone.

### 3. Fixed dry-run modes, owner by owner

Use the existing customer/staff/workstation check pattern for Wazuh, then
coordinate OpenBao with its active dispatcher owner. Inventory platform-keycloak
playbook modes before adding one. No second root wrapper or widened sudo rule.

Pin merged main once, preserve the role/target locks and existing credential
owners, and run only the fixed playbook with --check --diff. Check mode is NOT
an offline/read-only grant: lookups can read credentials and check_mode:false
commands can change things. Each actual dry run still needs the existing
Deploy/go/slot authority. Do not run live lookups under source-test authority.

For first-run package/file dependencies, use synthetic source checks where
possible. Only a genuinely read-only command may use check_mode:false; otherwise
skip it and report the untested dependency. Never make a mutating task run just
to turn a dry run green. Keep secret-bearing tasks/diffs no_log; report fixed
phase/error-code and known source/config paths, not raw stderr or rendered
values. Post the approved dry-run result to its queue record, never secrets.

Proof: existing wrapper admission/merged-main/lock/argv tests plus an actual
synthetic Ansible failure that safely names the phase, and explicit unrun
live render/lookup/dependency gates. Wazuh and OpenBao are separate PR scopes.

### 4. Target lanes: source contract first, activation later

Do not change docs/gateway-access.md's one-slot rule in a tool-speed patch.
Design queue-check and root dispatchers together before any parallel use:

- Each job has a canonical targets set, derived/validated by installed
  main-owned code, not a caller-chosen claim. Wazuh agents prod-keycloak must
  collide with Keycloak jobs on that host, despite different script names.
- Take gateway-role.lock shared plus all target locks in a canonical order,
  nonblocking. On partial acquisition failure release the acquired target
  set; never start effects or wait while holding only part of a multi-box set.
  The role run retains its exclusive global barrier.
- One admission check does the queue state check and takes the locks in one
  step, even when several coordinator processes run. Keep existing file-fingerprint/head-change
  refusal semantics; do not infer a safe merge from a different target alone.
- Tofu retains its per-stack lock; enumerate real affected hosts and shared
  provider resources where a stack and a host job can overlap. Unknown targets
  or collisions fail closed. The coordinator owns this mapping decision.
- Keep one staff-approve batch at a time. Multi-queue go must bind the complete
  queue/job identities, fingerprints, scopes, sign-ins and named deletes; it
  cannot silently expand an existing approval.

Proof: two synthetic processes targeting the same host cannot both enter;
different validated targets can enter only after the activation contract is
approved; role barrier excludes every lane; failed multi-target admission
leaves no locks/effects; stale head/files/deletes retain existing stop gates.
Runtime parallelism remains disabled until this proof and separate approved
installation/process cutover. Existing one-slot authority is not superseded
by a design diagram or tests.

## Write boundaries and handoff

This design owns only docs/fast-gateway-work.md. The subsequent first executable
PR should own scripts/ci-local, its focused tests and the small role-tests.yml
extraction (Samuel's code-owner review). Its disposable image/launcher location
is decision (b) above, not a new secret store or background service.

Do not edit platform-openbao while its OpenBao owner is active, #771/#788
source, `.github/workflows/` other than that reviewed extraction (Samuel's
review; plan.yml also gets no gateway plan, platform#56), CODEOWNERS,
tofu/github, approval records, host
configuration or schedulers in this first slice. Do not copy the #786 handover
or #759 register rows. The issue remains open under Related #787.

No workstation/daemon/account/provider/credential calls or test performance
measurement was made for this design. A draft/source review is not approval
to build an image on a real workstation, install, merge, apply, spend or delete.

## Gateway order for the later slices

- A new check mode in platform-wazuh or platform-openbao reaches the gateway
  only through `platform-role-self`. That run holds the role lock alone and
  stops every other job, so queue it as its own job.
- Pinning Ansible on the gateway changes the tool that platform-role-self itself
  runs on. Do it as its own checked run before any lane work, and record
  `ansible --version` and its path in the Deploy record.
