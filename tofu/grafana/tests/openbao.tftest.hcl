# The missing OpenBao host rule (24 Dec 2026: the unseal box was off for
# about 30 minutes and no OpenBao alert fired, because "OpenBao down" has no row
# for a host whose up series disappears). Plans against a fake provider:
# no credential, no network. Run from tofu/grafana:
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

run "openbao_host_silent_pages_after_five_minutes" {
  command = plan

  assert {
    condition = length([
      for r in grafana_rule_group.group["security"].rule : r
      if r.name == "OpenBao host silent" && r.labels.severity == "critical" && r.for == "0s" && r.no_data_state == "OK"
      && strcontains(jsondecode(r.data[0].model).expr, "last_over_time(timestamp(up{job=")
      && strcontains(jsondecode(r.data[0].model).expr, "host=~")
      && strcontains(jsondecode(r.data[0].model).expr, "> bool 300")
      && strcontains(jsondecode(r.data[0].model).expr, ") or on (host)")
      && strcontains(jsondecode(r.data[0].model).expr, "label_replace(vector(1)")
      && strcontains(r.annotations.summary, "{{ $labels.host }}")
    ]) == 1
    error_message = "OpenBao host silent is one critical rule on the openbao up series, 5 minutes stale, naming the host."
  }

  assert {
    condition = local.openbao_hosts == tolist([
      "prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3",
      "prod-forge-openbao-4", "prod-forge-openbao-5", "prod-forge-openbao-unseal",
    ])
    error_message = "The expected hosts are the six OpenBao hosts from var.alloy_hosts."
  }

  assert {
    condition     = strcontains(local.openbao_host_re, "prod-forge-openbao-unseal") && !strcontains(local.openbao_host_re, "drill")
    error_message = "The staleness check is filtered to the six live hosts, so the drill host cannot fire it."
  }

  assert {
    condition = length([
      for r in grafana_rule_group.group["security"].rule : r
      if r.name == "OpenBao down" && r.labels.severity == "critical" && r.for == "3m" && r.no_data_state == "OK"
    ]) == 1
    error_message = "OpenBao down stays the critical rule for a host still reporting up = 0."
  }

  assert {
    condition     = length([for r in grafana_rule_group.group["security"].rule : r if r.name == "Host silent" && r.labels.severity == "high"]) == 1
    error_message = "Host silent stays the high backstop for every host."
  }
}
