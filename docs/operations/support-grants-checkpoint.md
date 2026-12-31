# #1534 source checkpoint — 18 November 2026

Worktree: /home/deploy/.openclaw/worktrees/17438c27909dbfaf/support-grant-1534
Branch: openclaw/support-grant-1534
Base: 4cc7bd3e5c6c055b0de5d34376dd3e7e252ea4e1
Uncommitted source: 24 files, 895 insertions, 36 deletions (before this checkpoint).

Implemented: Owner/Admin grant/end API and dialog; <=7-day Keycloak box-group
authority; existing durable box-job queue/runner support dispatch; isolated
support-only role job; host principals expiry; SSH-only support certificate
policy; request history and journal/Wazuh forwarding source. Full session
who/when/duration reporting in console remains explicitly unimplemented.

Verified before timeout:
- All Worker suites: 255 tests passed. Final changed Worker suites: 17 passed.
- Browser support + agents suites: 10 passed.
- Gateway wrapper: 49 passed; box runner: 12 passed; users sync: 16 passed.
- Actual Ansible short-job task lists: 6 passed; security agent: 3 passed.
- Gateway-edge mocked-provider plans: 17 passed. No live provider plan/run.
- Format check passed. Final lint process exit 0, collected after timeout.
- Console build and Worker build succeeded individually before final parser edit.
- Base regression: new support endpoint returns 404, two support tests fail.
- Synthetic screenshots: /tmp/support-1534-desktop.png and
  /tmp/support-1534-phone.png. Dialog visible at 1360x960 and 390x844;
  no horizontal overflow. Phone title padding was subsequently corrected.

Open checks/blockers:
- Final source-snippet stock-sshd expiry test FAILED at the expiry boundary
  (+0.2 seconds). Earlier direct config proof passed; neither is a live proof.
  Investigate clock-second granularity before any claim of a complete gate.
- Bundle generator ended with Killed. Do not resubmit blindly: collect process
  outcome, inspect memory, then use bounded resource-aware build. No bundle
  change is claimed. Existing host is under memory/swap pressure.
- pr-simplify pass removed redundant concat and retained existing queue/state
  owners. Full independent exact-diff review has NOT run.
- Fresh canonical base/refresh and final bundle/checks still required.

Delivery: review + required CI + normal in-scope merge; migration 0013,
console bundle, gateway tool shelf, correct per-box customer state SSH policy,
selected support/security-agent deployment, runtime/Deploy locks and team server
acceptance remain parent/operator-owned. No team server live run; no duplicate of
repair owner 43e786fc/#1547. Existing signer/CA works (#984); #487 is separate.
End now is queued new-connection revocation, not established-session killing.
See support-grants.md for exact owners, limitations and cut dependencies.

## Reconciled continuation

- Confirmed stock OpenSSH 9.6 rejects a principals entry only when integer
  now is greater than its expiry second. The runner now subtracts one second
  from the requested end. The real source-snippet sshd test passes; an
  established shell survives both End and automatic expiry. Wrapper 49 pass.
- Initial build was a cgroup OOM kill. The 384 MB heap retry failed explicitly
  at the V8 heap limit. Serial canonical generation passed with
  NODE_OPTIONS=--max-old-space-size=768. No host config/limit changed.
- Independent Codex autoreview: scoped-clean P0–P2, source delta plus complete
  unchanged integration contracts; report /tmp/support1534-integration-review.md
  and status /tmp/support1534-integration-review-status.json. No findings.
  Generated artifacts are outside semantic review and require deterministic
  check-bundle verification; live behavior and missing session reporting are
  explicitly not certified.
- Managed publisher readiness timed out twice after five seconds. No publish
  request was submitted, no PR opened, and no live action occurred.

## Reviewed source and artifact handoff

Reviewed source commit 228473ba was rebased patch-identically to
67c081e1e51e183a04f7ef3fc7a0682ffbde9d3a on canonical
49ac24b136292da408c1bb8f6b86f93a81db198c (range-diff equality).
Canonical check-bundle, repeated after refresh with the same bounded heap,
passed byte-for-byte. The generated bundle is restored for the artifact commit.
Refreshed smoke: wrapper 49, box runner 12 and real stock-sshd 1 all pass;
all migration checksums pass. No deployment or provider write occurred.
