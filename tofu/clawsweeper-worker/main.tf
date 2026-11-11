# clawsweeper-worker: the ClawSweeper Worker for our public repositories
# (Deploy platform#1059). It takes GitHub App webhooks, keeps the review
# queue and starts sweep.yml in arcforgelabs/clawsweeper, as upstream's
# hosted lane does.
#
#   GitHub App webhook (public targets only)
#     -> Worker clawsweeper-public (workers.dev, as the App is set up)
#     -> Durable Objects STATUS_STORE, EXACT_REVIEW_QUEUE, GITHUB_ETAG_CACHE
#     -> workflow_dispatch of sweep.yml on a GitHub runner
#
# The Worker is the fork's dashboard/ build named in bundle/RELEASE. The
# Worker, its Durable Objects and its cron were made by wrangler before this
# stack, so the first apply imports them (import blocks at the end). The snapshot bucket
# is bootstrap's (tofu/bootstrap, clawsweeper_snapshots).

locals {
  # The fork's dashboard/wrangler.arcforge.toml [vars], which this stack now
  # owns, plus EXACT_REVIEW_INITIAL_PR_QUIET_MS from upstream's current
  # dashboard/wrangler.toml. Comments on each value are in that upstream file.
  vars = {
    CLAWSWEEPER_REPO                                       = "arcforgelabs/clawsweeper"
    CLAWSWEEPER_TARGET_REGISTRY_URL                        = "https://raw.githubusercontent.com/arcforgelabs/clawsweeper/main/config/target-repositories.json"
    CLAWSWEEPER_STATE_REPO                                 = "arcforgelabs/clawsweeper-state"
    CLAWSWEEPER_BOT_LOGINS                                 = "arc-forge-clawsweeper[bot]"
    CLAWSWEEPER_APP_CLIENT_ID                              = "Iv23li0ZukB8Rb86dvTp"
    CLAWSWEEPER_CRABFLEET_URL                              = ""
    TARGET_REPOS                                           = "arcforgelabs/agent-marketplace,arcforgelabs/dictate,arcforgelabs/field,arcforgelabs/flow,arcforgelabs/themes"
    PUBLIC_BAY_REPOS                                       = "arcforgelabs/agent-marketplace,arcforgelabs/dictate,arcforgelabs/field,arcforgelabs/flow,arcforgelabs/themes"
    APPLY_TARGET_REPOS                                     = ""
    APPLY_OPTIONAL_TARGET_REPOS                            = ""
    CLAWSWEEPER_ENABLE_CLAWHUB                             = "0"
    WORKER_BUDGET                                          = "128"
    EXACT_REVIEW_ACTIONS_BUDGET                            = "194"
    WORKER_DETAIL_RUN_LIMIT                                = "128"
    WORKER_JOB_FETCH_CONCURRENCY                           = "12"
    WORKER_JOB_CACHE_TTL_SECONDS                           = "60"
    WORKER_HEALTH_CACHE_TTL_SECONDS                        = "120"
    WORKER_HEALTH_FETCH_CONCURRENCY                        = "20"
    AUTOMERGE_CACHE_TTL_SECONDS                            = "300"
    RECENT_CLOSED_CACHE_TTL_SECONDS                        = "300"
    CACHE_TTL_SECONDS                                      = "60"
    INCLUDE_CI_STATUS                                      = "1"
    EXACT_REVIEW_QUEUE_MAX_CONCURRENT                      = "5"
    EXACT_REVIEW_TARGET_MAX_CONCURRENT                     = "2"
    EXACT_REVIEW_SCHEDULED_MAX_CONCURRENT                  = "2"
    EXACT_REVIEW_PUBLICATION_MIN_CONCURRENT                = "1"
    EXACT_REVIEW_PUBLICATION_BASE_CONCURRENT               = "5"
    EXACT_REVIEW_PUBLICATION_MAX_CONCURRENT                = "5"
    EXACT_REVIEW_DISPATCH_LEASE_MS                         = "360000"
    EXACT_REVIEW_EXECUTION_LEASE_MS                        = "7800000"
    EXACT_REVIEW_HEARTBEAT_GRACE_MS                        = "1200000"
    EXACT_REVIEW_WORKFLOW_PAUSED_RETRY_MS                  = "60000"
    EXACT_REVIEW_DISPATCH_DEBOUNCE_MS                      = "90000"
    EXACT_REVIEW_DISPATCH_DEBOUNCE_MAX_MS                  = "180000"
    EXACT_REVIEW_ACTIVE_ITEM_REVIEW_THRESHOLD              = "2"
    EXACT_REVIEW_ACTIVE_ITEM_WINDOW_MS                     = "3600000"
    EXACT_REVIEW_ACTIVE_ITEM_DEBOUNCE_MS                   = "600000"
    EXACT_REVIEW_ACTIVE_ITEM_DEBOUNCE_MAX_MS               = "900000"
    EXACT_REVIEW_RETRY_POLICY_EPOCH                        = "1"
    EXACT_REVIEW_PENDING_SOFT_LIMIT                        = "600"
    EXACT_REVIEW_SOURCE_DRIFT_REQUEUE_LIMIT                = "3"
    EXACT_REVIEW_RUNAWAY_REVIEWS_PER_DAY                   = "24"
    EXACT_REVIEW_TARGET_RATE_PER_HOUR                      = "60"
    EXACT_REVIEW_TARGET_BURST                              = "6"
    EXACT_REVIEW_HOT_INTAKE_RATE_PER_HOUR                  = "30"
    EXACT_REVIEW_PUBLICATION_BATCHING_ENABLED              = "0"
    EXACT_REVIEW_DIRECT_PUBLICATION_ENABLED                = "1"
    EXACT_REVIEW_PUBLICATION_BATCH_SIZE                    = "8"
    EXACT_REVIEW_PUBLICATION_BATCH_MAX_CONCURRENT          = "8"
    EXACT_REVIEW_PUBLICATION_FRESH_LANE_ENABLED            = "1"
    EXACT_REVIEW_PUBLICATION_FRESH_LANE_MAX_ITEMS          = "2"
    EXACT_REVIEW_PUBLICATION_FRESH_LANE_MAX_AGE_MS         = "900000"
    EXACT_REVIEW_PUBLICATION_BATCH_WAIT_MS                 = "60000"
    EXACT_REVIEW_PUBLICATION_BATCH_DISPATCH_COOLDOWN_MS    = "5000"
    EXACT_REVIEW_PUBLICATION_BATCH_DISPATCH_RESERVATION_MS = "600000"
    REVIEW_OBSERVABILITY_REQUIRED                          = "0"
    REVIEW_RECOVERY_ENABLED                                = "0"
    EXACT_REVIEW_INITIAL_PR_QUIET_MS                       = "600000"
  }
}

resource "cloudflare_workers_script" "clawsweeper" {
  account_id         = var.account_id
  script_name        = "clawsweeper-public"
  content_file       = "${path.module}/bundle/entry.js"
  content_sha256     = filesha256("${path.module}/bundle/entry.js")
  main_module        = "entry.js"
  compatibility_date = "2026-05-11"

  # Workers Logs stay off until the supplier register covers them.
  observability = {
    enabled = false
  }

  # The Durable Object classes exist already (upstream migrations v1 to v3,
  # applied by wrangler). A new upstream migration goes here with
  # old_tag = "v3".

  bindings = concat(
    [
      { type = "durable_object_namespace", name = "STATUS_STORE", class_name = "StatusStore" },
      { type = "durable_object_namespace", name = "EXACT_REVIEW_QUEUE", class_name = "ExactReviewQueue" },
      { type = "durable_object_namespace", name = "GITHUB_ETAG_CACHE", class_name = "GithubEtagCache" },
      { type = "r2_bucket", name = "STATE_SNAPSHOTS", bucket_name = "clawsweeper-public-snapshots" },
      { type = "analytics_engine", name = "REVIEW_USAGE", dataset = "clawsweeper_public_review_usage" },
    ],
    [for k, v in local.vars : { type = "plain_text", name = k, text = v }],
    # The fork commit in RELEASE, as upstream's deploy sets it; /api/health shows it.
    [{ type = "plain_text", name = "CLAWSWEEPER_DEPLOY_SHA", text = regex("(?m)^commit=([0-9a-f]{40})$", file("${path.module}/bundle/RELEASE"))[0] }],
  )

  # The Worker secrets (CLAWSWEEPER_APP_PRIVATE_KEY, CLAWSWEEPER_WEBHOOK_SECRET,
  # CLAWSWEEPER_APP_ID, CLAWSWEEPER_APP_INSTALLATION_ID) were put on the
  # Worker with `wrangler secret put` before this stack. Each upload keeps
  # them, and the provider leaves unmanaged secrets out of the plan. Moving
  # them into this stack's custody is a follow-up (README, Secrets).
  keep_bindings = ["secret_text"]

  # Cloudflare fills in the Durable Object namespace ids (the first three
  # bindings above), and provider 5.27.0 then plans them as unknown on
  # every run (Deploy #517).
  lifecycle {
    ignore_changes = [bindings[0].namespace_id, bindings[1].namespace_id, bindings[2].namespace_id]
  }
}

# Upstream's schedule: queue upkeep and health every 5 minutes.
resource "cloudflare_workers_cron_trigger" "clawsweeper" {
  account_id  = var.account_id
  script_name = cloudflare_workers_script.clawsweeper.script_name
  schedules   = [{ cron = "*/5 * * * *" }]
}

# The App webhook and the fork's CLAWSWEEPER_EXACT_REVIEW_QUEUE_URL use the
# workers.dev address, as the stock profile does. No preview addresses.
resource "cloudflare_workers_script_subdomain" "clawsweeper" {
  account_id       = var.account_id
  script_name      = cloudflare_workers_script.clawsweeper.script_name
  enabled          = true
  previews_enabled = false
}

# wrangler made these before this stack (#1059), so the first apply adopts
# them. After that they are no-ops; they stay so that a lost state can be
# rebuilt by import (as tofu/tailscale does).
import {
  to = cloudflare_workers_script.clawsweeper
  id = "${var.account_id}/clawsweeper-public"
}

import {
  to = cloudflare_workers_cron_trigger.clawsweeper
  id = "${var.account_id}/clawsweeper-public"
}

import {
  to = cloudflare_workers_script_subdomain.clawsweeper
  id = "${var.account_id}/clawsweeper-public"
}
