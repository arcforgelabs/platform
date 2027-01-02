# The same inputs as modules/customer-gateway, with a bare metal host in place
# of the Linode host. Keep the two files in step.
variable "client_id" {
  type        = string
  description = "The client ID: c and five Crockford base 32 characters, made once by scripts/customers/client-id new. It names the address, the Access app, the tunnel, the bucket and the host, and carries nothing about the client."

  validation {
    condition     = can(regex("^c[0-9abcdefghjkmnpqrstvwxyz]{5}$", var.client_id))
    error_message = "A client ID is c and five characters from 0-9 and a-z without i, l, o and u, for example c7k2mq. Make one with scripts/customers/client-id new."
  }
}

variable "box_id" {
  type        = string
  description = "The box ID: one Gateway of the account (customers/README.md, version 2). Null: the account's first box, which keeps the client ID, so no name moves. A new box is b and five characters, made by scripts/customers/client-id new --box."
  default     = null

  validation {
    condition     = var.box_id == null || can(regex("^b[0-9abcdefghjkmnpqrstvwxyz]{5}$", var.box_id)) || var.box_id == var.client_id
    error_message = "A box ID is the client ID (the first box) or b and five characters from 0-9 and a-z without i, l, o and u. Make one with scripts/customers/client-id new --box."
  }
}

variable "instance" {
  type        = string
  description = "Two digits. A replacement Gateway is built as the next instance beside the old one, which is deleted after its restore test."
  default     = "01"

  validation {
    condition     = can(regex("^[0-9]{2}$", var.instance))
    error_message = "Two digits, for example 01."
  }
}

variable "login" {
  type        = string
  description = "How staff sign in. email_code is Cloudflare's one-time PIN. arcforge is the Arc Forge sign-in (Keycloak, tofu/keycloak): one sign-in for every claw and the console. Google and Microsoft come later, through Keycloak, when the customer's admin makes the login."

  validation {
    condition     = contains(["email_code", "arcforge"], var.login)
    error_message = "Only email_code and arcforge are built today. Google and Microsoft need the customer's own identity provider first."
  }
}

variable "staff_email_domain" {
  type        = string
  description = "Staff email domain, for example acme.com.au. Empty when staff_emails is used. Only for email_code: an arcforge account admits its Keycloak Organization members."
  default     = ""

  validation {
    condition     = var.login != "arcforge" || var.staff_email_domain == ""
    error_message = "An arcforge customer file has no staff list: the account's members come from Keycloak (customers/README.md, version 2)."
  }
}

variable "staff_emails" {
  type        = list(string)
  description = "Staff email addresses. Also OpenClaw's allowUsers list. Only for email_code: an arcforge account admits its Keycloak Organization members."
  default     = []

  validation {
    condition     = var.login != "arcforge" || length(var.staff_emails) == 0
    error_message = "An arcforge customer file has no staff list: the account's members come from Keycloak (customers/README.md, version 2)."
  }
}

variable "agent_name" {
  type        = string
  description = "The agent's name. Used by the Ansible role, kept here so the host record is complete."
}

variable "ssh_named_support" {
  type        = bool
  default     = false
  description = "Require a named identity for human SSH support."
}

variable "ssh_support_email" {
  type        = string
  sensitive   = true
  default     = null
  description = "Protected sign-in for the dedicated SSH policy."
}

variable "support_group_id" {
  type        = string
  description = "The shared Arc Forge support Access group, made once by the root stack."
}

variable "account_id" {
  type        = string
  description = "Cloudflare account."
}

variable "zone_id" {
  type        = string
  description = "The arcforge.space zone."
}

variable "zone_name" {
  type        = string
  description = "The customer-only domain."
}

variable "team_name" {
  type        = string
  description = "The Zero Trust team name. cloudflared checks the Access token for this team."
}

variable "identity_provider_id" {
  type        = string
  description = "The Access login method for this customer. The only one on the app, so Access skips the chooser."
}

variable "gateway_ssh_public_key" {
  type        = string
  description = "The public half of the gateway's customers-deploy key, the only SSH key on the host. Not secret."
}

variable "build_service_token_id" {
  type        = string
  description = "The shared Access service token (made once by the root stack) that admits the gateway's build runs to sshd through the tunnel."
}

variable "support_until" {
  type        = string
  description = "The customer's support grant end, RFC 3339 (customers/<client id>.yaml support_access.until). Null: no support access."
  default     = null
  validation {
    condition     = var.support_until != "always"
    error_message = "A customer grant always ends."
  }
}

variable "region" {
  type        = string
  description = "Vultr Sydney."
  default     = "syd"
}

variable "plan" {
  type        = string
  description = "VX1 general purpose: 2 vCPU, 8 GB, 120 GB NVMe, about US$55.48 a month in Sydney. A new box starts here (Samuel, 27 November 2026: Team starts on 8 GB; 23 November 2026: start small, grow in place). A bigger plan is an in-place resize (Vultr: up only): vx1-m-2c-16g-120s (the first default, kept for boxes built on it), then the catalogue sizes team-plus and team-max (platform#814), written as the box's plan line by the order runner."
  default     = "vx1-g-2c-8g-120s"
  # null (a box with no plan line in its customer file) is the default.
  nullable = false

  validation {
    condition     = contains(["vx1-g-2c-8g-120s", "vx1-m-2c-16g-120s", "vx1-g-4c-16g-240s", "vx1-m-4c-32g-240s"], var.plan)
    error_message = "A team cloud box is vx1-g-2c-8g-120s, or one of the reviewed resize steps vx1-m-2c-16g-120s, vx1-g-4c-16g-240s and vx1-m-4c-32g-240s."
  }
}

variable "worktrees_gb" {
  type        = number
  description = "The NVMe block volume for the Btrfs worktree mount, in GB (US$0.10 a GB a month). It can grow in place."
  default     = 40

  validation {
    condition     = var.worktrees_gb >= 40 && var.worktrees_gb <= 1000
    error_message = "The worktree volume is 40 to 1,000 GB."
  }
}

variable "os_id" {
  type        = number
  description = "Ubuntu 26.04 LTS x64 (Vultr /v2/os id 2760), as BOX-OS-1 asks."
  default     = 2760
}

variable "hubspot" {
  type        = bool
  description = "The box file says hubspot: true: route ^/hubspot/webhook$ on the <box id>-hooks host to the Gateway."
  default     = false
}

variable "hooks_host" {
  type        = bool
  description = "The <box id>-hooks host (DNS name only, no route unless a webhook plugin is on). True for every box; false only in a box file whose rollout has not run yet."
  default     = true
}

variable "ssh_group_support" {
  type    = bool
  default = false
}

variable "ssh_support_group" {
  type    = object({ id = string })
  default = null
}

variable "direct_admin_boot" {
  description = "Opt-in for a single new generation with named, time-limited support."
  type = object({
    ca    = string
    email = string
  })
  default = null
}
