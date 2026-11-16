# The "leak-guard" environment (platform#1306 step 6). It holds the two
# secrets of the leak guard: LEAK_GUARD_KEY (the HMAC key) and
# LEAK_GUARD_DENY (the deny list of keyed name digests). See
# scripts/leak-guard/README.md.
#
# Only a job on main can enter it. pull_request_target runs on main, so the
# public guard (.github/workflows/leak-guard.yml) and the trusted check
# (.github/workflows/prepublish-check.yml) get the secrets. A workflow on any
# other branch, same-repo branches too, is refused at the environment, so
# pull request code never gets the key.
#
# This stack makes the environment and its branch rule only. The secret
# values never pass through OpenTofu state: they are placed under a Deploy
# record (README.md, Leak guard key).
resource "github_repository_environment" "leak_guard" {
  repository          = "platform"
  environment         = "leak-guard"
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
