# The console's online light (alloy.tf): a box with box_status: true gets a
# push token, and the console's read token sees the status series only.
# Plans against a fake provider: no credential, no network.

mock_provider "grafana" {}

run "long_outages_are_separate_from_the_existing_ten_minute_alert" {
  command = plan

  # Match the account Keycloak provisions for staff.
  assert {
    condition = (
      length(grafana_rule_group.group["fleet"].rule) == 2 &&
      alltrue([for r in grafana_rule_group.group["fleet"].rule : contains(["warning", "high"], r.labels.severity)]) &&
      strcontains(local.fleet_rules["Box offline for a day"][1], "arcforge_box_expected") &&
      one([for account in regexall("(?m)^ *internal_account_id *= *\"(c[0-9a-hjkmnp-tv-z]{5})\" *$", file("../keycloak/internal.tf")) :
        local.expected_metric == "arcforge_box_expected{${local.inventory_source},box!=\"${account[0]}\"}" &&
        length(regexall(account[0], local.expected_live)) == 2 &&
        !strcontains(local.fleet_rules["Box inventory stale"][1], account[0])
      ]) &&
      strcontains(local.fleet_rules["Box offline for a day"][1], "23h45m") &&
      strcontains(local.fleet_rules["Box offline for a day"][1], "arcforge_box_inventory_timestamp_seconds") &&
      strcontains(local.fleet_rules["Box inventory stale"][1], "absent(")
    )
    error_message = "Long outages need a current inventory and a separate email when that inventory is missing."
  }
}

mock_provider "grafana" {
  alias = "sm"
}

variables {
  state_passphrase = "test-passphrase-that-is-long-enough-000"
  samuel_email     = "test-address"
  irm_username     = "samuel-test"
  sentry_enabled   = false
  customers_dir    = "tests/fixtures/customers"
}

run "every_box_gets_a_push_token_unless_box_status_false" {
  command = plan

  assert {
    condition     = contains(keys(grafana_cloud_access_policy_token.alloy), "prod-gw-cstat1-01")
    error_message = "A managed box gets its own Alloy push token by default."
  }

  assert {
    condition     = !contains(keys(grafana_cloud_access_policy_token.alloy), "prod-gw-bquiet-01")
    error_message = "A box with box_status: false gets no token."
  }

  assert {
    condition     = contains(keys(grafana_cloud_access_policy_token.alloy), "prod-forge-gateway")
    error_message = "Our own hosts keep their tokens."
  }
}

run "the_console_reads_the_status_series_only" {
  command = plan

  assert {
    condition = (
      grafana_cloud_access_policy.box_status_read.scopes == toset(["metrics:read"]) &&
      one([for lp in one(grafana_cloud_access_policy.box_status_read.realm).label_policy : lp.selector]) == "{collector=\"alloy-status\"}"
    )
    error_message = "The console's token reads metrics only, and only collector=\"alloy-status\"."
  }
}

# Box stats (box.tf, #1543): six support rules for customer boxes. None may
# page a phone, and each names the box id only.
run "box_stats_rules_email_only_and_name_the_box" {
  command = plan

  assert {
    condition     = length(grafana_rule_group.group["box"].rule) == 6
    error_message = "The box folder has the six support rules of box-telemetry.md section 5."
  }

  assert {
    condition     = alltrue([for r in grafana_rule_group.group["box"].rule : contains(["high", "warning"], r.labels.severity)])
    error_message = "A customer box rule is email only: high or warning, never critical."
  }

  assert {
    condition     = alltrue([for r in grafana_rule_group.group["box"].rule : strcontains(r.annotations.summary, "{{ $labels.box }}")])
    error_message = "Each box rule names the box id."
  }
}

run "fleet_uses_status_inventory_without_archived_or_opted_out_boxes" {
  command = plan

  assert {
    condition     = local.expected_boxes == tolist(["cstat1"]) && strcontains(local.missing_now, "or on (box)") && strcontains(local.missing_now, "cstat1")
    error_message = "Keep the expected box even without a day of samples."
  }

  assert {
    condition = (
      jsondecode(grafana_dashboard.fleet.config_json).schemaVersion == 39 &&
      !can(jsondecode(grafana_dashboard.fleet.config_json).templating.list[0].options) &&
      !can(jsondecode(grafana_dashboard.fleet.config_json).annotations) &&
      length(jsondecode(grafana_dashboard.fleet.config_json).panels) == 9 &&
      jsondecode(grafana_dashboard.fleet.config_json).panels[8].targets[0].expr == local.missing_now &&
      !strcontains(grafana_dashboard.fleet.config_json, "bquiet") &&
      !strcontains(grafana_dashboard.fleet.config_json, "barch1")
    )
    error_message = "The fleet snapshot must leave out archived and opted-out inventory entries."
  }
}
