# ClawSweeper Worker stack

The ClawSweeper Worker `clawsweeper-public` for our public repositories
(Deploy platform#1059). It is the hosted lane of upstream ClawSweeper: it
takes the GitHub App's webhooks, keeps the review queue, and starts
`sweep.yml` in `arcforgelabs/clawsweeper` on a GitHub runner. Explainer:
https://claude.ai/artifact/3Sff4ikiDxBPDjxj8HYBVz (section 06).

```text
GitHub App arc-forge-clawsweeper webhook (public targets only)
  -> Worker clawsweeper-public (workers.dev)
  -> Durable Objects STATUS_STORE, EXACT_REVIEW_QUEUE, GITHUB_ETAG_CACHE (SQLite)
  -> workflow_dispatch: arcforgelabs/clawsweeper sweep.yml (read-only Codex sandbox)
  -> results in arcforgelabs/clawsweeper-state
```

Upstream deploys this Worker from its own `dashboard.yml` workflow. Here a
provider write runs only from the gateway with `platform-tofu`, so this stack
deploys it instead. The fork's `dashboard.yml` is upstream's file; it has no
Cloudflare token in the fork, so it stops at its token check and deploys nothing.

| Resource | What it is |
|---|---|
| `cloudflare_workers_script.clawsweeper` | `clawsweeper-public`, from `bundle/entry.js`, with upstream's bindings and our `[vars]`. |
| `cloudflare_workers_cron_trigger.clawsweeper` | Upstream's `*/5 * * * *` queue upkeep. |
| `cloudflare_workers_script_subdomain.clawsweeper` | The `workers.dev` address stays on: the App webhook and the fork's `CLAWSWEEPER_EXACT_REVIEW_QUEUE_URL` use it. No preview addresses. |

wrangler made all three before this stack, so `main.tf` has import blocks.
The first apply adopts them. After that the blocks are no-ops; they stay so
that a lost state can be rebuilt by import (as `tofu/tailscale` does). An
import block cannot run under `tofu test`'s mock provider, so this stack has
no `tofu test`: the gateway plan is the proof. It must show 3 to import, the
new code and `CLAWSWEEPER_DEPLOY_SHA`, and no destroy.

## Settings

The `[vars]` are the fork's old `dashboard/wrangler.arcforge.toml`, which this
stack replaces, plus `EXACT_REVIEW_INITIAL_PR_QUIET_MS` from upstream's
current `dashboard/wrangler.toml`. Upstream's file explains each value. Ours
differ only where the table says.

| Name | Value | Why |
|---|---|---|
| `TARGET_REPOS`, `PUBLIC_BAY_REPOS` | the 5 public repositories | Public repositories only. Upstream's admission also refuses a private one. |
| `CLAWSWEEPER_REPO`, `CLAWSWEEPER_STATE_REPO`, `CLAWSWEEPER_TARGET_REGISTRY_URL`, `CLAWSWEEPER_BOT_LOGINS`, `CLAWSWEEPER_APP_CLIENT_ID` | our fork, state repository and App | Our identity. |
| `APPLY_TARGET_REPOS`, `CLAWSWEEPER_ENABLE_CLAWHUB`, `CLAWSWEEPER_CRABFLEET_URL` | empty or `0` | No apply lane, ClawHub or Crabfleet. |
| `EXACT_REVIEW_*_CONCURRENT`, `EXACT_REVIEW_TARGET_RATE_PER_HOUR`, `EXACT_REVIEW_TARGET_BURST` | lower than upstream | 5 small repositories, not openclaw/openclaw. |
| `EXACT_REVIEW_PUBLICATION_BATCHING_ENABLED` | `0` | `exact-review-batch-publish.yml` stays off in the fork. |
| `CLAWSWEEPER_DEPLOY_SHA` | the commit in `bundle/RELEASE` | As upstream's deploy sets it; `/api/health` shows it. |
| Observability | off | Workers Logs wait for the supplier register. |

The snapshot bucket `clawsweeper-public-snapshots` (binding `STATE_SNAPSHOTS`)
is not in this stack. Bucket administration belongs to `tofu/bootstrap`,
whose mock tests cannot plan an import block, so adopting the bucket that
wrangler made is a follow-up on #1059.

## Secrets

`CLAWSWEEPER_APP_PRIVATE_KEY`, `CLAWSWEEPER_WEBHOOK_SECRET`,
`CLAWSWEEPER_APP_ID` and `CLAWSWEEPER_APP_INSTALLATION_ID` were put on the
Worker with `wrangler secret put` before this stack. `keep_bindings =
["secret_text"]` keeps them on each upload, and provider 5.27.0 leaves
secrets that are not in the config out of the plan. No secret is in this
repository or in this stack's state. Register row: `clawsweeper-app-secrets`.
Moving them into this stack's custody (as `tofu/octopool` does) is a
follow-up with the App key rotation.

## The bundle

```text
arcforgelabs/clawsweeper, commit in bundle/RELEASE (on main)
  -> pnpm install --frozen-lockfile --ignore-scripts
  -> pnpm exec wrangler deploy --dry-run --config dashboard/wrangler.toml --outdir out
     (wrangler from the fork's pnpm-lock.yaml; upstream's config)
  -> bundle/entry.js (that build)
  -> CI: scripts/clawsweeper/check-bundle.sh checks the commit is on the
     fork's main, builds again and requires the same file
```

The build is byte-reproducible. pnpm never runs on the gateway. To take a
new fork commit, build it the same way, replace `bundle/entry.js`, update
`RELEASE` and open a pull request.

## Order (Deploy record #1059)

1. Merge arcforgelabs/clawsweeper#37 with a merge commit, so the commit in `RELEASE` is on main.
2. Merge this stack. `tofu/bootstrap` apply makes the bucket `arcforge-platform-tfstate-clawsweeper-worker`.
3. `platform-tofu new-state-key tofu/clawsweeper-worker`.
4. Mint the plan and apply tokens (below), with `--ttl 90d` and the gateway's addresses only.
5. `sudo -n platform-tofu plan tofu/clawsweeper-worker`: 3 to import, 0 to destroy.
6. `platform-tofu apply tofu/clawsweeper-worker <main commit>` (the merged commit of this stack).
7. Check: `https://clawsweeper-public.samuel-rodda.workers.dev/api/health` shows the `RELEASE` commit; one test pull request on one public target gets a review.

## Credentials

Names only. Each file is `root:root 0600` on prod-forge-gateway in
`/etc/arcforge/secrets/platform/`.

| File | Contents |
|---|---|
| `plan/clawsweeper-worker.env` | `CLOUDFLARE_API_TOKEN`: Workers Scripts Read. `AWS_*`: Item Read on `arcforge-platform-tfstate-clawsweeper-worker` only. |
| `apply/clawsweeper-worker.env` | `CLOUDFLARE_API_TOKEN`: Workers Scripts Write. `AWS_*`: Item Write on the state bucket only. |
