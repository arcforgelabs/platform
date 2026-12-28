# Plans the Sentry gate against a fake provider: no credential, no network.
#   tofu init -backend=false && tofu test

mock_provider "grafana" {}

mock_provider "grafana" {
  alias = "sm"
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
  samuel_email     = "test-address"
  irm_username     = "samuel-test"
  # The Sentry gate (sentry.tf) is on by default; its own runs turn it on.
  sentry_enabled = false
}

run "sentry_gate_off_adds_nothing" {
  command = plan

  assert {
    condition     = length(grafana_cloud_plugin_installation.sentry) == 0 && length(grafana_data_source.sentry) == 0 && length(grafana_rule_group.console) == 0 && length(grafana_folder.console) == 0
    error_message = "With sentry_enabled false, no Sentry resource exists."
  }
}

run "sentry_gate_on_reads_the_console_project" {
  command = plan

  variables {
    sentry_enabled            = true
    sentry_read_token         = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    sentry_console_project_id = "4512000000000001"
  }

  assert {
    condition     = grafana_cloud_plugin_installation.sentry[0].slug == "grafana-sentry-datasource" && grafana_data_source.sentry[0].type == "grafana-sentry-datasource"
    error_message = "The gate installs the official Sentry plugin and its data source."
  }

  assert {
    condition     = grafana_cloud_plugin_installation.sentry[0].version == "2.2.13"
    error_message = "The default must match the verified Grafana Cloud installation to avoid replacing Sentry."
  }

  assert {
    condition     = jsondecode(grafana_data_source.sentry[0].json_data_encoded).orgSlug == "arcforgelabs"
    error_message = "The data source reads the arcforgelabs organisation."
  }

  assert {
    condition     = [for r in grafana_rule_group.console[0].rule : r.labels.severity] == ["high", "warning", "info"]
    error_message = "Console error is high (email), the upgrade line is warning, New purchase is info."
  }

  assert {
    condition     = jsondecode(grafana_rule_group.console[0].rule[0].data[0].model).projectIds == ["4512000000000001"]
    error_message = "Console error reads only the console project."
  }

  assert {
    condition     = [for r in grafana_rule_group.console[0].rule : r.data[0].query_type] == [for r in grafana_rule_group.console[0].rule : jsondecode(r.data[0].model).queryType]
    error_message = "Each Sentry query must set query_type to its model queryType, as Grafana stores it."
  }

  assert {
    condition     = strcontains(jsondecode(grafana_rule_group.console[0].rule[0].data[0].model).issuesQuery, "!has:notice") && strcontains(jsondecode(grafana_rule_group.console[0].rule[2].data[0].model).issuesQuery, "notice:purchase")
    error_message = "A purchase notice is not a console error; New purchase reads only purchase notices."
  }

  assert {
    condition     = jsondecode(grafana_rule_group.console[0].rule[1].data[2].model).conditions[0].evaluator.params == [2500]
    error_message = "The upgrade line is 2,500 errors in 30 days."
  }
}

run "sentry_gate_needs_its_inputs" {
  command = plan

  variables {
    sentry_enabled = true
  }

  expect_failures = [grafana_data_source.sentry]
}
