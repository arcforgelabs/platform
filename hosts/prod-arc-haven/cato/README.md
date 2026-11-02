# Haven: Cato coordinator

Related: [platform#127](https://github.com/arcforgelabs/platform/issues/127).

**Source prepared. Not installed. Board cutover remains blocked by live gates.**

## Live state (2 November 2026)

**Live Cato differs from config.patch.json.** Samuel gave Cato full tools again on 2 November 2026 (thread message, 10:52 UTC).
Reason: on 2026.10.9, delegated agents inherit the requester's tool limits, so the restricted Cato blocked its workers.
Until 2026.10.10 brings tool delegation, Cato has soft guardrails only (instructions), not the hard allow and deny lists below.
config.patch.json and check-policy.mjs stay as the target for 2026.10.10. They are not a record of the live config.

Observed on Haven, `openclaw sandbox explain --agent cato` (2026.10.9, run by Samuel, 10:54 UTC): mode off, runtime direct,
workspace `/home/deploy/.openclaw/workspace-cato`. The default sandbox tool list prints but has no effect without a sandbox.
The Skill Workshop runs in "auto" mode: a background review created the learned skill session-execution-check in a Cato chat.

Next: on 2026.10.10, restore the allow and deny lists, use tool delegation for the workers, and run the live gates below.

## Owner and authority

Platform owns the config-in-code target for Haven under issue #127. The existing customer role is not a safe Haven deployment path.
The host-operations repository owns Haven's package/supervisor lifecycle. This change does not update that lifecycle or install a package.
The deployment owner must use the supported OpenClaw operator tool for all agent/config/bootstrap changes. Do not write live config files.

Samuel approved this build at 15:49 Adelaide on 2 November 2026. The source decision is Home message e761c4f1-73b5-4138-990d-6bff85bcbe12.
The exact Claude verdict accepts the design with F1/F2 corrections. F2 permits sends and steering across eligible Arc/RoboForge sessions.
Do not open another issue or change the existing #127 body. Record this scoped deploy as a comment on #127, as Samuel requested.
Repository policy requires source review/merge before promotion. This source is not permission to bypass that gate.

## Files and settings

- config.patch.json owns the Cato entry and a baseline-specific operator patch. It is not a full configuration.
- workspace contains clean, code-free bootstrap. TOOLS.md must receive real verified routes before delegation.
- check-policy.mjs tests the installed stock schema and canonical policy pipeline without a Gateway call.

No model/provider/auth block is copied. Cato inherits the existing default primary/fallback path.
The current tested model set is openai/gpt-6.1-sol and xai/grok-4.7. Exact model rows force OpenClaw runtime and Code Mode off.
modelPolicy prevents another model selection before its runtime boundary is tested. A changed default model needs revalidation.
No cwd, worktree, project root or credential copy exists. Heartbeat is explicitly zero. Skills are empty.
The message tool is deliberately not denied before T3. If safe, deny it and repeat the inventory test.
If the dock requires message and cannot meet T1, stop. Do not silently broaden the surface.

## Merge-preserving promotion

1. Read fresh config and keep its revision/hash privately through the operator tool.
2. Confirm global allow is arc/roboforge, Arc send is roboforge, and RoboForge send is arc.
3. If any list differs, rebase the candidate by union. Preserve all existing destinations and unrelated fields.
4. Validate the complete merged config through the supported operator tool. A fragment test is not that validation.
5. Use config.patch with its current hash and only the documented replacement paths for these three arrays.
6. Inspect reloadKind. Prefer supported hot reload. Never restart through exec or while an active turn needs this Gateway.
7. Use agents.files helpers through the operator tool for bootstrap promotion. Do not copy historical workspaces or SOUL files.
8. Verify runtime, effective models, heartbeat, auth inheritance, and unchanged Arc/RoboForge settings from fresh reads.

Required replacement paths: agents.entries.arc.tools.agentToAgent.send; agents.entries.roboforge.tools.agentToAgent.send; tools.agentToAgent.allow.
No other arrays may be replaced. Cato is a new entry; do not replace the roster or the full config.

Create independent Arc/RoboForge lanes through operator sessions.create. Omit parentSessionKey and fork.
Verify agent identity and Samuel ownership. Record returned keys in TOOLS.md through the maintained source and operator file helper.
Create Cato with agentId cato and surface plugin-dock. Verify agentId cato, isDock true, ordinary OpenClaw runtime and no project binding.
Never relabel or reset the old Arc dock.

## Live gates

| Gate | Required evidence | Current result |
| --- | --- | --- |
| T1 | Fresh dock model-offered inventory exactly sessions_send and ask_user; repeat primary/fallback | Not run |
| T2 | Tool-search-enabled isolated stock policy denies dispatchers; existing live inventory also excludes them | Offline pipeline passed; live pending |
| T3 | Actual dock reply tool presence, visible reply and whether message is needed | Not run |
| T4 | If heartbeat on, inspect response tool only; no extra work tools | Candidate off; live N/A unconfirmed |
| T5 | ask_user offered, actual card submitted, rendered/answered tracked separately | Not run |
| T6 | Harmless designated Samuel-owned Arc fixture accepts mode steer | Not run; accepted behaviour, not a pass/failure |
| T7 | Independent lane spawns harmless child, retains lane tools, owns collection and returns summary | Not run |

Also test file, shell, web, UI, plugin, MCP, config, ring-zero, source, history, memory, board-read and spawn exclusions.
Use absence and safe denial evidence, not destructive probes. Test allowed destination sends and replies to both lanes.
Test forbidden agent/incognito routes, approval provenance, source-bearing reply limits, review attribution and timeout reconciliation.
No exact-key ACL or content firewall is claimed. sessions_send still exposes steer/watch arguments.
No watch or proactive automation is requested. No unrelated live session may receive a probe.
Document which reply paths, model fallbacks, truncation/timeout and outage cases actually ran. Untested is not pass.
No restart is needed merely to claim a resume test. Reopening the same saved dock is a separate persistence check.

## Board cutover and rollback

Board: board-0f25287c-07d0-43fd-94f3-38ce7602d019.
Old reference: agent:arc:dashboard:037c0584-7aae-4fa4-8f95-48e5b2a23605.

Snapshot all board state before tests. After required gates pass, re-read and compare the saved reference for concurrent change.
Call supported workboard.sessionsBoard.update with patch containing agentSessionKey only, using the actual returned Cato dock key.
Verify fresh board state, unchanged rules/scope/pins and the actual reopened dock. Preserve the old Arc conversation intact.
The LLM does not wake when deterministic board facts change. Board ownership is not agent identity.

Rollback only the saved reference to the old key. Reconcile admitted work before removal of Cato/config messaging additions.
Revert only the added cato membership and entry through the operator tool. Preserve any later unrelated settings and all histories.
No database restore, archive, reset, delete or service restart forms part of this rollback.

## Offline proof

Run from the repository root:

~~~text
node hosts/prod-arc-haven/cato/check-policy.mjs /home/deploy/.npm-global/lib/node_modules/openclaw
~~~

This test parses a synthetic whole test config, not Haven's private full candidate.
It proves dispatchers are denied after runtime allow merging, and reproduces the allow-only leak as a negative control.
It uses release-specific internal exports and refuses another release. It does not prove actual final model tool assembly.
