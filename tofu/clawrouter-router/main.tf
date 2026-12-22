# clawrouter-router: the ClawRouter edge Worker `clawrouter-edge` at
# clawrouter.arcforge.au, the one shared model router for every account
# (customers and the team console; docs/deploy-drafts/clawrouter-activation).
#
#   box / console (proxy key) -> Access (tofu/clawrouter-access) -> clawrouter-edge
#     -> Durable Objects (policies, keys, grants, budgets, usage) -> provider
#
# The Worker is upstream openclaw/clawrouter at the release in bundle/RELEASE,
# built by CI with no secrets (scripts/clawrouter/check-bundle.sh). wrangler
# made the Worker by hand before this stack (0.4.0 era, October 2026), so the
# first apply imports it (import block at the end) and uploads the release:
# an in-place upgrade (Arc's audit).
#
# Only the script is managed here. These stay as they are and are not in this
# stack: the custom domain clawrouter.arcforge.au, the usage queue consumer
# and its dead-letter queue, the workers.dev address, the KV namespace, the
# R2 bucket, the queues themselves, and clawrouter-private.

locals {
  bundle             = "${path.module}/bundle"
  access_team_domain = "arcforgelabs.cloudflareaccess.com"
}

resource "cloudflare_workers_script" "edge" {
  account_id          = var.account_id
  script_name         = "clawrouter-edge"
  content_file        = "${local.bundle}/index.js"
  content_sha256      = filesha256("${local.bundle}/index.js")
  main_module         = "index.js"
  compatibility_date  = "2026-06-05"
  compatibility_flags = ["enable_request_signal"]

  # The live Worker has a 30 s CPU limit that upstream's wrangler.toml does
  # not set (set by hand before this stack; first plan, Deploy #1287 part D).
  # Keep it: without it the upload would drop it.
  limits = {
    cpu_ms = 30000
  }

  # The admin dashboard (upstream admin/dist), with the Worker first so its
  # Access and admin checks run before any asset is served (upstream
  # wrangler.toml [assets] run_worker_first = true).
  assets = {
    directory = "${local.bundle}/assets"
    config = {
      run_worker_first = true
    }
  }

  # The Durable Object classes exist already: live migration tag v5, which
  # is the last migration of release v0.5.0 (#1276 part C). No migration is
  # sent. A newer upstream migration goes here with old_tag = "v5".

  bindings = [
    { type = "plain_text", name = "CLAWROUTER_ACCESS_TEAM_DOMAIN", text = local.access_team_domain },
    { type = "assets", name = "ASSETS" },
    { type = "durable_object_namespace", name = "BUDGET_LEDGER", class_name = "BudgetLedgerObject" },
    { type = "durable_object_namespace", name = "USAGE_LEDGER", class_name = "UsageLedgerObject" },
    { type = "durable_object_namespace", name = "ACCESS_CONTROL", class_name = "PolicyBindingIndexObject" },
    { type = "durable_object_namespace", name = "GRANT_CREDENTIALS", class_name = "GrantCredentialObject" },
    { type = "durable_object_namespace", name = "CONTENT_CLEANUP", class_name = "ContentArchiveCleanupObject" },
    { type = "kv_namespace", name = "POLICY_KV", namespace_id = "5ffbe7ba418b4ab0b8961091cbb2ea11" },
    { type = "r2_bucket", name = "CONTENT_ARCHIVE", bucket_name = "clawrouter-content" },
    { type = "queue", name = "USAGE_QUEUE", queue_name = "clawrouter-usage" },
  ]

  # The admin token hash (CLAWROUTER_ADMIN_TOKEN_SHA256) and the other vars
  # (Access audience tag, admin emails, default tenant,
  # content retention, deploy env) were set by hand and stay as they are on
  # each upload, as upstream's keep_vars = true does. The audience tag must
  # stay the tag of the Access app in tofu/clawrouter-access. Moving the vars
  # into this stack is a follow-up.
  keep_bindings = ["secret_text", "plain_text"]

  # The bindings are kept exactly as live on each upload: the upload sends
  # the bindings in state. The first plan (Deploy #1287 part D) showed why.
  # The import reads the live list in another order, with the hand-set
  # plain_text vars in it, so the list above diffs by position and would
  # drop the vars from state. Cloudflare also fills in the Durable Object
  # namespace ids, which the provider then plans as unknown (as in
  # tofu/clawsweeper-worker, Deploy #517). The list above is the set that
  # live has besides the remaining vars. Moving those into this stack (in name
  # order, then this ignore removed) is a follow-up.
  lifecycle {
    ignore_changes = [bindings]

    # Check the refreshed list by name even when ignoring positional changes.
    # A stale issuer makes every Staff login fail after Access accepts it.
    postcondition {
      condition = try([
        for b in self.bindings : b.type == "plain_text" && b.text == local.access_team_domain
        if b.name == "CLAWROUTER_ACCESS_TEAM_DOMAIN"
      ] == [true], false)
      error_message = "ClawRouter requires exactly one plaintext Access team domain matching the reviewed issuer. Reconcile the live binding before deploying."
    }
  }
}

# wrangler made the Worker before this stack, so the first apply adopts it.
# After that the block is a no-op; it stays so that a lost state can be
# rebuilt by import (as tofu/clawsweeper-worker does).
import {
  to = cloudflare_workers_script.edge
  id = "${var.account_id}/clawrouter-edge"
}
