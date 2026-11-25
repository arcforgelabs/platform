# Agent persistence trial

Status: trial, started 22 November 2026. Owner: Samuel. Thread: "Find why Arc sessions stop working".

Arc sessions stop too early. Example (22 Nov): one session waited 4 hours on a CI failure (Ubuntu mirror 502) and did not rerun the job. Another built a 45-entry shelf, then was idle for 1 hour and did not run the rehearsal.

Samuel's direction (22 Nov 22:29 UTC): every line that limits persistence is a candidate to delete, even if it looks useful. Remove them all, record each one, measure, then add lines back one at a time.

## Lines removed in this trial

Add back one row at a time, in this order, and measure after each one. The text is the exact text that was removed.

| # | File | Removed text | Why it limits persistence |
|---|---|---|---|
| 1 | `.agents/skills/platform-testing/SKILL.md` | `- **Never rerun or re-push just for green.** Fix real failures or record their exact evidence and uncertainty.` | A mirror 502 is not a "real failure" in the agent's code. So the agent records it and waits. This matches the 4-hour wait. |
| 2 | `.agents/skills/platform-testing/SKILL.md` | `- Never rerun jobs or push only to chase green. Never use a local full suite for CI repair.` | Same as row 1, in the CI failures section. |
| 3 | `.agents/skills/platform-pr-maintainer/references/landing.md` | `Never dispatch/rerun/re-push/update branches merely for green.` | Same as row 1, in the landing guide. |
| 4 | `.agents/skills/platform-pr-maintainer/references/landing.md` | `Never \`gh run rerun\` to chase green; never local full suite for CI repair.` | It names the one command that fixes a mirror 502, and forbids it. |
| 5 | `.agents/skills/platform-pr-maintainer/references/landing.md` | `Rerun alone ≠ repair.` | It tells the agent that a rerun is not progress. |
| 6 | `.agents/skills/platform-testing/SKILL.md` | `- Prove the changed contract, complete required gates, then finish.` / `  Broaden or repeat only for changed inputs, failures or a named unresolved risk.` | "Then finish" and "repeat only for" tell the agent to stop after the first green check, before the next task step. |
| 7 | `.agents/skills/platform-testing/SKILL.md` | `  If required proof is unavailable, keep the affected stage blocked and name its owner.` | It makes "blocked, named an owner" an acceptable end state. |
| 8 | `.agents/skills/platform-testing/SKILL.md` | `  Keep unavailable device, OS or live proof pending.` | Same as row 7. |
| 9 | `.agents/skills/platform-testing/SKILL.md` | `  Do not allocate workers to satisfy this skill.` | It stops the agent from starting help for proof work. |
| 10 | `.agents/skills/platform-testing/SKILL.md` | `retries, longer timeouts,` (from `- Never hide failures with retries, longer timeouts, weaker assertions, wider mocks or altered baselines.`) | It puts a retry in the same class as cheating a test. The rest of the line stays: never weaken an assertion, widen a mock or change a baseline. |
| 11 | `AGENTS.md` | `If blocked, hand off the owner, next action, and evidence;` | It makes "hand off" an easy exit. "Leave live worktrees intact" stays. |
| 12 | `AGENTS.md` | `Mark a PR ready when it needs the full run and the approved task covers that step. Approval to open a PR does not by itself authorize landing.` | Every merge waited for Samuel to type `Merge N`. Samuel (22 Nov 23:06 UTC): this was a Claude relay rule, not an Arc Forge rule. Agents now merge on green CI and report it. Deploys stay separate. |

## Lines found in other repositories (not changed here)

These lines are outside this repository. Each needs its own pull request in its owner repository.

| Source | Text | Why it limits persistence |
|---|---|---|
| arcforgelabs/tools `docs/AGENTS.shared.md` line 34 | `After two identical tool failures without new evidence, or 10 minutes without progress, change to another authorized route. No blind retries, and no bypass of a guard.` | "No blind retries" again forbids a CI rerun. "Change to another route" can read as "stop this route". |
| arcforgelabs/tools `docs/AGENTS.shared.md` line 35 | `When the behavior is proven and the required checks are green, finish. Do not add optional proof or extra scope.` | "Finish" after one green step. |
| Project memory, rule "NO RED RE-PUSH" (16 Nov) | `every thread runs the failing check LOCALLY first and pushes only when it passes` | A mirror 502 cannot run locally, so the push never happens. This rule is for Claude threads; check if Arc also has a copy. |

## Arc workspace on Haven (changed by Arc, 22 Nov)

A probe Arc session read Arc's workspace on Haven (OpenClaw 2026.11.10-beta.1). Arc made these edits itself. Backups are in `~/.openclaw/workspace/persistence-trial/`. The add-back register with exact text is `~/.openclaw/workspace/persistence-trial/register.md` (13 entries) on Haven.

| # | File on Haven | Text (short) | Change |
|---|---|---|---|
| H1 | `AGENTS.md` line 24 | "Ask first: public or outbound actions the user did not request." | Replaced |
| H2 | `AGENTS.md` lines 31-33 | "Ask only before an effect not covered by the task ... Pause that step only." | Replaced |
| H3 | `AGENTS.md` lines 34-36 | "A request to open a specific upstream PR authorizes publication ... not landing." | Replaced (upstream approval gate kept) |
| H4 | `AGENTS.md` line 62 | "Before stopping on unfinished work ... send a specific handoff and verify ..." | Replaced |
| H5 | `SOUL.md` line 42 | "... add one useful or human note if there is one, then stop." | Replaced |
| H6 | `SOUL.md` line 44 | "Prefer the sharp line and stop." | Replaced |
| H7 | `SOUL.md` line 50 | "Silence is a response ... Use the platform's silent-reply mechanism." | Replaced |
| H8 | `SOUL.md` line 52 | "Agreement does not need an announcement ..." | Replaced |
| H9 | `SOUL.md` line 73 | "Ask before acting externally when the action has real-world consequences." | Replaced |
| H10 | `AGENTS.md` line 37 | "Merge Arc's own in-scope Arc Forge PRs ... Do not wait for a separate Merge N instruction." | Replaced by the same merge line as this repo's AGENTS.md |
| H11 | `AGENTS.md` line 158 | "Stay quiet (NO_REPLY) when: it is 23:00-08:00 unless urgent; ..." | Removed |
| H12 | `AGENTS.md` line 160 | "When reach-out and quiet conditions both apply, stay quiet." | Removed |
| H13 | `SOUL.md` line 50 | "Silence is a response in casual conversation ..." (the H7 replacement) | Removed |
| Pending | workshop skill `defect-investigation/SKILL.md` line 83 | "Stop when the original behavior and required checks pass; do not add optional proof ..." | Not changed: Skill Workshop must apply it |

Arc's workspace already said not to wait for "Merge N" (H10). Arc found no general CI rerun ban and no "finish after one green check" line in its active workspace files. Arc restated the kept gates in its `AGENTS.md`.

### Runtime setting found on Haven

`agents.entries.arc.tools.exec.notifyOnExit = false`. The OpenClaw default is `true`. With `false`, a background command such as `gh run watch` does not wake Arc when it ends. So "I will wait for CI" has no wake. This is the most direct cause of the 4-hour CI wait. Samuel chose to turn it on (22 Nov 23:31 UTC). Arc could not write the config from its own session. A Gateway operator runs `openclaw config set agents.entries.arc.tools.exec.notifyOnExit true` on Haven; the setting is hot-reloadable, so no restart is needed.

## Gates kept (Samuel's firm rules)

These limit actions, not persistence. They stay unless Samuel says otherwise. An agent that meets one of them must prepare the ask, post it, and keep working on all other steps.

- Sensitive steps need Samuel's YubiKey (sign-in, PIN, approval link).
- No gateway job or live change without a Deploy record and Samuel's go (a plain yes to the open ask).
- Never print, commit or paste a secret. Service keys go in OpenBao.
- Ask before new spend, a new supplier, a new target, a release, or a step that cannot be undone (decision framework cases D, E, F and G). The Crabbox hold is a spend hold and stays.
- Never widen permissions or switch routes to get past an admission refusal.
- No upstream publication without Samuel's approval.
- Never weaken an assertion, widen a mock or change a baseline to get a green check.

## Technical causes to check

The instruction lines are one cause. The runtime is a second cause.

1. **No Goal, so a normal reply ends the work.** In OpenClaw a turn ends when the model sends a reply with no tool call. Nothing starts the next turn until a person writes, or an event arrives. A session [Goal](../vendor/openclaw/docs/tools/goal.md#automatic-continuation) adds a hidden "advance the goal" turn after each normal reply. Haven and RoboForge run OpenClaw 2026.11.10-beta.1, which has automatic Goal continuation. The lane sessions did not set a Goal.
2. **"I will wait for CI" has no wake.** A plain wait ends the turn. Only a background `exec` with `tools.exec.notifyOnExit` (default true, but set to false for Arc on Haven), for example `gh run watch`, or a Goal, brings the session back ([exec docs](../vendor/openclaw/docs/tools/exec.md)).
3. **Model fallback.** OpenAI sign-in fails in several Arc sessions, so they run on Grok. A terminal model error or timeout also pauses a Goal. Fix the OpenAI sign-in, then compare.
4. **Gateway lock wait.** A gateway job stops after one hour of lock wait (`LOCK_WAIT`, [gateway access](gateway-access.md)). This is by design; the agent must start the job again.

## How to measure

Use the same task kind before and after: one PR that hits a CI infrastructure failure, and one multi-step lane (build, rehearsal, ask).

- Count: idle gaps longer than 15 minutes while work was still open; pushes needed from a person; CI reruns done by the agent.
- Before: the 22 Nov lane (4 h and 1 h idle, 2 or more pushes from a person).
- After: run the same kind of task on this branch's instructions, with and without a Goal.
- Add back one removed row at a time. Keep it only if the counts do not get worse.

### Measure script (on Haven)

Arc wrote a read-only script: `~/.openclaw/workspace/persistence-trial/measure` on Haven. It reads the `arc` agent's session history for a UTC window and writes per-session counts and gap times, with no message text or tool arguments. Rerun for a window:

```sh
~/.openclaw/workspace/persistence-trial/measure 2026-11-22T23:45:00Z now --output sample.json
```

| Sample | Window (UTC) | Sessions | Goal set | Turns | Idle gaps over 15 min | Gaps ended by a person | CI reruns / watches |
|---|---|---|---|---|---|---|---|
| Before | 22 Nov 00:00-23:00 | 96 | 0 | 238 | 17 | 12 (5 unknown) | 1 / 1 |
| After (first) | 22 Nov 23:45 - 23 Nov 00:44 | 3 | 0 | 10 | 2 | 2 | 0 / 0 |

7 of 118 history reads failed in the Before run; totals cover readable history only. The first After sample is too short to show a trend. No session set a Goal in either sample.

### Wake tests (23 Nov, Arc on Haven)

| Test | What ran | Result |
|---|---|---|
| 1. Command-finish wake | Background `sleep 300` (no platform CI run was in progress; it stands in for `gh run watch`). Turn ended 01:05:50 UTC. | Command finished 01:10:48; Arc was working again by 01:10:59. No person message. Pass. |
| 2. Goal continuation | `/goal` with three steps. Step 1 ended with a normal reply at 01:14:26 UTC. | Goal nudges started the next turns with no person message (01:14:43, 01:14:48). Pass for continuation. Arc did two steps in one turn, so the strict one-step-per-turn test rule failed, and the Goal marked itself blocked after the same blocker repeated. |

Every continuation turn in these tests fell back from OpenAI to Grok with reason `auth`. The OpenAI sign-in on Haven still fails often.

### OpenAI route on Haven (23 Nov)

Arc compared one direct turn with the Goal and command-wake turns in the same session (read-only; `~/.openclaw/workspace/openai-route-trial/compare.json` on Haven).

| Turn | OpenAI attempt | Result |
|---|---|---|
| Direct, 01:14:07 UTC | `openai/gpt-6.2-sol` on the Codex runtime | Success |
| Goal follow-up, 01:14:34 UTC | `openai/gpt-6.2-sol`, rejected before any request | `No route-compatible authentication source is configured for openai`; Grok ran the turn |
| Command wake, 01:03:23 UTC | Same | Same error; Grok ran the turn |

Cause: `agents.defaults.models["openai/*"].agentRuntime.id` is `openclaw`. That sends OpenAI turns to the OpenClaw runtime, but Haven's only OpenAI sign-in is a Codex OAuth profile. Direct turns work because the session picker sets a Codex runtime override for that session. Goal follow-ups and wakes do not keep that override.

Changes on Haven (Samuel ran each guarded command, 23 Nov; no Gateway restart):

1. `agents.entries.arc.models["openai/gpt-6.2-sol"].agentRuntime.id` = `codex` (01:50 UTC).
2. `agents.defaults.models["openai/*"].agentRuntime.id` changed from `openclaw` to `codex` (02:35 UTC). Arc wrote the `openclaw` value on 30 Oct during the Arc and RoboForge runtime migration. Exact `openclaw` pins for GPT-6 Astra, GPT-6 Luna, GPT-6.1 Sol and the Terra models remain.
3. `agents.entries.arc.model.fallbacks` = `["openai/gpt-6.1-sol", "xai/grok-4.7-build-fast"]` (03:11 UTC).

| Test (GPT-6.2 Sol) | After change | Result |
|---|---|---|
| Command-finish wake (background `sleep 20`) | 2 | Woke 24 s after finish; ran on Codex; no fallback. Pass. |
| Goal follow-up | 2 | Still rejected before any request: same error. Grok ran the turn. |
| Goal follow-up on GPT-6.1 Sol (OpenClaw runtime, OAuth) | 2 | Both turns on OpenAI. Pass. |
| Goal follow-up | 3 | 6.2 Sol rejected; fell back to GPT-6.1 Sol, not Grok. Pass for the workaround. |

The remaining Goal failure matches open upstream issue [openclaw#202519](https://github.com/openclaw/openclaw/issues/202519): a queued Goal turn fails OpenAI route selection right after a successful Codex turn. Remove change 3 when an OpenClaw release fixes that issue, then rerun the Goal test.

### RoboForge 7-day sample (c235hc Team Gateway)

RoboForge wrote `~/.openclaw/workspace/persistence-trial/measure.mjs` in its own workspace. Rerun: `node ~/.openclaw/workspace/persistence-trial/measure.mjs <startZ> <endZ> <out.json>`.

| Window (UTC) | Sessions active | Goal set | Turns | Gaps over 15 min | Person | Schedule | Command wake | Goal nudge | Unknown | CI rerun / watch / dispatch |
|---|---|---|---|---|---|---|---|---|---|---|
| 16 Nov 01:23 - 23 Nov 01:23 | 90 of 96 | 12 | 1,307 | 185 | 114 | 12 | 1 | 0 | 58 | 0 / 141 / 0 |

No history reads failed. The two longest open gaps (about 25.7 h each, the restore test #1459 and the client-box slots #1575) both ended with a person message.
