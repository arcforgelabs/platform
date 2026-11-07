# GitHub stack

GitHub settings as code. It holds the ruleset on this repo's `main` branch,
which was made by hand on 8 October 2026 (id `24701994`) and is brought in by
the `import` block in `main.tf`, and this repo's labels from
`.github/labels.json` (platform#250). Later steps add organisation settings and
runner groups (GitOps Plan, Repo).

## The ruleset on `main`

| Rule | Setting |
|---|---|
| Pull request | Required. Zero required approvals; no mandatory code-owner approval. CODEOWNERS still routes review to Samuel. Stale approvals are dismissed on push. Squash merge only. |
| Required checks | `context`, `static`, `plan`, `role-test`, `box-policy`, `secret-scan`, from the GitHub Actions app only, and the branch must be up to date with `main`. |
| History | No deletion, no force push, linear history. No mandatory signatures on PR commits. Normal GitHub squash merges sign the final integration. |
| Bypass | Organisation admins and repository admins, **in a pull request only** (`bypass_mode = "pull_request"`). Nobody can push to `main` directly. |

Samuel removed mandatory GitHub approvals on 7 November 2026, for public and
private repositories. This stack owns only platform's ruleset. Independent
review and required CI remain part of delivery; CODEOWNERS is routing only.

Samuel adopted the assessed signature policy on 7 November 2026 (platform#97).
Individual PR commits no longer need verified signatures. GitHub signs normal
squash integrations; this does not prove individual authorship or deployed bytes.
Existing admin bypass paths remain unchanged. The deployment source-byte gap
is separate; mandatory PR signatures did not prevent it. This change adds no
artifact provenance verifier or deployment signature gate.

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
still skip that step and report the job as passed. With mandatory code-owner
approval removed, this is a known limit: review workflow changes independently
and do not treat a green job alone as proof of a real gateway plan. The gateway
continues to refuse an untrusted workflow; this change does not relax that gate.

## Apply

The GitHub stack is not in APPLY_STACKS; merging does not deploy it automatically.
After the PR checks and independent review pass, merge the source repair and
open a Deploy record under docs/tracking.md. On prod-forge-gateway, from a copy
of merged main, run:

    sudo -n platform-tofu apply tofu/github

Inspect the plan before answering its confirmation. This repair should update
only the approval and signature settings in place; stop for unrelated changes
or any delete. After apply, read ruleset 24701994 through the GitHub API:
approval count must be 0, require_code_owner_review false, and required_signatures
absent. Compare every other rule and the
bypass actors with the pre-change readback. Close the Deploy record only after
verification. Never apply from a workstation or request a root shell.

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
`Plan: 0 to add, 1 to change`. At the 2026-10-15 observation, the ruleset matched that source: a plan
with the apply keys (`platform-tofu tofu tofu/github plan`, administration
write) shows `No changes.` (2026-10-15, deploy record #81). Read the plan's
diff, not its summary line, until this is resolved.

## Way back

Revert the policy change through a reviewed pull request, then run the same
plain gateway apply with a Deploy record. Do not edit settings by hand or
remove the ruleset from state as a routine rollback.
