# Leak guards

Two guards stop real names, addresses and secrets before they become public
(platform#1306 step 6). Both use one checker, `leak-guard.py`.

| Guard | Where | When | It reads |
|---|---|---|---|
| 6a trusted pre-publication check | `.github/workflows/prepublish-check.yml`, this private repo | Before each publication: the step 8 import, later public pushes and posts | Commits (message, author, committer, added lines), the full tree, pull request title, body, comments and reviews, built bundles and artifacts (zip, tar, gzip) |
| 6b public CI guard | `.github/workflows/leak-guard.yml` | Each pull request event | Title, body, branch name, commits, added lines, all through the GitHub API |

A public check cannot take back a public push. So 6a runs first, and a
publisher needs a passing 6a run for the exact commit that it publishes. 6b
is the second line on the public repo.

## What it finds

- **Names**, by keyed hash, with the one deny list of the public route:
  `scripts/public-guard/denylist.py` and its `deny-hashes.txt` (step 5 owns
  them). Each run of 1 to 4 words is folded (case, accents, dots, dashes and
  underscores) and hashed with HMAC-SHA256 and the key `PLATFORM_DENY_KEY`.
  "Zéphyrine.Quortlebaum", "ZEPHYRINE QUORTLEBAUM" and "zephyrinequortlebaum"
  are one name. The guards keep no list of their own.
- **Addresses**: public IPv4, global unicast IPv6 and mail addresses.
  Private, shared, loopback and documentation ranges never match. Public
  values that are not ours are in `rules.toml`, each with its reason.
- **Secret shapes**: private keys, AWS, GitHub, Stripe, Slack, Google,
  Anthropic, OpenAI, age and Tailscale keys, JWTs and passwords in URLs.
- **Runners** (public tree only, `--public-runners`): every `runs-on` is a
  GitHub-hosted label, never an expression, a group or `self-hosted`, and
  no job calls a remote reusable workflow (#1306 step 8).
- **Unchecked input fails**: a file over 8 MB, a bad archive, or a diff that
  GitHub does not give in full is a finding. What the guard cannot read, it
  does not pass.

A finding shows its kind, rule and place, never the matched text. The public
guard also does not show where a name matched: it gives a count only.

## Public Platform after CI

GitHub can block the original `pull_request_target` event in a public
repository. Keep that policy in place. When `LEAK_GUARD` is on,
`leak-guard-ci.yml` also checks a completed Platform pull request run
from the protected default branch. The checker has read access only.
It uses no downloaded artifacts or PR checkout.

The checker verifies the original CI workflow, repository, actor and
attempt through GitHub. It requires one linked, open PR. Both ends must
match, including the source repository, branches and exact commits.
It checks again before reporting. A missing link, stale head, changed
base or edit during the scan fails the check. The public runner rules
still apply to each changed workflow. Outside contributors have a daily
limit based on this workflow's runs by the original actor.

Look for **Public Leak Guard after CI** in Actions. This report cannot
set a status on the PR or replace the required CI gate. The blocked
original event can still show a startup failure. A title or body edit
alone does not start CI, so it needs another completed run for a new
check. Private repositories keep their original event handling.

## Trust model

- The key `PLATFORM_DENY_KEY` is a secret of the GitHub environment
  `leak-guard`. The digest list is in the tree: without the key it tells a
  reader nothing. Only `main` can enter the environment (`tofu/github/leak-guard.tf`). A workflow on any other branch,
  same-repo branches too, is refused. So pull request code never gets the key.
- Both workflows take the checker from `main` in a sparse checkout. 6b does
  not check out the pull request at all. 6a checks out the candidate as data
  in its own folder and runs nothing from it.
- Without the key, a reader cannot test a guessed name offline: the deny
  list holds only digests.
- **Rate limit.** In 6b a person without write access gets at most
  `LEAK_GUARD_DAILY_LIMIT` runs in 24 hours (default 12, never more than 50).
  Over the limit, the name check does not run and the job fails, so pass or
  fail tells nothing about a name. The other checks still run. On the public
  repo, runs from outside contributors also need approval (#1306 step 8).
- Any refusal (no key, wrong key, cut-short list, too many pages) fails
  closed with exit code 2.

## Deny list and key

The step 5 owner builds the list with `scripts/public-guard/denylist.py
build` from the private terms (`customers/deny-terms.txt` and the customer
files). The key, its register row (`public-guard-deny-key`) and its rotation
are theirs too. Placement for the guards is one Deploy record: set
`PLATFORM_DENY_KEY` in the `leak-guard` environment, then set the repository
variable `LEAK_GUARD` to `on`.

Until `LEAK_GUARD` is `on`, 6b does not run, so it costs no private-repo
minutes. 6a runs only by hand (workflow_dispatch from `main`).

## Tests

```sh
python3 -I scripts/leak-guard/test-leak-guard.py
```

The tests use the made-up examples in `testdata/` (`names.txt` and its
`deny-hashes.txt`, built with the public-guard module) and a made-up key. They
build secret shapes and public addresses from parts, so the secret scanners
of this repo do not see them. CI runs them in the security-fast lane.

## Limits

- It finds names that are on the deny list. A new name gets on the list only
  when its owner adds it.
- In binary files it reads printable strings only. It does not read text in
  images.
- The runner rule reads `runs-on` lines. The runner-group owner refuses the
  public repo as well (#1306 step 8); this rule is the second layer.
