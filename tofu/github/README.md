# GitHub stack

GitHub settings as code. It holds the ruleset on this repo's `main` branch,
which was made by hand on 8 October 2026 (id `24701994`) and is brought in by
the `import` block in `main.tf`, and this repo's labels from
`.github/labels.json` (platform#250). Later steps add organisation settings and
runner groups (GitOps Plan, Repo).

## The ruleset on `main`

| Rule | Setting |
|---|---|
| Pull request | Required. One approval, code owner review (`CODEOWNERS`: Samuel, named again for `.github/workflows/`, `CODEOWNERS` and `tofu/github/`), stale approvals dismissed on push. Squash merge only. |
| Required checks | `context`, `static`, `plan`, `role-test`, `box-policy`, `secret-scan`, from the GitHub Actions app only, and the branch must be up to date with `main`. |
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
| `plan/github.env` | `GITHUB_APP_PERMISSIONS=administration=read,issues=read`; `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` from a Workers R2 Storage Bucket Item Read token for `arcforge-platform-tfstate-github` only |
| `apply/github.env` | `GITHUB_APP_PERMISSIONS=administration=write,issues=write`; the same S3 names from an Item Write token for that bucket only |

State: bucket `arcforge-platform-tfstate-github` (from `state_stacks` in
`tofu/bootstrap`), encrypted with this stack's own passphrase,
`secrets/tofu-state/github.sops.yaml` (`platform-tofu new-state-key tofu/github`).

A pull request can still change `.github/workflows/plan.yml`. It then gets no
plan on the gateway and no stack's passphrase: `platform-tofu` plans only for
the workflow file on `main` (platform#56). The branch's own workflow could
still skip that step and report `plan` as passed, so code owner review is
what stops it weakening the check: such a change needs Samuel's approval, or
his own bypass on his own pull request.

## Apply

Apply this stack last in GitOps 2. The `plan` check becomes required here, so
the runner and the bootstrap stack must work first, or every pull request is
blocked.

1. Apply `tofu/bootstrap` again for the `github` state bucket (fresh apply
   token, revoked after). Make the stack's passphrase and mint its two R2
   tokens. Write the two files above on the gateway.
2. Merge this pull request.
3. From a root shell on the gateway, in a copy of merged main:
   `platform-tofu apply tofu/github <reviewed-40-character-commit>`. Read the plan: one import and one
   in-place update of `github_repository_ruleset.main`, nothing else.
4. Open any pull request and check that it shows `context`, `static`, `plan`,
   `role-test`, `box-policy` and `secret-scan` as required.

## Labels

`.github/labels.json` is the one list of labels; `.github/labeler.yml` maps
paths to them in upstream openclaw's shape. Change a label there, in a pull
request, never in the web page. The 20 labels made outside code before 27 October
2026 (17 by hand, 3 by Dependabot) are brought in by the `import` block
(`labels_made_by_hand`). Removing a
label from the file deletes it from GitHub on the next apply, so the plan
shows it as a destroy: read it before you type `yes`.

Labels need the runner App's **Issues** permission (read for a plan, write
for an apply), on top of Administration.

## Known limit: the plan never shows "No changes"

The plan token is an App token with `administration: read`. GitHub returns a
ruleset's bypass list only to a caller that can administer the repo, so a
plan reads `bypass_actors` as empty and always shows both entries as added:
`Plan: 0 to add, 1 to change`. The ruleset itself matches this stack: a plan
with the apply keys (`platform-tofu tofu tofu/github <reviewed-40-character-commit> plan`, administration
write) shows `No changes.` (2026-10-15, deploy record #81). Read the plan's
diff, not its summary line, until this is resolved.

## Way back

`platform-tofu tofu tofu/github <reviewed-40-character-commit> state rm github_repository_ruleset.main`
leaves the ruleset in place and stops managing it. To restore the old rules,
set them back in the repo's settings (a `break-glass` issue first).
