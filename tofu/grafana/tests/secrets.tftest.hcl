# The key expiry rules (secrets.tf) against a fake provider: no credential,
# no network. Run from tofu/grafana:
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

run "only_recorded_expiries_use_the_pager" {
  command = plan

  assert {
    condition = {
      for r in grafana_rule_group.group["security"].rule : r.name => r.labels.severity
      if startswith(r.name, "Key ")
      } == {
      "Key due within 30 days" = "warning"
      "Key past its date"      = "{{ if eq $labels.why \"expires\" }}critical{{ else }}warning{{ end }}"
      "Key register not read"  = "high"
    }
    error_message = "Only an overdue expires label is critical. Upcoming dates are warnings, and a stale register stays high."
  }

  assert {
    condition = alltrue([
      for p in grafana_notification_policy.root.policy :
      p.contact_point == grafana_contact_point.samuel_high.name && p.repeat_interval == "1d"
      if one(p.matcher[*].value) == "warning"
    ]) && length(grafana_contact_point.samuel_high.oncall) == 0 && length(grafana_contact_point.samuel_high.email) == 1
    error_message = "Warning key dates use daily email with no phone integration, even with IRM enabled."
  }

  assert {
    condition = anytrue([
      for p in grafana_notification_policy.root.policy : p.contact_point == grafana_contact_point.samuel_critical.name
      if one(p.matcher[*].value) == "critical"
      ]) && strcontains(one([
        for r in grafana_rule_group.group["security"].rule : jsondecode(r.data[0].model).expr
        if r.name == "Key past its date"
    ]), "id, vendor, owner, kind, state, why, date")
    error_message = "The overdue rule keeps the why label and critical instances use the critical contact point."
  }

  assert {
    condition = alltrue([
      for r in grafana_rule_group.group["security"].rule :
      r.annotations.runbook == "https://github.com/arcforgelabs/platform/blob/main/docs/secrets/README.md" && r.labels.class == "security" && r.no_data_state == "OK"
      if startswith(r.name, "Key ")
    ])
    error_message = "Each key rule is in the security class, links the secret register runbook and is OK on no data."
  }

  assert {
    condition = alltrue([
      for r in grafana_rule_group.group["security"].rule :
      r.annotations.runbook == "https://github.com/arcforgelabs/platform/blob/main/ansible/roles/wazuh-manager/README.md"
      if !startswith(r.name, "Key ") && r.name != "Gateway silent" && !startswith(r.name, "Grafana Cloud ")
    ])
    error_message = "The other security rules keep the Wazuh runbook."
  }

  assert {
    condition = alltrue([
      for r in grafana_rule_group.group["security"].rule :
      r.annotations.runbook == "https://github.com/arcforgelabs/platform/blob/main/tofu/grafana/README.md#grafana-cloud-spend" && r.labels.severity == (r.name == "Grafana Cloud spend over limit" ? "critical" : "high")
      if startswith(r.name, "Grafana Cloud ")
    ])
    error_message = "The Grafana Cloud spend rules link the spend runbook; only the spend limit pages (critical), the rest send email (high)."
  }

  assert {
    condition = alltrue([
      for r in grafana_rule_group.group["security"].rule :
      length(regexall("\\{\\{", replace(join(" ", values(r.annotations)), "/\\{\\{ \\$labels\\.(id|vendor|owner|why|date) \\}\\}/", ""))) == 0
      if startswith(r.name, "Key ")
    ])
    error_message = "Key alert text holds only the id, vendor, owner, why and date labels: no title, note, scope or place."
  }

  assert {
    condition = alltrue([
      for r in grafana_rule_group.group["security"].rule :
      strcontains(jsondecode(r.data[0].model).expr, "arcforge_secret_") && strcontains(jsondecode(r.data[0].model).expr, "collector=\"alloy\"")
      if startswith(r.name, "Key ")
    ])
    error_message = "Each key rule reads the register series that Alloy sends."
  }

  assert {
    condition     = strcontains(one([for r in grafana_rule_group.group["security"].rule : jsondecode(r.data[0].model).expr if r.name == "Key register not read"]), "up{collector=\"alloy\",host=\"prod-forge-gateway\"}")
    error_message = "A register that was never read fires only while the gateway's Alloy reports, so a silent gateway pages once, through Host silent."
  }
}
