# Haven: Git sign-in for the Gateway's own fetches

## Fault (26 Nov 2026)

New Arc chat sessions failed on their first reply, on every model. Old sessions
worked. Arc's Gateway log showed the cause:

```
managed worktree preparation  errorPhase=baseHydration
worktree prefetch failed: 49 missing objects for <new main>; check the promisor remote.
git fetch ... failed (exit code 128):
  fatal: could not read Username for 'https://github.com': No such device or address
```

A new session makes a managed worktree from the project's partial clone
(`blob:none`). When main has moved, OpenClaw (2026.11.10,
`src/agents/worktrees/object-hydration.ts`) fetches the missing objects from
the promisor remote **inside the Gateway process**. That process has no GitHub
variable: OpenClaw adds the agent's token (`GH_TOKEN`) only to exec commands.
The global helper `!gh auth git-credential` then finds no default `gh` login
(`~/.config/gh` does not exist), so Git asks for a user name and stops.

Old sessions keep their worktree, so they skip this step. Most likely, Arc's
own `git fetch` in exec commands (with `GH_TOKEN`) kept main's objects in the
shared clone before, which hid the gap (not proven). The 04:00 UTC unattended-upgrades
reboot on 26 Nov ended the running sessions, main then moved twice, and the
first new session at 05:25 UTC needed a fetch that only the Gateway could make.

Evidence: three read-only checks Arc ran on Haven and reported in the project
thread "Fix new Arc sessions failing to reply". A fetch in a clean environment
failed (exit 128); the same fetch with `GH_CONFIG_DIR` set to Arc's managed
GitHub profile passed (exit 0).

## Fix

`managed-repo-github-auth.sh` adds a repository-local credential helper to the
managed project repositories under `~/.openclaw/projects/` whose origin is a
named GitHub repository (`REPOS`, default `arcforgelabs/platform`, Arc's
project). Other repositories, and other agents' projects, never get Arc's
sign-in. The helper finds Arc's managed GitHub profile at run
time (`~/.openclaw/credentials/github/agents/<sha256(agent id)>/*/hosts.yml`)
and runs `gh auth git-credential` with that `GH_CONFIG_DIR`.

- No token and no profile name is written to git or to this repo.
- A GitHub reconnect that renames the profile keeps working. The script stops
  unless the agent has exactly one managed profile, so it never guesses.
- Only those repositories change. The Gateway environment, the global Git
  config and other agents stay as they are. No restart is needed.
- The Gateway reads repository-local `credential.*` keys for this fetch
  (`withIsolatedWorktreeGitTransport` copies them), and the empty first value
  resets the global helper list.

The fetch uses Arc's GitHub identity, which Arc's commands already use.

## Run (Haven owner step, under a Deploy journal)

As the Gateway user `deploy`, from a checkout of reviewed main:

```
hosts/prod-arc-haven/git/managed-repo-github-auth.sh check   # read only
hosts/prod-arc-haven/git/managed-repo-github-auth.sh apply   # write, then verify
```

Each repository line ends `gateway-fetch=ok` when a clean-environment
`git ls-remote` with the Gateway service's `PATH` passes. It does not rebuild
OpenClaw's isolated transport config; the new-session test below covers that. Then open one new Arc
session and send one message. Undo: `git -C <repo> config --local --unset-all
credential.https://github.com.helper`.

A new managed project repository needs one more `apply`. Upstream OpenClaw
could pass the agent's GitHub profile to worktree hydration itself; that would
make this helper unnecessary.

## Proof

`test-managed-repo-github-auth.sh` builds a Haven-shaped home (global helper,
no default `gh` login, one managed profile) and uses the real `git` and `gh`
with a fake token. It checks: no sign-in before apply, `check` writes nothing,
a clean-environment `git credential fill` returns the agent token after apply,
no token or profile name lands in the repository config, apply is idempotent,
a repository outside `REPOS` is unchanged, a renamed profile still works, and
two profiles or none stop the script.

Independent review (a separate Claude reviewer) rebuilt the Gateway's isolated
transport config from upstream `withIsolatedWorktreeGitTransport` and
`quoteGitConfig`; a `credential fill` under that environment returned the
agent token. Its scope, multi-profile, `PATH` and variable-name findings are
fixed here.
