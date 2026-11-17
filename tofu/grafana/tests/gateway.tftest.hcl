# The gateway outage rule (17 Nov 2026 review). Plans against a fake
# provider: no credential, no network. Run from tofu/grafana:
#   tofu init -backend=false && tofu test

mock_provider "grafana" {}

mock_provider "grafana" {
  alias = "sm"
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
  samuel_email     = "test-address"
  irm_username     = "samuel-test"
  sentry_enabled   = false
}

run "gateway_silent_is_critical_after_five_minutes" {
  command = plan

  assert {
    condition = length([
      for r in grafana_rule_group.group["security"].rule : r
      if r.name == "Gateway silent" && r.labels.severity == "critical" && r.for == "0s" && r.no_data_state == "OK"
      && strcontains(jsondecode(r.data[0].model).expr, "host=\"prod-forge-gateway\"")
      && strcontains(jsondecode(r.data[0].model).expr, "> 300")
      && endswith(r.annotations.runbook, "platform-gateway-recovery/SKILL.md")
    ]) == 1
    error_message = "Gateway silent is one critical rule on the gateway's Alloy, after 5 minutes, with the recovery skill as runbook."
  }

  assert {
    condition     = length([for r in grafana_rule_group.group["security"].rule : r if r.name == "Host silent" && r.labels.severity == "high"]) == 1
    error_message = "Host silent stays the high rule for every host."
  }
}
