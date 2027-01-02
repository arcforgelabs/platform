# Public repo: step 8 settings and step 10 security lane

**Historical plan.** Platform and Core are now public. Do not use this plan
to change visibility or grant access. See the [current data rules](../code-data-contract.md).

Prep for [platform#1306](https://github.com/arcforgelabs/platform/issues/1306)
steps 8 and 10. Status 16 November 2026: **code ready, nothing applied, nothing
published.** Step 8z and step 8 each need Samuel's own go, given when the
route reaches them. Step 8 cannot be undone.

## What is ready

| Item | Where | State |
|---|---|---|
| Public repo settings in code | `tofu/github/public-repo.tf`, tests in `tofu/github/tests/public-repo.tftest.hcl` | Off (`public_repo_enabled = false`). A plan makes nothing. |
| Import by file manifest | `scripts/public-repo/import-manifest.toml`, `import-manifest` | `check` passes. `build` lists today's blockers (below). |
| Settings OpenTofu cannot hold | `scripts/public-repo/settings-check` | Read-back and two writes, tested on a made-up API. |
| Public-only GitHub App | `scripts/public-repo/public-app-manifest.json` | Manifest only. The App does not exist. |
| Step 10 lane | This page, section "Private advisory-fork lane" | Design. The gateway code is the next pull request. |

The settings, in short:

- Public, issues, discussions, wiki and projects off. Squash only, no auto-merge.
- Main: no delete, no force push, linear history, the `platform/ci-gate`
  check, a code owner review, last push approval. Bypass: the organisation
  owner only, by pull request (after 8z, the identity account).
- CODEOWNERS in the export has no catch-all line. It names the security team
  `@arcforgelabs/arcforgelabs-secops` (1h) on the gate files only. The rest of the repo keeps no required approvals.
- Actions: GitHub-owned actions only, each pinned to a full commit. The
  workflow token reads only and never approves.
- Outside contributors: every workflow run waits for a maintainer.
- Secret scanning, push protection, Dependabot alerts and updates, private
  vulnerability reporting on.
- The public-only App is installed on the public repo and on no other repo.
  The stack puts its list back on each apply.
- No self-hosted runner: no runner group allows public repos (read-back),
  the box's `ci-slot` refuses a public repo, and the export guard refuses any
  `runs-on` that is not one GitHub-hosted label, also through an expression.

## Blockers today (from `import-manifest build HEAD`)

`build` exports 1,859 files and keeps 226 private. It refuses publication
until these are fixed by their owners:

1. `.github/workflows/ci.yml` routes 7 jobs to `self-hosted, arcforge-ci` by
   an expression. Remove the box route from the code that goes public (the box
   is held, so nothing uses it).
2. `plugin-clawhub-release.yml` calls the outside reusable workflow
   `openclaw/clawhub/...package-publish.yml`. Keep that release private or
   allow it by name after review.
3. CODEOWNERS has the catch-all `* @IAMSamuelRodda` and no security team.
   This is step 1h (make the team, then change the file).
4. Public files name private files (warnings, not blockers): the secret
   register (18 files), the three exception files, `docs/handover/state.md`,
   Deploy drafts, the console bundle. Step 5 and step 7 change those readers.

The tool is not the secret and name scanner. Guard 6a still scans the
outbound bytes before the push.

## Step 8 order (each line is one sitting or one pull request)

1. **8z** owner move (#1321, Deploy #1322). Fresh go from Samuel.
2. Bound the all-repository Apps (Cursor, Claude) to selected repos. Arc,
   seat 3 browser, one handoff.
3. Make the public-only App from `public-app-manifest.json` (GitHub's App
   manifest flow is a browser step). Arc, seat 3, same handoff. Record its
   installation id; its key goes to OpenBao, its row to the secret register.
4. Decide the public repo name (not `platform`; the private repo keeps its
   name so old links still work).
5. Admission: an organisation credential route on the gateway that can make a
   repo and read runner groups and installations. Today's token is for one
   repo. This is a reviewed change to the token helper, not a personal token.
6. **Step 8 go.** One pull request sets `public_repo_enabled = true`, the
   name and the App installation id. Plan on the gateway, independent review
   of the real plan, then apply at the merged main commit.
7. `settings-check set <name>`, then `settings-check check <name>` is clean.
8. `import-manifest build <commit>` is ok. Guard 6a passes on the same bytes.
   The one clean commit is pushed. The move record keeps the old commit, the
   export digest and the new commit.

## Private advisory-fork lane (step 10)

GitHub facts (docs read 16 November 2026, "Collaborating in a temporary
private fork"):

- "integrations, including CI, cannot access temporary private forks", and
  "status checks do not run on pull requests in temporary private forks".
  So no App token, also not the gateway's, can fetch from the fork.
- The fork is named `<repo>-ghsa-xxxx-xxxx-xxxx`. Only advisory
  collaborators can read it.
- The advisory merge "won't enforce any of the protection rules" of the
  target branch. The ruleset of public main does not guard this merge.

Proposed external advisory workflow only. The SecOps handle is unstaffed; this lane is not operational until authorized people fill the roles below. It is not a prerequisite for ordinary Platform PRs or deployments.

```
authorized submitter            gateway                          public main
  reads fork commit C  ──bundle──▶ verify C, parent P on main
                                   review = authorized external reviewer, not the author
  go advisory <GHSA> <fork> <C> <stack>  (YubiKey, own kind)
                                   apply stack at C, floor stays P
                                   hold: no main apply of that stack ──▶ advisory merge
                                   until a main commit M has the same       (after apply)
                                   stack folder tree as C; that plan
                                   must show no change, then the hold ends
```

1. **Fetch: bytes by hand, bound by commit id.** An authorized submitter makes
   a `git bundle` of commit C from the fork on the workstation and hands it to
   the gateway. The gateway does not trust the bundle: it checks that the
   bundle holds C, that C's first parent P is on public main (read with the
   public App), and that C changes only files under the named stack and its
   tests.
2. **Review.** An authorized external reviewer who is not the author approves C by
   commit id. An agent never approves.
3. **Go of its own kind.** `go advisory <GHSA id> <fork name> <commit C>
   <stack>`, YubiKey-signed. The ordinary main-only go does not accept it, and
   this go does not accept a main commit. The main-only gate is not weakened.
4. **Apply.** Same sandbox and credentials as a main apply, from the bundle
   tree. The per-state floor stays P, so the lane cannot move the floor past
   main.
5. **Publish after apply.** The advisory is merged and published.
6. **Close.** A hold refuses any main apply of that stack until a main commit
   M has the same stack folder tree as C. The first apply at M must plan no
   change; then the floor moves to M and the hold ends. Because the advisory
   merge skips the rules of main, this plan is the proof that main holds what
   was applied.

The drill of the route's gate (one advisory-fork drill with a code and data
commit pair) runs this lane on a made-up advisory before publication.

Open points for the lane's pull request: the bundle hand-over path (device
pickup helper or a new forced command), where the hold is stored (beside the
state floor), and the negative tests (a main commit in an advisory go, a
bundle whose C differs, a parent off main, a replayed go).
