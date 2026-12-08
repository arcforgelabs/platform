# Key expiry reminders from the secret register (docs/secrets/README.md,
# Alerts). Key dates are maintenance reminders: warning-level email only,
# including overdue review and rotation dates. A daily timer on prod-forge-gateway
# (gateway-runner role, tasks/secret-register.yml) writes one
# arcforge_secret_next_date_timestamp_seconds series per live or retire row
# into Alloy's text file folder. Its labels are the row id, vendor, owner,
# kind, state, why (the date field) and date. The rules are built by the
# rule group in security.tf, in the security folder.

locals {
  secret_host = "prod-forge-gateway"
  secret_by   = "id, vendor, owner, kind, state, why, date"
  # Seconds from now to each row's next date (UTC midnight). Below 0 means
  # the date has come.
  secret_left = "(max by (${local.secret_by}) (arcforge_secret_next_date_timestamp_seconds{collector=\"alloy\"}) - time())"

  # The alert shows labels only: never a title, a note, a scope or a place.
  secret_annotations = {
    key     = "{{ $labels.id }}"
    owner   = "{{ $labels.owner }}"
    why     = "{{ $labels.why }}"
    date    = "{{ $labels.date }}"
    runbook = "https://github.com/arcforgelabs/platform/blob/main/docs/secrets/README.md"
  }

  # Same shape as local.security_rules, plus the annotations (element 7).
  secret_rules = {
    "Key due within 30 days" = [
      local.prom,
      "(${local.secret_left} <= bool 2592000) and ${local.secret_left} > 0",
      "warning", "5m", "OK",
      "Key {{ $labels.id }} ({{ $labels.vendor }}): {{ $labels.why }} on {{ $labels.date }}. Owner: {{ $labels.owner }}",
      "gt",
      local.secret_annotations,
    ]
    # An overdue date is still a maintenance reminder, not proof of an
    # outage or compromise. Keep it visible and send warning email daily;
    # never send it to the critical phone escalation chain.
    "Key past its date" = [
      local.prom,
      "${local.secret_left} <= bool 0",
      "warning", "5m", "OK",
      "Key {{ $labels.id }} ({{ $labels.vendor }}): {{ $labels.why }} date {{ $labels.date }} has come. Owner: {{ $labels.owner }}",
      "gt",
      local.secret_annotations,
    ]
    # The reader did not run for 2 days, or never ran. The second half is 1
    # while the gateway's Alloy reports and there is no register series at
    # all: a timer that never started. When the gateway's Alloy is silent,
    # the query has no data and the state is OK: "Host silent" pages for
    # that, so this rule does not page twice. Before Alloy runs on the
    # gateway (Deploy #728) this rule stays quiet.
    "Key register not read" = [
      local.prom,
      "(time() - max(arcforge_secret_register_last_run_timestamp_seconds{collector=\"alloy\"}) > bool 172800) or (max(up{collector=\"alloy\",host=\"${local.secret_host}\"}) * 0 + 1)",
      "high", "1h", "OK",
      "${local.secret_host} has not read the secret register for 2 days, or never",
      "gt",
      { runbook = local.secret_annotations.runbook },
    ]
  }
}
