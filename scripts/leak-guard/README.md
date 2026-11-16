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

- **Names**, by keyed hash. Each run of 1 to 3 words is folded (case,
  accents, dots, dashes and underscores) and hashed with HMAC-SHA256 and the
  secret key. A match with the deny list is a finding. "Zéphyrine.Quortlebaum",
  "ZEPHYRINE QUORTLEBAUM" and "zephyrinequortlebaum" are one name.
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

## Trust model

- The key and the deny list are the secrets `LEAK_GUARD_KEY` and
  `LEAK_GUARD_DENY` of the GitHub environment `leak-guard`. Only `main` can
  enter it (`tofu/github/leak-guard.tf`). A workflow on any other branch,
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

## Deny list

The deny list is made from a private list of name forms, one per line, at
most 3 words each. The step 5 owner keeps that list and makes the deny list.
The forms never go in a file of this repo, in argv or in a log.

```sh
# The key comes from the environment, never argv.
LEAK_GUARD_KEY="$(cat key)" python3 -I scripts/leak-guard/leak-guard.py \
  make-deny --key-env LEAK_GUARD_KEY < forms.txt > deny.txt
```

The first line gives the format, a key id and the entry count. The guard
refuses a list made with another key, or a list with the wrong count.

## Leak guard key

`leak-guard.py new-key --out FILE` writes a new random key (mode 0600, never
over an existing file). Placement is a Deploy record: make the key, make the
deny list, set the two environment secrets, then set the repository variable
`LEAK_GUARD` to `on`. Secret register row: `leak-guard-key`. A new key needs
a new deny list.

Until `LEAK_GUARD` is `on`, 6b does not run, so it costs no private-repo
minutes. 6a runs only by hand (workflow_dispatch from `main`).

## Tests

```sh
python3 -I scripts/leak-guard/test-leak-guard.py
```

The tests use the made-up examples in `testdata/` and a made-up key. They
build secret shapes and public addresses from parts, so the secret scanners
of this repo do not see them. CI runs them in the security-fast lane.

## Limits

- It finds names that are on the deny list. A new name gets on the list only
  when its owner adds it.
- In binary files it reads printable strings only. It does not read text in
  images.
- The runner rule reads `runs-on` lines. The runner-group owner refuses the
  public repo as well (#1306 step 8); this rule is the second layer.
