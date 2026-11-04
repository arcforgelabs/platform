# Operator route acceptance contract

Related: #781. Companion to [the proposal](gateway-operator-route.md).
**Specification, not an implemented test suite or transport. No node, SSH, account or socket was used.**

## Future implementation gate

Exercise the real installed entrypoint's parser/decision flow with only its SSH and existing queue/source
adapter boundaries replaced by recorders. Never test a second policy implementation or an executable
which always refuses and call it working transport. Use synthetic node IDs, public host keys, agent socket
metadata and queue approval artifacts. Do not enumerate a real agent, call system.run, spawn real ssh,
read a private key, or connect to a provider. All unmocked network attempts must fail the offline test.
The test environment supplies trusted source/slot/activation observations; caller argv cannot supply them.
These observations are acceptance inputs, not a new runtime database, receipt format or authentication API.

The synthetic happy fixture has queue 775, a full 40-character lowercase SHA made of a's, canonical
record/mapping equality, queue-check exit 0, verified activation/provenance and a coordinator slot.
The fixture is not a valid live approval and contains no provider key or real account session.

| Case | Observable result required before implementation can be accepted |
|---|---|
| Each of four admitted jobs, all gates true | Only its exact table command(s), fixed destination/port, full literal SHA and closed stdin reach SSH recorder; no other commands. |
| Missing/extra argv; queue 0/other; unknown job; SHA main/prefix/uppercase | Refuse before SSH or local agent use. |
| Semicolon, newline, option, shell substitution, path or whitespace in any argument | Refuse; no shell/path/env/SSH option can be injected. |
| Caller offers a host, account, env, socket, known_hosts or approval path | Extra input refused; no endpoint/identity override exists. |
| Missing activation/account-use go; unknown UID/socket; missing public selector | Refuse without SSH/signing, even if paired node is connected. |
| Missing/forged/unverified human approval provenance | Refuse; JSON fields and queue-check eligibility alone are not authority. |
| Queue adapter returns 3, 4 or errors | Preserve pause/stop; zero SSH invocations. |
| Record command differs from fixed map; changed files; changed fingerprint; expired window | Existing queue-check plus mapping comparison refuses; no copied fingerprint/expiry logic. |
| Request SHA != canonical main or trusted source; dirty/wrong origin; read fails | Refuse; no fetch-and-auto-advance, alternate repo or credential fallback. |
| No slot, predecessor incomplete, prior attempt unresolved/completed | Do not run/repeat it; return to coordinator using existing queue evidence. |
| Main/slot changes between eligibility and launch, or between manager/status | Stop before the next SSH invocation; never switch to a newer head. |
| Inspect recorded SSH arguments/environment | Strict host checking, fixed public trust store, no config alias, forwarding, multiplexing, PTY, password or private-file fallback; no caller env/provider tokens. |
| Unknown/changed host-key failure; agent locked/unavailable; wrapper lock refusal | Stop; do not keyscan, accept-new, unlock, chmod, change grants, or retry. |
| Manager nonzero/timeout/disconnect | No status follow-up; no subsequent job; nonzero/UNKNOWN as appropriate. |
| Two concurrent dispatcher requests | At most one local dispatch attempt; coordinator and existing gateway locks still own fleet-wide exclusion. |
| Timeout, cancellation or output over 1 MiB | Bound local work/capture, omit raw output; remote state UNKNOWN, never auto-retry or assume remote termination. |
| SSH exit 0 without task-specific acceptance | Transport completed only, not a verified successful Deploy. |
| Diagnostics contain synthetic credential/escape/control text | Return fixed reason/exit metadata only, not raw stdout/stderr/env/socket/key data. |

Window expiry, delete counts, key scopes and changed-path fingerprints already have an owner suite:
[existing queue-check tests](../scripts/gateway/test-queue-check). Reuse that suite and its decision owner;
do not introduce duplicate persistent tests for the same queue rules in the dispatcher layer.
A changed SHA command table must obtain a fresh go before use; this suite cannot authorize that change.

## What can be proved in this design-only change

- Resolve local Markdown links and inspect the complete two-file diff.
- Run the unchanged queue-check suite with its synthetic fixtures and mocked changed-path adapter.
  That is proof of the dependency's existing decisions, not of a new dispatcher or live authentication.
- No runnable dispatcher, launcher, unit, inventory, workflow or test hook is added. The acceptance matrix
  above is intentionally NOT reported as executed. Its future implementation needs source and behavior review.

## Separate runtime acceptance, currently prohibited

After human identity/account-use choice and separately authorized installation, an approved owner must
verify the selected paired node's actual OS identity, socket ownership/lifetime, exact public selector,
canonical gateway hostname/host key and fixed command availability. Use no credential-copying probes.
A source test cannot establish these facts. Each runtime probe needs its own explicit scope; successful
login or an allowed tool call does not approve a role run, queue #775, merge, provider plan or apply.

After fresh queue go and coordinator slot, record actual printed source SHA, per-command result and the
Wazuh/role acceptance on existing Deploy #728 and queue #775 through the existing owner. Reconcile
interrupted outcomes before any retry. Do not change the one-slot rule or take over #790/#723/#699.

Claude Code design review and publication are BLOCKED as described in the proposal. Parent receives
an exact-commit local review packet; no substitute reviewer, PR wakeup or approval claim is implied.
