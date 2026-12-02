# Plans the stack against a fake provider: no credential, no network. Run
# from tofu/grafana:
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

run "irm_gate_off_is_email_only" {
  command = plan

  variables {
    irm_enabled = false
  }

  assert {
    condition     = length(grafana_oncall_integration.arcforge_critical) == 0 && length(grafana_oncall_escalation_chain.samuel_critical) == 0
    error_message = "With irm_enabled false, no IRM resource exists."
  }

  assert {
    condition     = length(grafana_contact_point.samuel_critical.oncall) == 0 && length(grafana_contact_point.samuel_critical.email) == 1
    error_message = "With irm_enabled false, samuel-critical sends email only."
  }
}

run "irm_gate_on_pages_through_the_integration" {
  command = plan

  variables {
    irm_enabled  = true
    irm_username = "samuel-test"
  }

  assert {
    condition     = length(grafana_contact_point.samuel_critical.oncall) == 1 && length(grafana_contact_point.samuel_critical.email) == 1
    error_message = "With irm_enabled true, samuel-critical posts to IRM and still emails."
  }

  assert {
    condition     = one(grafana_contact_point.samuel_critical.oncall[*].disable_resolve_message) == true
    error_message = "Grafana sends IRM no resolved message, so an open page keeps escalating."
  }

  assert {
    condition     = grafana_oncall_integration.arcforge_critical[0].type == "grafana_alerting" && grafana_oncall_integration.arcforge_critical[0].templates[0].resolve_signal == "{{ false }}"
    error_message = "The integration takes Grafana alerts and never resolves a group from the source."
  }

  assert {
    condition     = strcontains(grafana_oncall_integration.arcforge_critical[0].templates[0].grouping_key, "payload.groupKey") && strcontains(grafana_oncall_integration.arcforge_critical[0].templates[0].grouping_key, "startsAt")
    error_message = "A new firing opens a new IRM group, so an acknowledged old group cannot swallow its page."
  }

  assert {
    condition     = grafana_oncall_escalation.notify_samuel[0].position == 0 && grafana_oncall_escalation.notify_samuel[0].type == "notify_persons" && grafana_oncall_escalation.notify_samuel[0].important == true
    error_message = "The chain's first step pages Samuel as important at once."
  }

  assert {
    condition     = grafana_oncall_escalation.wait[0].position == 1 && grafana_oncall_escalation.repeat[0].position == 2 && grafana_oncall_escalation.repeat[0].type == "repeat_escalation"
    error_message = "The chain waits, then repeats until acknowledged."
  }
}

run "irm_gate_on_needs_a_username" {
  command = plan

  variables {
    irm_enabled  = true
    irm_username = ""
  }

  expect_failures = [data.grafana_oncall_user.samuel]
}

run "each_severity_has_its_own_route" {
  command = plan

  assert {
    condition     = [for p in grafana_notification_policy.root.policy : one(p.matcher[*].value)] == ["critical", "high", "warning"]
    error_message = "critical, high and warning each have a route."
  }

  assert {
    condition     = [for p in grafana_notification_policy.root.policy : p.repeat_interval if one(p.matcher[*].value) == "warning"] == ["1d"]
    error_message = "Warnings repeat once a day."
  }
}

run "gateway_triage_is_context_only" {
  command = plan

  assert {
    condition = alltrue([
      for rule in grafana_rule_group.group["security"].rule :
      rule.labels.severity == "critical" &&
      strcontains(rule.annotations.triage, "100300") &&
      strcontains(rule.annotations.triage, "100314") &&
      strcontains(rule.annotations.triage, "prod-forge-gateway") &&
      strcontains(rule.annotations.triage, "approval not verified") &&
      strcontains(rule.annotations.triage, "expected change not verified") &&
      strcontains(rule.annotations.triage, "https://arcforgelabs.grafana.net/explore?")
      if rule.name == "Wazuh critical event"
      ]) && length([
      for rule in grafana_rule_group.group["security"].rule :
      rule if contains(keys(rule.annotations), "triage")
    ]) == 1
    error_message = "Only the existing Critical Wazuh rule gets the gateway triage annotation."
  }
}
