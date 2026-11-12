# Grafana IRM phone pager ("Grafana phone pager" design, 12 Nov 2026, README.md).
# Critical alerts post from contact point samuel-critical (security.tf) to
# the IRM integration arcforge-critical. Its default route starts the
# escalation chain samuel-critical: notify Samuel as important at once,
# wait, then repeat until he acknowledges. His important personal rules
# send a critical push to the Grafana IRM app first, then a phone call.
#
# Gate: everything here has count 0 until var.irm_enabled is true. Set it
# true only after Samuel's phone steps (README.md, Phone hand steps).
# The IRM resources need IRM roles on the existing Grafana service account
# (README.md, Permissions). A missing role can show at plan (the user
# lookup, and the refresh after the first apply) or at apply (create).
#
# Order: IRM puts a new step or rule at its position and moves the later
# ones down. So each step and each rule depends_on the one before it, and
# tofu creates them one at a time in position order.

locals {
  irm = var.irm_enabled ? 1 : 0
}

data "grafana_oncall_user" "samuel" {
  count    = local.irm
  username = var.irm_username

  lifecycle {
    precondition {
      condition     = var.irm_username != ""
      error_message = "Set var.irm_username (Samuel's Grafana login) before irm_enabled is true. Samuel places TF_VAR_irm_username in plan/grafana.env and apply/grafana.env (README.md, IRM gate)."
    }
  }
}

resource "grafana_oncall_escalation_chain" "samuel_critical" {
  count = local.irm
  name  = "samuel-critical"
}

# Step 0: page Samuel at once. important = true starts his important
# personal rules below. There is no quiet first step.
resource "grafana_oncall_escalation" "notify_samuel" {
  count               = local.irm
  escalation_chain_id = grafana_oncall_escalation_chain.samuel_critical[0].id
  position            = 0
  type                = "notify_persons"
  persons_to_notify   = [data.grafana_oncall_user.samuel[0].id]
  important           = true
}

# Step 1: give him 15 minutes to acknowledge. His personal rules call him
# 5 minutes into this wait.
resource "grafana_oncall_escalation" "wait" {
  count               = local.irm
  escalation_chain_id = grafana_oncall_escalation_chain.samuel_critical[0].id
  position            = 1
  type                = "wait"
  duration            = 900

  depends_on = [grafana_oncall_escalation.notify_samuel]
}

# Step 2: start the chain again. Only an acknowledge (or a resolve by
# hand) stops it. IRM limits how many times a chain repeats; the gate
# test shows the real count.
resource "grafana_oncall_escalation" "repeat" {
  count               = local.irm
  escalation_chain_id = grafana_oncall_escalation_chain.samuel_critical[0].id
  position            = 2
  type                = "repeat_escalation"

  depends_on = [grafana_oncall_escalation.wait]
}

resource "grafana_oncall_integration" "arcforge_critical" {
  count = local.irm
  name  = "arcforge-critical"
  type  = "grafana_alerting"

  default_route {
    escalation_chain_id = grafana_oncall_escalation_chain.samuel_critical[0].id
  }

  templates {
    # One alert group per Grafana notification group and firing. The
    # critical route groups by alertname, rule_id and agent_name
    # (security.tf), so a burst of one Wazuh rule on one host is one page,
    # not one page per address.
    #
    # The key also holds the earliest startsAt of the alerts in the
    # notification. Nothing resolves an IRM group from the source (see
    # resolve_signal). Without startsAt, a group that Samuel acknowledged
    # and did not resolve would take each later firing of the same rule on
    # the same host, and that firing would not page. With startsAt, a new
    # firing after Grafana resolved the old one opens a new group and pages.
    # Repeat notifications of one firing keep the same startsAt, so they
    # stay in one group. min, not the first alert: the alert order in a
    # notification is not fixed.
    grouping_key = "{{ payload.groupKey }} {{ payload.alerts | map(attribute='startsAt') | min }}"

    # Never resolve from the source. A Wazuh event rule counts lines in a
    # 5-minute window, so Grafana sends "resolved" about 5 minutes after a
    # one-off event such as a sudoers change. If IRM resolved
    # the group on that, the chain would stop before Samuel saw the page.
    # So the group stays open and keeps escalating until he acknowledges,
    # and he resolves it by hand when he has dealt with it. Two stock
    # settings do this: this template, and disable_resolve_message on the
    # samuel-critical oncall block (security.tf). The other stock option,
    # longer event windows, would also keep the email alert open and still
    # let IRM resolve.
    # Cost: a state rule (for example "OpenBao down") that recovers before
    # he acknowledges keeps paging until he acknowledges. The email shows
    # "resolved". A missed page costs more than a page for a fault that
    # has gone.
    resolve_signal = "{{ false }}"

    # The phone shows labels only. rule_description can hold user names,
    # source addresses and customer account ids, and a push
    # passes through the phone vendor's push service. The full text stays
    # in Grafana, the IRM app and the email.
    mobile_app {
      title   = "[critical] {{ payload.commonLabels.alertname | default('alert') }} {{ payload.commonLabels.rule_id | default('') }} {{ payload.commonLabels.agent_name | default('') }}"
      message = "Open the alert group in Grafana IRM. Runbook: {{ payload.commonAnnotations.runbook | default('tofu/grafana/README.md') }}"
    }
    phone_call {
      title = "Arc Forge critical alert {{ payload.commonLabels.alertname | default('') }}"
    }
    sms {
      title = "[critical] {{ payload.commonLabels.alertname | default('alert') }} {{ payload.commonLabels.rule_id | default('') }} {{ payload.commonLabels.agent_name | default('') }}"
    }
  }
}

# Samuel's important personal rules: a critical push first (it can
# override Do Not Disturb when he allows it in the app), then a phone call
# 5 minutes later if he has not acknowledged. The call needs a verified
# phone number in his IRM profile (README.md, Phone hand steps).
resource "grafana_oncall_user_notification_rule" "samuel_push" {
  count     = local.irm
  user_id   = data.grafana_oncall_user.samuel[0].id
  position  = 0
  important = true
  type      = "notify_by_mobile_app_critical"
}

resource "grafana_oncall_user_notification_rule" "samuel_wait" {
  count     = local.irm
  user_id   = data.grafana_oncall_user.samuel[0].id
  position  = 1
  important = true
  type      = "wait"
  duration  = 300

  depends_on = [grafana_oncall_user_notification_rule.samuel_push]
}

resource "grafana_oncall_user_notification_rule" "samuel_call" {
  count     = local.irm
  user_id   = data.grafana_oncall_user.samuel[0].id
  position  = 2
  important = true
  type      = "notify_by_phone_call"

  depends_on = [grafana_oncall_user_notification_rule.samuel_wait]
}
