# Haven native Agent Guidance — source only

**Off; not deployed.** Scope: Arc on Haven and its OpenClaw-managed X Forge
sessions after the existing owner’s main migration. No customers, RoboForge,
standalone applications, provider writes, new grants/spend or restarts.

## Source and missing deployment owner

[Residual safeguards](../../../docs/operations/agent-safeguards.md) are the
Platform-owned policy source. Copy those exact bytes as `instructions.md` to
`/etc/arcforge/agent-guidance/arc`; never point the plugin at a writable checkout.
Use root:root 0755 directories and a root:root 0644 file, with **every ancestor**
root-owned, non-agent-writable and unlinked. No symbolic/hard links, ACL allowing
agent writes, or agent-controlled mount replacement. Guidance contains no secrets.

**Blocked: no admitted Haven protected-file deployment owner was found.** The
customer role explicitly excludes Haven; its golden tasks stop/write/start and
change unrelated settings. Maintenance/team controllers fix other hosts
(prod-arc-maint-01 / prod-arc-haven-02), not this prod-arc-haven. Existing Haven
memory/systemd source directories also do not install files. Do not repoint those
roles, use arbitrary sudo, add a service/watcher/installer, or invent a controller.
The migration/host owner must identify an admitted protected-file placement route
before activation. If that owner supports ordinary Ansible file/copy, use those
modules with the ownership above and this single source; no config merge engine.
Until then this is policy source plus a gated runbook, not deployable automation.

## Versioned native configuration

`config.patch.json` is a **dormant main-schema fragment**, not an activation
command: enabled and both permissions are false. Do not apply it to current beta.
It selects only exact ID `arc`, one append file, and no other plugin settings.

- Qualified beta: 2026.11.5-beta.1, commit
  `bc061f935bfd79ad09e3e98c6df9f2e8f1e28bea`; hook is `allowPromptInjection`.
- Observed main: `08f98e29e816fb199b51e3c5c16e643f33fc55a5`; hook is
  `allowPromptModification`. Both also require `allowConversationAccess`.
- [Main contract](https://github.com/openclaw/openclaw/blob/08f98e29e816fb199b51e3c5c16e643f33fc55a5/docs/plugins/agent-guidance.md)
  and [beta contract](https://github.com/openclaw/openclaw/blob/v2026.11.5-beta.1/docs/plugins/agent-guidance.md).
  These are observations, not the migration owner’s build pin. Recheck the actual
  activated build’s schema; never install both permission spellings as a hedge.

## Existing sources and consumer gates

9 November qualification (inventory, not activation):

- Haven package `/home/deploy/.npm-global/lib/node_modules/openclaw` and X Forge
  node package under `/home/samuelrodda/.local/share/openclaw-cli/tools/node-v24.22.1/`
  reported the same beta build. Bundled Agent Guidance was disabled/unconfigured.
- Arc workspace `/home/deploy/.openclaw/workspace/AGENTS.md` and repository
  AGENTS callers still refer to Tools `docs/AGENTS.shared.md`. Tools migration
  base `fd822483ff91324cbb2bf3b6937cabe22c229fbc` also owns the old global rules
  at `metatools/global-instructions/config/global-instructions.json`. Preserve
  immutable source/history, not a permanent Tools shared owner.
- Skill roots: workspace `skills`, personal `/home/deploy/.agents/skills`, managed
  `/home/deploy/.openclaw/skills`, Arc Workshop, and configured extra
  `/home/deploy/repos/arc-forge-gateway-skills/components/skills`. Nine selected
  existing workspace skills were visible; team-handoff, beam, agent-transcript
  and session-viewer were absent. Workspace crabbox shadows its extra-root copy.
  Native discovery is not proof of bundle integrity or runtime resource delivery.
- Parent owns coordinated removal of obsolete shared-workflow pointers/duplicates
  and reconciliation of same-name skills at their real source roots. Preserve
  repository safeguards, Arc-private conventions and the Arc-only 49-choice
  record; its retained immutable source SHA-256 is
  `e4fa6e108b6842ffb9471432f1d0c2c18eb30391394ecd3a9bb15cc00089d05a`.
  Do not copy full core AGENTS, personas or other agents’ private files here.
- X Forge managed sessions retain their Gateway source owner. No duplicate
  workstation policy/skill tree, standalone CLI globals or node restart is needed.
  Prove actual Codex/Claude/worker transport and supporting-resource reads for
  whichever managed runtimes are included; binary presence is not acceptance.

## Admitted activation sequence (parent/host owner; not executed)

1. Independent review, required exact-head CI, merged source and linked Deploy
   record first. Existing migration owner supplies actual main build/readiness,
   supervisor route, recovery custody and rollback compatibility for Haven/node.
   No competing update, restore or restart. Reconcile consumers above together;
   stage cross-repository consumers explicitly rather than claim global cutover.
2. The admitted host owner places exact merged policy bytes and keeps known-good
   prior bytes under operator control, **outside the contribution directory**.
   Verify ownership, ACLs, links and all ancestors, then compare source/deployed
   `sha256sum`; runtime UID must read but not write/replace. Stop if no owner.
3. Through Haven’s supported OpenClaw control tool, inspect
   `config.schema.lookup` for `plugins.entries.agent-guidance` and `plugins.allow`,
   then `config.get` for a fresh snapshot/hash. Preserve unrelated entries, hooks
   and SecretRefs. Stop on an existing conflicting guidance entry. Prepare the
   fragment with enabled and the two **actual-build** hook permissions true.
   If `plugins.allow` exists, add `agent-guidance` while retaining every entry;
   do not create a restrictive allowlist when absent. Validate the candidate;
   apply a targeted native `config.patch` with the observed baseHash and explicit
   array-replacement acknowledgment if required by its schema. Never replace
   the whole config/plugins object or hand-edit openclaw.json. Inspect the native
   lifecycle plan first: if it requires restart or refuses admission, stop and
   return that gate to the existing maintenance owner. No force/retry workaround.
4. Native diagnostics/refresh, only after admission:

   ```sh
   openclaw plugins info agent-guidance --json
   openclaw plugins reload agent-guidance
   openclaw plugins info agent-guidance --json
   openclaw skills list --agent arc --json
   ```

   Use the current lifecycle owner; inspect plugin-change/drain requirements in
   [maintenance](../../../docs/operations/openclaw-maintenance.md) before reload.
   A CLI receipt alone is not proof the running Gateway uses the new contribution.
5. Fresh read-only Arc/Haven and managed X Forge sessions must do useful work
   without pasted policy: record build/runtime/host/session, source hash, actual
   guidance behavior and native skill plus companion-resource read receipts.
   Confirm no stale Tools override and Arc-only selection through scoped config/
   instrumentation, not other agents’ private prompts. No automatic transcript
   upload/publication. Record absent runtimes/resources as untested. Close Deploy
   only after acceptance; source merge and discovery alone do not close delivery.

## Runnable offline source check

From the repository root, using the inspected stock beta plugin:

```sh
node --check hosts/prod-arc-haven/agent-guidance/check-source.mjs
node hosts/prod-arc-haven/agent-guidance/check-source.mjs /home/deploy/.npm-global/lib/node_modules/openclaw/dist/extensions/agent-guidance/index.js
git diff --check
sha256sum docs/operations/agent-safeguards.md
```

The fixture checks this payload’s dormant scope and exact native contribution,
prints its byte count/hash and elapsed time, and removes only its temporary
fixture directory. It never registers with a running Gateway or writes config.
The supplied plugin path identifies the implementation tested: the installed beta
fixture does not certify main’s outer hook schema, live permissions or acceptance.

## Refresh, failure and recovery

Files load once at registration: edits alone do nothing; there is no watcher or
remote fetch. Reload affects subsequent turns, including existing conversations;
there is no session pinning or erasure of old prompts. Drain when stability needs it.
Files must be nonempty UTF-8, unlinked regular files, <=16 KiB each; 1–8 files and
<=64 KiB total including separators. This source uses one append file.

A failed registration/reload can leave OpenClaw running **without guidance**; the
previous contribution is not guaranteed to survive. Pause dependent work, inspect
native diagnostics, have the admitted host owner restore known-good bytes, reload
and verify plugin **and fresh behavior** before resuming. Native plugin recovery
does not restore external file bytes. If disable is needed, use the admitted native
`openclaw plugins disable agent-guidance` lifecycle; re-enable only after repair
with `openclaw plugins enable agent-guidance`. Inspect config/readiness after any
uncertain effect before retrying. Never rewind databases/config/credentials or
restart as a recovery shortcut. The plugin is not a fail-closed security gate.
