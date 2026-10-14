# GitHub stack

GitHub settings as code. It holds the ruleset on this repo's `main` branch,
which was made by hand on 8 October 2026 (id `24701994`) and is brought in by
the `import` block in `main.tf`. Later steps add organisation settings and
runner groups (GitOps Plan, Repo).

## The ruleset on `main`

| Rule | Setting |
|---|---|
| Pull request | Required. One approval, code owner review (`CODEOWNERS`: Samuel), stale approvals dismissed on push. Squash merge only. |
| Required checks | `context`, `static`, `plan`, from the GitHub Actions app only, and the branch must be up to date with `main`. |
| History | No deletion, no force push, linear history, signed commits (a squash merge on github.com is signed by GitHub). |
| Bypass | Organisation admins and repository admins, **in a pull request only** (`bypass_mode = "pull_request"`). Nobody can push to `main` directly. |

Today the hand-made ruleset lets organisation admins bypass **always**, needs
no approval and requires only `context`. The first apply changes those three.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`. No token is stored: `platform-tofu` mints a
GitHub App token for each run from the runner's App (`ansible/roles/gateway-runner`).

| File | Contents |
|---|---|
| `plan/github.env` | `GITHUB_APP_PERMISSIONS=administration=read` |
| `apply/github.env` | `GITHUB_APP_PERMISSIONS=administration=write` |

## Apply

Apply this stack last in GitOps 2. The `plan` check becomes required here, so
the runner and the bootstrap stack must work first, or every pull request is
blocked.

1. Write the two files above on the gateway (no secret in them).
2. Merge this pull request.
3. From a root shell on the gateway, in a copy of merged main:
   `platform-tofu apply tofu/github`. Read the plan: one import and one
   in-place update of `github_repository_ruleset.main`, nothing else.
4. Open any pull request and check that it shows `context`, `static` and
   `plan` as required.

## Way back

`platform-tofu tofu tofu/github state rm github_repository_ruleset.main`
leaves the ruleset in place and stops managing it. To restore the old rules,
set them back in the repo's settings (a `break-glass` issue first).
