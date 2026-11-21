# Coordinator

Wake one existing OpenClaw coordinator session when a tracked worker's ordinary
run settles, even when the worker stopped with work incomplete. This is a run
signal, not a Workboard status change or evidence that the work is done. There
is no timer, tool, public endpoint, private SDK import, or automation job.

## Opt in

Default off. Configure the plugin only after the exact dashboard sessions exist.
Use each session's canonical `sessionKey` and current `sessionId` (from the
Gateway's session list). Configure one coordinator and 1–16 distinct workers;
no aliases, globs, incognito sessions, or worker entry for the coordinator.
Examples below are synthetic:

```json
{
  "plugins": {
    "entries": {
      "arcforgelabs-coordinator": {
        "enabled": true,
        "config": {
          "coordinator": {
            "sessionKey": "agent:lead:dashboard:example-coordinator",
            "sessionId": "1b70617d-5c72-4ffd-a665-afa1922b0861"
          },
          "workers": [{
            "sessionKey": "agent:build:dashboard:example-worker",
            "sessionId": "ea9ac763-472d-4b95-91cb-db836df96369"
          }]
        }
      }
    }
  }
}
```

If the Gateway uses a plugin allowlist, also admit `arcforgelabs-coordinator`
through the normal operator workflow. To stop, disable the plugin. Review a
replacement session's ownership before opting it in with its new ID. The first
successful activation pins each session's lifecycle revision as well as its ID.
A reset that preserves the ID still invalidates the binding; opt in a new
session rather than clearing the binding. The plugin does not create or retarget
sessions to work around a reset or archive.

## What it does and does not authorize

Requires the public SDK surfaces from OpenClaw `2026.11.10-beta.1` or later;
the first draft was exercised on that release. The subscription requests only
lifecycle metadata. It requires a matching start observed by this plugin
instance and a final `executionSettled` `end` or `error`. It skips intermediate
attempts, yielded waits, superseded runs, stale generations and other sessions.
A run whose start the plugin missed (including an activation during the run)
is not reconstructed. The extension's own wake runs only in the excluded
coordinator session. The released lifecycle feed does not label every other
producer of an ordinary dashboard reply, so do not track worker sessions that
are also used as automation targets. For the same reason, the coordinator
must not send wake-driven follow-ups into any tracked worker session. A new
run has a new ID, so replay deduplication cannot break that loop. The
before-tool-call hook blocks native `sessions_send` from the coordinator to
itself or any tracked worker, including on ordinary turns. Supply the exact
canonical dashboard key of an untracked owner; label-only and shorthand
destinations are refused. Enforcement requires a host-supplied coordinator session key and no other hook rewriting the destination. This hook does not govern other tools.

The wake includes only the worker key, run ID and classified outcome, not
worker input, reply text, or errors. The host captures the destination's
existing session generation and rechecks its own permission and queue rules.
The extension neither sets a caller, delivery route, nor tool grant. The
coordinator decides whether existing work evidence justifies one authorized
follow-up to its existing owner in a session outside the tracked worker list.
It records the outstanding step before sending and checks for active work or
a prior attempt. It reports only a substantive result, a material blocker, or
a required human decision. A wake is not authorization to
send, merge, deploy, or change access. Confirm the coordinator's normal tool
and sharing policy independently before opt-in.

## Duplicate and crash behavior

The OpenClaw plugin-scoped durable keyed store atomically reserves the hash of
worker key, session ID and run ID before enqueue. There is no TTL or eviction:
a replay, including after a process restart, cannot reserve that occurrence
again. The ledger fails closed at 10,000 claims rather than silently allowing
old replays; inspect warnings and arrange a reviewed retention strategy before
reaching that limit. Generation bindings use a separate 1,024-entry fail-closed
namespace. Restoring older Gateway state or clearing the ledger also
restores or removes the corresponding dedupe history.

The ledger and native session queue are separate owners. A shutdown, reset,
refusal or crash after reservation but before admission can lose a wake; the
extension does not retry a claimed occurrence. This is at-most-once dispatch,
not exactly-once delivery. The normal queue handles a busy coordinator; accepted
work is not proof the turn completed or that a follow-up was delivered.

## Checks

```sh
npm ci
npm test
npm run build --if-present
```

Track acceptance and rollout separately in Platform [#1618](https://github.com/arcforgelabs/platform/issues/1618).
