locals {
  contracts = jsondecode(file("${path.module}/clients.json"))
  clients = merge([
    for stack, c in local.contracts : {
      for mode in ["plan", "apply"] : "${stack}/${mode}" => {
        stack      = stack
        mode       = mode
        scopes     = c[mode]
        tags       = mode == "apply" ? c.tags : []
        secret_env = c.secret_env
      } if contains(keys(c), mode) && (!c.box || var.enable_box_clients)
    }
  ]...)
  retained = merge([
    for g in var.generations : {
      for key, c in local.clients : "${key}/${g}" => merge(c, { generation = g, destination = key })
    }
  ]...)
}

resource "tailscale_oauth_client" "stack" {
  for_each = local.retained

  description = "platform-${each.value.stack}-${each.value.mode}-${each.value.generation}"
  scopes      = each.value.scopes
  tags        = each.value.tags

  lifecycle {
    prevent_destroy = true

    # Same rule as scripts/tailscale/place-clients check_contracts().
    precondition {
      condition = length(setintersection(toset(each.value.scopes), toset(["all", "all:read", "oauth_keys", "federated_keys", "policy_file"]))) == 0 && (
        "${each.value.stack}/${each.value.mode}" == "tailscale-identities/plan" ||
        length(setintersection(toset(each.value.scopes), toset(["oauth_keys:read", "federated_keys:read"]))) == 0
      )
      error_message = "clients.json gives a child a management scope; only the identities plan reader may read OAuth and federated keys."
    }
  }
}

# GitHub is a documented OIDC issuer. This opt-in declaration is NOT proof
# that the gateway forwards a token or that Tailscale accepts its exchange.
# No OAuth is removed when this candidate is enabled.
resource "tailscale_federated_identity" "logs_plan" {
  count = var.enable_github_plan_federation ? 1 : 0

  description = "platform-tailscale-logs-plan-federated"
  issuer      = "https://token.actions.githubusercontent.com"
  subject     = "repo:arcforgelabs/platform:ref:refs/heads/main"
  scopes      = ["log_streaming:read"]
  tags        = []
  custom_claim_rules = {
    repository         = "arcforgelabs/platform"
    ref                = "refs/heads/main"
    workflow_ref       = "arcforgelabs/platform/.github/workflows/plan.yml@refs/heads/main"
    event_name         = "push"
    runner_environment = "self-hosted"
  }

  lifecycle {
    prevent_destroy = true
  }
}
