# Haven memory scope: saved notes only

Related: [platform#791](https://github.com/arcforgelabs/platform/issues/791).

**Source prepared; not applied.** Samuel selected native decision
haven_memory_scope = Saved notes only (Recommended), 5 November 2026.

## One owner and two notes-only policy fields

config.patch.json is the machine-readable target for Haven. It sets
memory.search.sources to ["memory"] and rememberAcrossConversations to false.
The second field is required: Haven has it true, which adds sessions back to
indexed sources even with a notes-only array. This is stock 2026.10.10 behaviour,
not a platform wrapper. The [release-matched reference](https://github.com/openclaw/openclaw/blob/v2026.10.10/docs/reference/memory-config.md)
places these settings under top-level memory.search. It does not replace the whole memory
configuration or touch the embedding provider/model/key, cold-storage policy,
agent roster, authentication, history, transcript files or database rows.
Saved notes are the only target for memory search; transcript text is excluded.
Changing indexed sources can pause vector search until a source-matched rebuild
is separately authorised and completed. Explicit chat history reads remain
available and may legitimately restore an old chat. No rebuild, deletion or index
cleanup is performed by this source change.
The activation acceptance below must not claim notes retrieval is restored merely
because the configuration reload succeeded.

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
3. Before patching, inspect fresh global and per-agent sources and
   rememberAcrossConversations. This candidate assumes no agent policy override.
   If an override includes sessions or enables cross-conversation recall, STOP
   and rebase the scoped source/approval; do not silently widen
   this patch. Preserve unrelated settings and SecretRefs. Validate the merged
   candidate with the control tool before saving.
4. Check the reload plan/receipt. Stock 2026.10.10 registers memory.search as a
   hot service-reload prefix: the memory-index service may reload, without an
   inherent whole-Gateway restart. Do not promise that a compound change is hot.
   If it asks for restart or application fails, STOP and return that gate; do
   not force a restart, change auth/models, or run a rebuild as a workaround.
5. Fresh-read the applied revision and effective sources for all configured
   agents (resolved indexed sources as well as search sources). Confirm unchanged
   coldStorage/history and record transition UTC. This source change can invalidate
   the vector index identity (stock memory-config reference lines121-127); no
   automatic rebuild is assumed. Inspect identity through a supported read-only
   status surface, not an indexing flag disguised as a status check.
6. If identity is mismatched or notes recall unavailable, STOP at a separate
   rebuild authority/budget gate. This task does not authorise a rebuild. Only
   after explicit approval may the operator run the maintained stock notes-only
   rebuild for each intended agent, one writer at a time, then verify source-
   matched identity and one bounded successful notes search. Do not rebuild a
   sessions-inclusive index or infer success from a config/reload receipt.
   Until that gate is cleared, label notes retrieval unavailable rather than
   restored. Home owns this gate and the following 24-hour validation path.

The existing customer Ansible role is NOT a Haven apply route. Its recommended-setup.yml
stops/writes/starts a Gateway and sets unrelated customer sandbox/auth settings.
Do not point platform-customer-gateway at Haven, run the full role here, or edit
~/.openclaw/openclaw.json by hand. This task does not grant protected merge,
platform apply, restart, or break-glass authority.

## Guard and proof

The customer role keeps session-memory defaults when cold storage is off.
A shared assertion rejects cold storage with global or per-agent session
sources, including those implied by rememberAcrossConversations and its personal
DM-scope default. It runs before a recommended setup write and in read-only checks.yml;
legacy agents.list configurations fail closed for migration rather than bypassing
per-agent checks.
Its memory-scope tag reads only the saved config, without calling OpenClaw.
No config content or secret values are logged. Existing customer deployments
are not changed by this source preparation.

Run the focused synthetic guard test from the repo root (Ansible required):

~~~text
python3 ansible/roles/openclaw-gateway/tests/test-memory-scope.py
~~~

It checks the two-field patch boundary, explicit and implied sources, DM/binding
defaults, per-agent overrides and refusal of retired rosters. It also
checks that the source file is unchanged and secret fixture text is not logged.
The earlier guard accepted implicit sessions; the expanded regression fails
there for that reason. experimental.sessionMemory is deliberately preserved:
on 2026.10.10 it permits sessions in the configured array but does not itself
add sessions to a ["memory"] array when rememberAcrossConversations is false.
The shared guard has no test-only production hooks.

## Acceptance and way back

For at least 24 hours after application, confirm no memory catch-up restores,
including a naturally occurring catch-up and cooldown-expiry period. Explicit
old-chat restores are allowed. With only two cold archives left at diagnosis,
quiet warnings alone are weak evidence: establish catch-up coverage without
forcing a restart/reindex/cold read. Keep SQLite timing, event-loop and reply
publication evidence together if reply failures recur; restore load is not a
proved explanation for every earlier failure. No corruption was established.

Rollback, only if authorised, restores the two prior memory policy values through
a fresh control-tool patch and hash. It reintroduces transcript indexing and its
cold-restore risk. It never restores a database snapshot or changes cold storage.
