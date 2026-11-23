# Sorts every live server into code, hand, retire or unknown. Pure logic, no
# provider: the estate stack gives it the labels the clouds report, and the
# offline tests give it made-up labels.

terraform {
  required_version = "1.13.1"
}

variable "register" {
  type = map(object({
    vendor = string
    state  = string
    risk   = optional(number)
    job    = string
    path   = optional(string)
    stack  = optional(string)
    issue  = optional(number)
  }))
  description = "The servers map of register.yaml."

  validation {
    condition     = alltrue([for k, s in var.register : contains(["code", "hand", "retire"], s.state)])
    error_message = "Each state is code, hand or retire."
  }
  validation {
    condition     = alltrue([for k, s in var.register : contains(["linode", "vultr"], s.vendor)])
    error_message = "Each vendor is linode or vultr."
  }
  validation {
    condition     = alltrue([for k, s in var.register : s.state != "code" || s.stack != null])
    error_message = "A server in code names its stack."
  }
  validation {
    condition     = alltrue([for k, s in var.register : s.state == "code" || (s.path != null && s.risk != null && s.issue != null)])
    error_message = "A hand or retire server names its path, risk and issue."
  }
}

variable "customer_labels" {
  type        = set(string)
  description = "Linode labels that tofu/customers builds: prod-gw-<client id>-<instance> for each customers/<client id>.yaml."
}

variable "customer_metal_labels" {
  type        = set(string)
  description = "Vultr labels that tofu/customers builds: prod-gw-<box id>-<instance> for each box with build team-server (bare metal) or team-cloud (instance)."
  default     = []
}

variable "live" {
  type = list(object({
    vendor = string
    label  = string
  }))
  description = "Every server the clouds report."
}

locals {
  # A customer file claims its label. A register entry for the same label is
  # the old hand build, and must be renamed first (register.yaml).
  clash = sort([for l in setunion(var.customer_labels, var.customer_metal_labels) : l if contains(keys(var.register), l)])

  known = merge(
    { for l in var.customer_labels : l => { vendor = "linode", state = "code" } },
    { for l in var.customer_metal_labels : l => { vendor = "vultr", state = "code" } },
    { for l, s in var.register : l => { vendor = s.vendor, state = s.state } },
  )

  live_keys = toset([for s in var.live : "${s.vendor}/${s.label}"])

  unknown = sort([
    for s in var.live : "${s.vendor}/${s.label}"
    if !contains(keys(local.known), s.label) || try(local.known[s.label].vendor, "") != s.vendor
  ])

  by_state = {
    for st in ["code", "hand", "retire"] : st => sort([
      for s in var.live : s.label
      if contains(keys(local.known), s.label) && try(local.known[s.label].vendor, "") == s.vendor && local.known[s.label].state == st
    ])
  }

  # Register entries that are hand or retire but not live: gone, so the entry
  # should go too. Servers in code that are not built yet are not listed.
  gone = sort([for l, s in var.register : l if s.state != "code" && !contains(local.live_keys, "${s.vendor}/${l}")])

  # Hand builds and deletes, highest risk first.
  work = [
    for l in sort([for l, s in var.register : format("%03d %s", s.risk, l) if s.state != "code" && contains(local.live_keys, "${s.vendor}/${l}")]) :
    {
      label = split(" ", l)[1]
      state = var.register[split(" ", l)[1]].state
      risk  = var.register[split(" ", l)[1]].risk
      path  = var.register[split(" ", l)[1]].path
      issue = var.register[split(" ", l)[1]].issue
    }
  ]
}

output "unknown" {
  description = "Live servers in no register entry and no stack. Each fails the plan."
  value       = local.unknown

  precondition {
    condition     = length(local.unknown) == 0
    error_message = "Unknown servers: ${join(", ", local.unknown)}. Nothing may run that the code does not name. Add each one to tofu/estate/register.yaml with its path into code, or with state retire if it has no known purpose (rule 2)."
  }
}

output "clash" {
  description = "Labels claimed by both a customer file and a register entry."
  value       = local.clash

  precondition {
    condition     = length(local.clash) == 0
    error_message = "Claimed twice: ${join(", ", local.clash)}. Rename the hand-built box (<label>-hand) and its register entry before its customer file merges."
  }
}

output "in_code" {
  value = local.by_state["code"]
}

output "hand_built" {
  value = local.by_state["hand"]
}

output "to_retire" {
  value = local.by_state["retire"]
}

output "gone" {
  description = "Register entries with no live server. Delete them from register.yaml."
  value       = local.gone
}

output "work" {
  description = "Hand builds and deletes still live, highest risk first."
  value       = local.work
}

output "gate" {
  description = "Estate gate for servers: true when every live server is in code."
  value       = length(local.unknown) == 0 && length(local.by_state["hand"]) == 0 && length(local.by_state["retire"]) == 0
}
