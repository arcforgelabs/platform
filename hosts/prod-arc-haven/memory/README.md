# Haven memory scope: saved notes only

Related: [platform#791](https://github.com/arcforgelabs/platform/issues/791).

**Source prepared; not applied.** Samuel selected native decision
haven_memory_scope = Saved notes only (Recommended), 5 November 2026.

## One owner and one changed field

config.patch.json is the machine-readable target for Haven. It replaces only
memory.search.sources with ["memory"]. It does not replace the whole memory
configuration or touch the embedding provider/model/key, cold-storage policy,
agent roster, authentication, history, transcript files or database rows.
Saved memory notes remain searchable; chat transcript text is excluded from
memory indexing/search. Explicit chat history reads remain available and may
legitimately restore an old chat. No reindex, deletion or index cleanup is part
of this change.

There was no machine-readable Haven memory deployment owner before this patch:
infrastructure's environments/prod-arc-haven/manifest.yaml records historical
commands in state.notes. Those notes are not an apply engine. Platform already
owns Haven config-in-code patches under hosts/prod-arc-haven (the Cato target
is separate). This patch does not install a second deployment system.

## Promotion route and authority gate

1. Obtain independent source review and merge the scoped PRs after Samuel's
   required review/merge gate. Record the application as a Deploy record
   linked from #791; docs/tracking.md applies. A selection is not an application
   receipt and no production effect follows merely from merging this directory.
2. The Home operator uses the supported OpenClaw control tool on Haven:
   config.schema.lookup for memory.search, then config.get for a fresh complete
   snapshot/hash. Send config.patch with this JSON fragment as raw, that hash as
   baseHash, and replacePaths: ["memory.search.sources"]. This explicitly confirms
   removal of the old array entry; do not append/deduplicate it with the old array.
   Use the actual control tool's current schema, not a shell/CLI approximation.
3. Before patching, inspect the fresh effective global and per-agent sources.
   This candidate assumes no agent source override. If an override now includes
   sessions, STOP and rebase the scoped source/approval; do not silently widen
   this patch. Preserve unrelated settings and SecretRefs. Validate the merged
   candidate with the control tool before saving.
4. Check the reload plan/receipt. Stock 2026.10.10 registers memory.search as a
   hot service-reload prefix: the memory-index service may reload, without an
   inherent whole-Gateway restart. Do not promise that a compound change is hot.
   If it asks for restart or application fails, STOP and return that gate; do
   not force a restart, change auth/models, or run a rebuild as a workaround.
5. Fresh-read the applied revision and effective sources for all configured
   agents. Confirm unchanged coldStorage and history settings and record the
   transition UTC. Home owns the following 24-hour validation/completion path.

The existing customer Ansible role is NOT a Haven apply route. Its golden.yml
stops/writes/starts a Gateway and sets unrelated customer sandbox/auth settings.
Do not point platform-customer-gateway at Haven, run the full role here, or edit
~/.openclaw/openclaw.json by hand. This task does not grant protected merge,
platform apply, restart, or break-glass authority.

## Guard and proof

The customer role keeps session-memory defaults when cold storage is off.
A shared assertion rejects cold storage with global or per-agent session
sources, both before a golden write and in read-only checks.yml acceptance.
Its memory-scope tag reads only the saved config, without calling OpenClaw.
No config content or secret values are logged. Existing customer deployments
are not changed by this source preparation.

Run the focused synthetic guard test from the repo root (Ansible required):

~~~text
python3 ansible/roles/openclaw-gateway/tests/test-memory-scope.py
~~~

It checks the patch boundary plus accepted notes/cold and sessions/no-cold
configurations, rejects both global and agent-override combinations, and
checks that the source file is unchanged and secret fixture text is not logged.
The original checks.yml accepted the two unsafe configurations; this test must
fail there for that reason. The shared guard has no test-only production hooks.

## Acceptance and way back

For at least 24 hours after application, confirm no memory catch-up restores,
including a naturally occurring catch-up and cooldown-expiry period. Explicit
old-chat restores are allowed. With only two cold archives left at diagnosis,
quiet warnings alone are weak evidence: establish catch-up coverage without
forcing a restart/reindex/cold read. Keep SQLite timing, event-loop and reply
publication evidence together if reply failures recur; restore load is not a
proved explanation for every earlier failure. No corruption was established.

Rollback, only if authorised, changes memory.search.sources back through a fresh
control-tool patch and hash. It reintroduces transcript-memory indexing and its
cold-restore risk. It never restores a database snapshot or changes cold storage.
