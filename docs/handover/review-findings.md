# OpenClaw pull request review findings

Updated 4 Nov 2026 13:35 UTC by the review thread ("Review OpenClaw pull requests").
Full details are in each GitHub review. This file is the index for the OpenClaw handover.
Claude only reviews. OpenClaw (Arc, RoboForge) does the fixes, branch updates, merges and queue work.

## Open findings, most severe first

| PR | Issue | State | What OpenClaw must do |
|----|-------|-------|-----------------------|
| [platform#771](https://github.com/arcforgelabs/platform/pull/771) | #756 stack keys | Needs changes. Head 2502b7d only changed the test to accept the bug (re-review 13:35); P1 still open. | P1: `mint-token` `put_openbao` marks a refused write as "uncertain", so `cmd_mint` keeps an orphan live Cloudflare token (`test-staff.py:165` fails). Call `die()` when readback shows the write did not land. P2: say in `docs/stack-keys.md` that only the script enforces the stack-write approval, or add `control_group`. P3: record one-policy-all-stacks reader and plan-unit OpenBao reachability as accepted edge cases. Do not queue a role install until P1 is fixed. |
| [platform#764](https://github.com/arcforgelabs/platform/pull/764) | OpenBao Raft join | Needs changes. | Merge conflict with main in `ansible/inventory/hosts.yml`. `test-snapshot-alert.py` is not run in CI; add it to the workflow. |
| [tools#393](https://github.com/arcforgelabs/tools/pull/393) | Sentry connectors | Blocked. | Stale base #391 (158 commits behind, README conflict). Fix `sentryShadow` mapping bug; `routing()` throws for all apps; README:301 stale name. Caution: `sentry-clickup-deploy.yml` acts live on merge. |
| [tools#444](https://github.com/arcforgelabs/tools/pull/444) | #415 item 4 | Comments. | Link reversal of #415 item 4 is wrong way round; stale comment at check:173. |
| [platform#760](https://github.com/arcforgelabs/platform/pull/760) | restore test | Waits. Checks green at 8fbcd49 (13:33). | Waits for #752, then RoboForge restore-test wiring (comment 6631381869). Needs re-review after that. |

## Correct, waiting on others

| PR | Waits on |
|----|----------|
| [platform#752](https://github.com/arcforgelabs/platform/pull/752) (#747 restore gate) | Samuel's code-owner approval. Green. |
| [platform#757](https://github.com/arcforgelabs/platform/pull/757) | Checks green at 598f7fb (13:33). Merge in gateway-queue order only. |
| [platform#759](https://github.com/arcforgelabs/platform/pull/759) | Checks green at 6793505 (13:30). Merge in gateway-queue order only. |
| [platform#773](https://github.com/arcforgelabs/platform/pull/773) | Fresh gateway plans after main was merged in at 13:21. |
| [platform#767](https://github.com/arcforgelabs/platform/pull/767) Horizon, [#768](https://github.com/arcforgelabs/platform/pull/768) Embark | Gateway-runner role install (queue 775). |

## Not reviewed (stale OpenClaw drafts)

tools#391, tools#383, platform#596, platform#582. Rebase on main before review.

## Issues with no pull request yet

#758, #721.

## Review rules learned

- `plan.yml` re-runs keep the old merge commit. A branch must merge main to pick up a fix on main.
- Merge platform PRs only in gateway-queue order, so main does not move under the job holding the slot.
