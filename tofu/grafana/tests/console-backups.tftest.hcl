# The console database copy rules (console-backups.tf) against a fake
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

run "console_copy_rules_email_and_are_ok_while_the_copy_is_off" {
  command = plan

  assert {
    condition = {
      for r in grafana_rule_group.group["health"].rule : r.name => r.labels.severity
      if startswith(r.name, "Console database ")
      } == {
      "Console database copy old"             = "high"
      "Console database restore test failing" = "high"
      "Console database copy check not run"   = "high"
    }
    error_message = "Three console copy rules, each high (email)."
  }

  assert {
    condition = alltrue([
      for r in grafana_rule_group.group["health"].rule :
      r.no_data_state == "OK" && endswith(r.annotations.runbook, "tofu/console/README.md#nightly-copy")
      if startswith(r.name, "Console database ")
    ])
    error_message = "No data (the copy is off) is OK, and each rule links the console README."
  }

  assert {
    condition = alltrue([
      for r in grafana_rule_group.group["health"].rule :
      strcontains(jsondecode(r.data[0].model).expr, r.name == "Console database copy old" ? "> bool 93600" : "> bool 180000")
      if startswith(r.name, "Console database ")
    ])
    error_message = "The copy alert is at 26 hours, the restore test and check alerts at 50 hours."
  }
}

run "after_go_live_the_check_alerts_on_no_data" {
  command = plan
  variables { console_pg_backups_live = true }

  assert {
    condition = {
      for r in grafana_rule_group.group["health"].rule : r.name => r.no_data_state
      if startswith(r.name, "Console database ")
      } == {
      "Console database copy old"             = "OK"
      "Console database restore test failing" = "OK"
      "Console database copy check not run"   = "Alerting"
    }
    error_message = "Once live, a missing check metric alerts; the two age rules stay OK on no data."
  }
}
