# Platform PR workflow

Platform uses the OpenClaw native engine instead of the Python port.
Independent review, required CI, credentials, writer authority and runtime admission remain required.
A source merge does not deploy this tool or change infrastructure.

## Source

- Engine: upstream [7433a587](https://github.com/openclaw/openclaw/tree/7433a587a800e8089a93f202eeaa844afbadc373/scripts/pr-lib), inspected on 4 December 2026.
- Previous pin: [5fecd066](https://github.com/openclaw/openclaw/tree/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/scripts/pr-lib). The repository submodule stays at this pin.
- [Source inventory](pr-tooling-source.json) records copied files and their upstream and local hashes.
- [Service patch](pr-tooling-platform.patch) records executable changes after name changes. The source inventory records regenerated data files.
- The [maintainer skill](../../.agents/skills/platform-pr-maintainer/SKILL.md) owns source delivery.
- The [upstream guide](https://github.com/openclaw/openclaw/blob/7433a587a800e8089a93f202eeaa844afbadc373/docs/reference/scripts/pr-tooling.md) owns correction and recovery contracts.

The inspected upstream engine lists 3,167 dependency paths.
Most paths belong to OpenClaw runtime allocation and product checks.
Platform copies the supported script closure instead of those product services.
The upstream review validator stays unchanged.

## Necessary differences

Platform owns each difference below.
Retire each adapter when upstream supplies the same repository-independent contract.

| Owner | Difference and reason |
| --- | --- |
| Repository names | Use the actual repository, organization, SecOps team and three Platform status contexts. |
| `worktree-provision.mjs`, `worktree.sh` | Use native Git under the upstream operation lock. Platform has no runtime allocation registry. Source review must not open Gateway databases. |
| `scripts/lib/plain-gh.{mjs,sh}` | Use native GitHub CLI for ordinary private reads. Protected writes and writer-specific reads use stock Octopool with `OCTOPOOL_NO_FALLBACK=1`. The writer keeps its credential and policy checks. |
| `scripts/pr` | Default to upstream completed hosted evidence because Platform disables auto-merge. Refuse all legacy records before a new PR operation. |
| `scripts/pr`, `materialize-dependencies.mjs`, package files | Freeze only tool dependencies. Export and verify the manifest and lockfile. Disable install scripts. Preserve upstream cache custody. |
| `dependency-inputs.json`, `wrapper-components.txt` | Bind the actual Platform closure. Keep conservative cache identity instead of the upstream product audit. |
| `verify-pr-hosted-gates.mts` | Omit upstream scheduled Testboxes and patch-ID reuse. Require selected-head CI, its workflow path and PR identity. Read literal Git paths with NUL separators. |
| `review-transition-state.mjs` | Validate submodule pins as gitlinks. Accept clean endpoint pins and empty uninitialized directories. Refuse local data and other pins. |
| `gates.sh` | Refuse local product builds, remote providers and release dispatch. These services do not exist here. |
| Skill and references | Use Platform owners, proof commands and deployment rules. Link upstream-only references at the inspected commit. |
| `common.sh` | Preserve all ignored contents during ordinary cleanup. The original owner must select their removal. Finalized-task inventory keeps its native role. |
| `watch-pr-ci.mts`, `watch-pr-ci-rollup.mts` | Accept runner ID zero for unassigned queued aliases. Keep positive executed IDs. Collect REST checks per suite. |
| `push.sh`, `correction-continuation.mjs` | Ordinary PR commits need no signatures. Keep proof-only producer checks, exact receipts, source identity and protected writer admission. Refuse GraphQL changes that cannot preserve file modes or ancestry. |
| `merge-rest.mjs` | Read required-check results independently of optional jobs. Preserve suite identity and freshness checks. |
| `merge-prior-ci.mjs` | Require resolved threads for admin CI admission. Unknown classic policy cannot grant a thread bypass. |
| Tests and CI | Retain upstream native tests. Add adapter tests and Node 24 setup. Fixtures use no credentials or providers. |

Keep `OPENCLAW_*` variables and `refs/openclaw/*` as upstream engine interfaces.
They do not describe repository ownership.
The tool package contains no OpenClaw runtime build.

## Activate the workflow

This workflow runs from reviewed repository source.
It has no production daemon, gateway role installer or separate release service.
GitHub loads the merged CI workflow for new runs.
Use the native entrypoint from current trusted main for new PR work.
Do not use an old checkout’s Python entrypoint.
Do not replace another session’s checkout or active PR records.

The operator host needs Git, Node 24, pnpm, jq, ripgrep, native `gh` and Python 3. Protected GitHub operations and observations tied to their writer also need stock Octopool.
The native wrapper verifies and materializes its frozen dependency closure.
Keep package install scripts disabled.
No provider credentials or infrastructure deployment belong to this activation.
A separate gateway role run would install unrelated code, not this workflow.

### Windows preflight

From PowerShell at the checkout root, check native GitHub access and the protected writer route.

```powershell
node scripts/github-alignment/preflight.mjs
```

For PR listings, diffs, issue inspection and CI investigation, check only private GitHub access.

```powershell
node scripts/github-alignment/preflight.mjs --read-only
node scripts/pr-lib/github.mjs read pr list --repo arcforgelabs/platform --json number,title,state
```

The read commands use native `gh` from PATH or the executable pinned in `OCTOPOOL_GH_PATH` by the Octopool shim. If you run GitHub CLI commands directly from a shell with the shim, use the native executable. In PowerShell, invoke it with `& $env:OCTOPOOL_GH_PATH`. To set up the writer on Windows, verify the [Octopool release archive](https://github.com/openclaw/octopool/releases) against its published checksum, put `octopool.exe` on PATH and run `octopool login --server https://octopool.arcforge.au --pool maintainers`.

The full check distinguishes a missing Octopool executable, a rejected caller token and a rewrite policy failure. It verifies the protected GitHub identity with a read-only request. Each protected operation still checks the policy and GitHub evaluates the actual write permission. A failed writer check leaves the ordinary inspection commands available.

Run `scripts/pr workspace <pr>` in Git Bash for the local workspace check. Use WSL with Linux Git, Node, GitHub CLI and Octopool for review initialization, preparation and merge. Those commands require the POSIX process group that owns the operation lock and waits for GitHub children to finish.

Run `./scripts/github-alignment/test-pr-windows.ps1` in PowerShell to verify the trusted checkout handoff and the early refusal to land from native Windows.

Verify `scripts/pr workspace <pr>` before initialization.
Verify `scripts/pr ls` on the operator host.
Then use the ordinary protected sequence below for authorized PR work.
An identity read with the capability header proves client negotiation only.
Only a completed native merge proves live acceptance of that operation.
Preserve legacy records until their original owner completes reconciliation.

## Ordinary protected landing

First qualify the installed protected client for the upstream `merge-async-v1` contract.
Private reads and protected writes use different admitted routes.
A synthetic test does not prove live writer authority or remote admission.
Do not remove the capability header or change transport after a refusal.

Use trusted wrapper source, never the PR's wrapper.
Check physical paths before initialization.
Do not move a shared worktree directory to fit the tool.

```sh
scripts/pr workspace "$PR"
scripts/pr review-init "$PR"
scripts/pr review-checkout-main "$PR"
scripts/pr review-checkout-pr "$PR"
scripts/pr review-artifacts-init "$PR"
# Complete the actual independent review in the reported .local/review.json.
scripts/pr review-validate-artifacts "$PR"
env -u OPENCLAW_PR_GATES_REMOTE OPENCLAW_TESTBOX=1 scripts/pr prepare-run "$PR"
scripts/pr merge-run "$PR"
```

Use `READY FOR /prepare-pr` only when the real review supports it.
Upstream rejects READY with BLOCKER or IMPORTANT findings.
Risk acceptance does not change another reviewer's verdict.
Keep unresolved findings and failed proof truthful.
Use correction stages when the incoming review needs work.

Preparation requires completed CI evidence for the selected head.
A patch ID does not replace that evidence.
Merge rechecks the head, required checks, review state and writer admission.
Source bindings, process locks, merge outcomes and recovery follow upstream.
A refusal does not permit another writer or transport.
Verify remote merge, landed content and main ancestry.
Retain the original outcome after a lost response.
Ordinary cleanup preserves ignored files, including workflow artifacts.
Use the existing inventory route when the original owner selects those files for cleanup.

## Service limits

Platform has no upstream local build, scheduled Testbox, Crabbox gate or release-dispatch service.
Unsupported gate selectors fail before PR reads or preparation locks.
`--auto-merge` is not an enabled Platform service.
Do not enable it or change repository rules for this migration.
The upstream inherited-CI implementation remains in source.
Its evidence, security and writer checks still apply.
Credential-free tests do not establish its live admission.
Do not use a legacy REST command to work around a native refusal.

## Migration

Python-port records live at `platform-pr/<PR>` under the common Git directory.
Native artifacts live under the native worktree's `.local` directory.
The records are not interchangeable.
The native entrypoint refuses mutation when any legacy record directory exists for that PR.
It does not rename, delete, convert or approve these records.

The original owner must reconcile remote state and uncertain effects before migration.
That owner must finish old operations before it retires the legacy namespace.
Preserve necessary evidence and live worktrees.
Never run both engines for one PR at the same time.
Never restart an uncertain operation under another checkout or lock namespace.

After safe legacy closeout, initialize the native workspace.
Carry the actual review report forward as evidence.
Never manufacture READY from an accepted risk or a failed review.
The native review must describe the exact candidate and its real findings.
PR #2032 remains separate.
This migration does not edit its source or review.
No reset, purge, provider write or hardware approval belongs to this task.

## Proof and limits

Focused tests use real Git and credential-free fixtures.
They cover review rules, correction evidence, dependency custody, worktrees, legacy refusal and protected transport.
The first independent review found five issues.
The repairs cover unavailable proof commands, asynchronous request accounting, ignored data, exact-head CI and runner ID zero.
Later reviews found guard-name, gitlink, literal-path, REST-suite, thread, publication-type and workflow-identity defects.
Focused tests cover each repair.
Fixtures do not prove live merge acceptance or installed fleet behavior.
Independent review and exact-head PR CI remain required before landing.
