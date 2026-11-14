variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/grafana.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "stack_slug" {
  type        = string
  description = "Grafana Cloud stack."
  default     = "arcforgelabs"
}

variable "alloy_hosts" {
  type        = set(string)
  description = "Hosts that get their own Alloy push token (ansible/inventory/hosts.yml). Customer hosts join only after Samuel's step 10 yes."
  default = [
    "wazuh-1", "prod-forge-gateway", "prod-staff-keycloak", "prod-keycloak",
    # OpenBao (README, Order step 4). -2 and -3 report once they are built.
    "prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3", "prod-forge-openbao-unseal",
  ]
}

variable "samuel_email" {
  type        = string
  description = "Where critical and high security alerts are emailed. From apply/grafana.env (TF_VAR_samuel_email), not in git."
}

variable "irm_enabled" {
  type        = bool
  default     = false
  description = "Grafana IRM phone push (irm.tf, README.md). False: the plan creates no IRM resource and adds no oncall block, and samuel-critical sends email only. Set true only after his phone steps and with var.irm_username set."
}

variable "irm_username" {
  type        = string
  default     = ""
  description = "Samuel's Grafana login name, the IRM user that critical alerts page. Not secret, but kept out of git like samuel_email: TF_VAR_irm_username in plan/grafana.env and apply/grafana.env (README.md, IRM gate). Required when irm_enabled is true."
}

variable "series_budget" {
  type        = number
  default     = 15000
  description = "Active metric series above which a warning goes out (Pro plan, about US$52 a month at this level)."
}

variable "dns_check" {
  type        = bool
  default     = true
  description = "Synthetic Monitoring's check that arcforge.au's name servers are still Cloudflare's (synthetic.tf, platform#203)."
}

variable "public_pages" {
  type        = map(string)
  description = "Public pages that Synthetic Monitoring loads every 5 minutes (synthetic.tf, platform#155): name to HTTPS URL. A redirect is followed; the last page must answer 200."
  default = {
    arcforge-au = "https://arcforge.au"
    team        = "https://team.arcforge.au/chat/arc"
    gandalf     = "https://gandalf.arcforge.au/"
    wit         = "https://gxzykqqpbg.arcforge.space/chat/wit"
  }
}

variable "arcforge_nameservers" {
  type        = list(string)
  default     = ["burt.ns.cloudflare.com", "hazel.ns.cloudflare.com"]
  description = "The only name servers arcforge.au may have (platform#155 comment from the Cloudflare edge plan)."
}

variable "public_signin_check" {
  type        = bool
  default     = false
  description = "Turn on Synthetic Monitoring's public check of accounts.arcforge.au (synthetic.tf). Set true once the customer Keycloak is live."
}

# Sentry gate (sentry.tf, README). Off by default: no plugin, data source,
# folder or rule.
variable "sentry_enabled" {
  type        = bool
  description = "Install the Sentry data source and the console rules. Needs sentry_read_token, sentry_console_project_id and the plugin scope on the Cloud token."
  default     = false
}

variable "sentry_read_token" {
  type        = string
  description = "Token of the Sentry internal integration Grafana: read only (Project, Issue & Event, Organization). place-key TF_VAR_sentry_read_token."
  default     = ""
  sensitive   = true
}

variable "sentry_org" {
  type        = string
  description = "Sentry organisation slug."
  default     = "arcforgelabs"
}

variable "sentry_console_project_id" {
  type        = string
  description = "Numeric id of the Sentry project console. Not secret: set by pull request once the project exists."
  default     = ""
}

variable "sentry_plugin_version" {
  type        = string
  description = "grafana-sentry-datasource version from the Grafana catalogue."
  default     = "2.2.10"
}

variable "sentry_upgrade_line" {
  type        = number
  description = "Errors in 30 days above which the Team plan ask starts (half the free 5,000)."
  default     = 2500
}

check "sentry_gate_inputs" {
  assert {
    condition     = !var.sentry_enabled || (can(regex("^[0-9a-f]{64}$", var.sentry_read_token)) && can(regex("^[0-9]+$", var.sentry_console_project_id)))
    error_message = "sentry_enabled needs sentry_read_token (64 hex) and a numeric sentry_console_project_id."
  }
}
