# GitHub stack

GitHub settings as code. It holds the ruleset on this repo's `main` branch,
which was made by hand on 8 October 2026 (id `24701994`) and is brought in by
the `import` block in `main.tf`. It also imports the `platform` and `security`
repositories so `security_and_analysis` (secret scanning and push protection)
is set in code. Later steps add organisation settings and runner groups
(GitOps Plan, Repo).

## Secret scanning on private repos

| Setting | Value |
|---|---|
| Repositories | `platform`, `security` (both private; imported, not created) |
| `secret_scanning` | `enabled` |
| `secret_scanning_push_protection` | `enabled` |
| Other repo settings | Ignored after import (`lifecycle.ignore_changes`) so the stack does not rewrite hand-managed merge, wiki, topics, and similar flags |
| Destroy | `lifecycle.prevent_destroy = true`. Removing a repo from `secret_protection_repos` (or changing a key) must use `tofu state rm`, never a destroy. |

### Rollback

To turn secret scanning and push protection off again:

1. Set both `secret_scanning` and `secret_scanning_push_protection` statuses to `disabled` in `repositories.tf`, merge, and apply from prod-forge-gateway — **or** turn both off by hand in each repo's GitHub settings (a `break-glass` issue first if outside a merged PR).
2. To stop managing a repository in this stack without deleting it:
   `platform-tofu tofu tofu/github state rm 'github_repository.this["platform"]'`
   (and the same for `security`), then drop its name from `secret_protection_repos` and the matching `import` entry. Never plan a destroy of these resources.

### Licensing

Both repositories are **private**. GitHub documents that secret scanning and
push protection on organisation-owned private/internal repositories require
**GitHub Secret Protection** on GitHub Team or GitHub Enterprise Cloud (public
repos get them free). Evidence:

- [About secret scanning](https://docs.github.com/en/code-security/secret-scanning/introduction/about-secret-scanning) — "Organization-owned private and internal repositories: Available with GitHub Secret Protection enabled on GitHub Team or GitHub Enterprise Cloud."
- [About GitHub Advanced Security](https://docs.github.com/en/get-started/learning-about-github/about-github-advanced-security) — Secret Protection includes secret scanning and push protection; Team or Enterprise plan required to purchase.
- [GitHub Advanced Security license billing](https://docs.github.com/en/billing/concepts/product-billing/github-advanced-security) — paid use for private repositories on GitHub.com.
- Provider `github_repository` docs: enabling `secret_scanning` / `secret_scanning_push_protection` on a non-public repo requires `advanced_security` enabled **or** split Advanced Security licensing. This stack omits `advanced_security` for the split Secret Protection SKU (setting that block errors under split licensing). If the org still uses classic unified Advanced Security, the first gateway apply may need `advanced_security { status = "enabled" }` added before secret scanning will take.

Samuel approved enabling these two features for `platform` and `security`. Confirm the org has Secret Protection (or classic GHAS) seats before apply; this stack does not purchase licenses.

The gateway GitHub App is installed on `arcforgelabs/platform` only today
(see `ansible/roles/gateway-runner/README.md`). Before the first apply that
touches `github_repository.this["security"]`, install that App on
`arcforgelabs/security` as well (same Administration permission). Without
that, import/update of `security` fails with Not Found / 403.

## The ruleset on `main`

| Rule | Setting |
|---|---|
| Pull request | Required. One approval, code owner review (`CODEOWNERS`: Samuel, named again for `.github/workflows/`, `CODEOWNERS` and `tofu/github/`), stale approvals dismissed on push. Squash merge only. |
| Required checks | `context`, `static`, `plan`, `role-test`, from the GitHub Actions app only, and the branch must be up to date with `main`. |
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
| `plan/github.env` | `GITHUB_APP_PERMISSIONS=administration=read`; `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` from a Workers R2 Storage Bucket Item Read token for `arcforge-platform-tfstate-github` only |
| `apply/github.env` | `GITHUB_APP_PERMISSIONS=administration=write`; the same S3 names from an Item Write token for that bucket only |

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
   `platform-tofu apply tofu/github`. Read the plan before confirming.
   For secret-scanning enablement: expect import of
   `github_repository.this["platform"]` and
   `github_repository.this["security"]`, then in-place updates that set
   `security_and_analysis` only on those two.
   The ruleset resource should show no intentional change (PR plans may
   still show the known `bypass_actors` noise; see below and platform#90).
4. Open any pull request and check that it shows `context`, `static`, `plan`
   and `role-test` as required. Confirm secret scanning and push protection
   show as enabled on both repos in GitHub settings.

## Known limit: the plan never shows "No changes"

The plan token is an App token with `administration: read`. GitHub returns a
ruleset's bypass list only to a caller that can administer the repo, so a
plan reads `bypass_actors` as empty and always shows both entries as added:
`Plan: 0 to add, 1 to change`. The ruleset itself matches this stack: a plan
with the apply keys (`platform-tofu tofu tofu/github plan`, administration
write) shows `No changes.` (2026-10-15, deploy record #81). Read the plan's
diff, not its summary line, until this is resolved.

## Way back

`platform-tofu tofu tofu/github state rm github_repository_ruleset.main`
leaves the ruleset in place and stops managing it. To restore the old rules,
set them back in the repo's settings (a `break-glass` issue first).
