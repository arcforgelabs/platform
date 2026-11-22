# The "leak-guard" environment (platform#1306 step 6). It holds
# PLATFORM_DENY_KEY, the HMAC key of the one public-route deny list
# (scripts/public-guard/deny-hashes.txt; register row public-guard-deny-key).
# See scripts/leak-guard/README.md.
#
# Only a job on main can enter it. pull_request_target runs on main, so the
# public guard (.github/workflows/leak-guard.yml) and the trusted check
# (.github/workflows/prepublish-check.yml) get the secrets. A workflow on any
# other branch, same-repo branches too, is refused at the environment, so
# pull request code never gets the key. Any other job that needs the key
# (the plugin release stage) declares this environment too.
#
# This stack makes the environment and its branch rule only. The key never
# passes through OpenTofu state: it is placed under a Deploy record.
resource "github_repository_environment" "leak_guard" {
  repository          = "platform"
  environment         = "leak-guard"
  wait_timer          = 0
  can_admins_bypass   = false
  prevent_self_review = false

  deployment_branch_policy {
    protected_branches     = false
    custom_branch_policies = true
  }
}

resource "github_repository_environment_deployment_policy" "leak_guard_main" {
  repository     = "platform"
  environment    = github_repository_environment.leak_guard.environment
  branch_pattern = "main"
}
