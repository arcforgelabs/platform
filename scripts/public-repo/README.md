# New public repo, step 8 and step 10 tools

Prep for [platform#1306](https://github.com/arcforgelabs/platform/issues/1306)
steps 8 and 10. Nothing here makes, changes or publishes a repo by itself.

| File | What it does |
|---|---|
| `import-manifest.toml` | The allow list of the one clean commit. A file no rule names stays private. |
| `import-manifest` | `check` proves the list fits the tree (CI). `build <commit> <out.json>` lists each exported file and runs the publication guards. |
| `settings-check` | Reads back what OpenTofu cannot hold: outside contributor approval, private vulnerability reporting, runner groups, all-repo Apps, writer roster. `set` writes only the first two. |
| `public-app-manifest.json` | The GitHub App manifest of the public-only App (outside pull requests only). |
| `../../tofu/github/public-repo.tf` | The repo, its rules and Actions settings, off until `public_repo_enabled = true`. |

Order, blockers and the advisory-fork lane: [docs/plans/public-repo-step-8-and-10.md](../../docs/plans/public-repo-step-8-and-10.md).

Tests:

    python3 -I scripts/public-repo/test-import-manifest.py
    python3 -I scripts/public-repo/test-settings-check.py
    tofu -chdir=tofu/github test

## Check the proposed distribution locally

Keep the manifest and its reports private. The export tool skips handovers,
live inventories, host and workstation folders and unreviewed test fixtures.
It checks candidate file names and contents for account and box IDs taken from
the customer records at the source commit. A match stops the export.
The public tree has no customer inventory, so the distribution build stops
before writing a report. Never copy records back here to make it pass.
The manifest check still works. Review the final files before sharing them.

Use the [made-up examples](examples/) for local checks. Keep all live
inputs separate. These examples cannot run a deployment.

    python3 -BI scripts/public-repo/test-distribution.py
