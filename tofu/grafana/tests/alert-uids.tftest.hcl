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

# Independent snapshot from the live rules and version history after #2828.
# Check the rendered resource by name, irrespective of list position.
run "keep_existing_alert_links" {
  command = plan

  assert {
    condition = alltrue([
      for row in csvdecode(file("${path.module}/tests/alert-uids-2026-12-29.csv")) :
      lookup({ for r in grafana_rule_group.group[row.group].rule : r.name => r.uid }, row.name, "") == row.current_uid
    ])
    error_message = "A health or security rule lost its published UID. Check the live mapping before changing identities."
  }

  assert {
    condition = length(distinct(flatten([
      for group in values(local.alert_rule_uids) : values(group)
    ]))) == sum([for group in values(local.alert_rule_uids) : length(group)])
    error_message = "Each pinned alert must have a unique UID across both groups."
  }
}
