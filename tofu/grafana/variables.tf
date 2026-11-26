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
    # OpenBao (README, Order step 4). Each voter reports once it is built.
    "prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3",
    "prod-forge-openbao-4", "prod-forge-openbao-5", "prod-forge-openbao-unseal",
  ]
}

variable "samuel_email" {
  type        = string
  description = "Where critical and high security alerts are emailed. From apply/grafana.env (TF_VAR_samuel_email), not in git."
}

variable "irm_enabled" {
  type        = bool
  default     = true
  description = "Grafana IRM phone push (irm.tf, README.md). False: the plan creates no IRM resource and adds no oncall block, and samuel-critical sends email only. Set true only after his phone steps and with var.irm_username set."
}

variable "irm_username" {
  type        = string
  default     = ""
  description = "Samuel's Grafana login name, the IRM user that critical alerts page. Not secret, but kept out of git like samuel_email: TF_VAR_irm_username in plan/grafana.env and apply/grafana.env (README.md, IRM gate). Required when irm_enabled is true."
}

variable "series_budget" {
  type        = number
  default     = 9000
  description = "Billed metric series above which a high alert goes out: a warning before the 10,000 that the Pro plan includes."
}

variable "plan_usd" {
  type        = number
  default     = 19
  description = "Grafana Cloud Pro plan price in US dollars a month, added to the overage for the month's spend."
}

variable "spend_page_usd" {
  type        = number
  default     = 120
  description = "Grafana Cloud spend this month (plan and overage) in US dollars above which a critical alert pages (Samuel, 17 Nov 2026)."
}

variable "overage_warn_usd" {
  type        = number
  default     = 5
  description = "Grafana Cloud month-to-date overage in US dollars above which a high alert (email) goes out while the overage grows."
}

variable "dns_check" {
  type        = bool
  default     = true
  description = "Synthetic Monitoring's check that arcforge.au's name servers are still Cloudflare's (synthetic.tf)."
}

variable "public_pages" {
  type        = map(string)
  description = "Public pages that Synthetic Monitoring loads every 5 minutes (synthetic.tf): name to HTTPS URL. A redirect is followed; the last page must answer 200."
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
  description = "The only name servers arcforge.au may have (from the Cloudflare edge plan)."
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
  description = "Install the Sentry data source and the console rules. Needs sentry_read_token, sentry_console_project_id and the plugin scope on the Cloud token. On since the Sentry gate (#1329); set false to turn it off."
  default     = true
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
  default     = "4512439208378368"
}

variable "sentry_plugin_version" {
  type        = string
  description = "grafana-sentry-datasource version from the Grafana catalogue. Keep it equal to the live version: a different value replaces the plugin installation (2.2.12 live on 25 Nov 2026; Grafana Cloud updated it from 2.2.11)."
  default     = "2.2.12"
}

variable "sentry_upgrade_line" {
  type        = number
  description = "Errors in 30 days above which the Team plan ask starts (half the free 5,000)."
  default     = 2500
}

variable "customers_dir" {
  type        = string
  description = "The customer files. A box with box_status: true gets an Alloy push token (alloy.tf)."
  default     = "../../customers"
}
