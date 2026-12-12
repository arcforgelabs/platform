variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "This stack's own state passphrase, from secrets/tofu-state/vultr-identities.sops.yaml. platform-tofu sets it; never type it."

  validation {
    condition     = length(var.state_passphrase) >= 32
    error_message = "The state passphrase must be at least 32 characters."
  }
}

variable "email_domain" {
  type        = string
  default     = "arcforge.au"
  description = "Vultr wants an email for each user. A service user cannot sign in to the console, and no mailbox, group or alias may exist at vultr-<name>@ this domain, so a reset mail goes nowhere."
}

# One Vultr service user per job (one function per box). Vultr ACLs are
# account wide: an identity with servers access can change every server in
# the main account, not only its own. So each job gets its own key, and the
# Vultr audit log names the job, a leak is revoked without touching the
# others, and no identity holds more than its job needs.
variable "identities" {
  type = map(object({
    purpose  = string
    acl      = set(string)
    env_file = string
    env_name = string
  }))
  description = "Each service user: what it is for, its Vultr ACLs, and the gateway env file and name its key goes into (scripts/vultr/place-keys)."

  # Vultr adds subscriptions_view to a user that gets subscriptions, so the
  # code lists it too; without it every plan wants to take it away again.
  default = {
    # tofu/estate: lists servers, changes nothing.
    estate-read = {
      purpose  = "tofu/estate plan: list the main account's servers"
      acl      = ["subscriptions_view"]
      env_file = "plan/estate.env"
      env_name = "TF_VAR_vultr_api_key"
    }
    # tofu/work-gateway: the GPU work gateway.
    work-gateway = {
      purpose  = "tofu/work-gateway apply: the Vultr work gateway and its firewall"
      acl      = ["provisioning", "subscriptions", "subscriptions_view", "firewall"]
      env_file = "apply/work-gateway.env"
      env_name = "VULTR_API_KEY"
    }
    # tofu/wazuh-host: wazuh-1 and its firewall.
    wazuh-host = {
      purpose  = "tofu/wazuh-host apply: wazuh-1 and its firewall"
      acl      = ["provisioning", "subscriptions", "subscriptions_view", "firewall"]
      env_file = "apply/wazuh-host.env"
      env_name = "VULTR_API_KEY"
    }
    # scripts/testbox: stock Crabbox makes and deletes one
    # Internal test box per plan. No firewall: Crabbox makes none.
    testbox = {
      purpose  = "scripts/testbox sweep: Crabbox makes and deletes Internal test boxes"
      acl      = ["provisioning", "subscriptions", "subscriptions_view"]
      env_file = "apply/testbox.env"
      env_name = "VULTR_API_KEY"
    }
    # tofu/customers: a team server box is one bare metal
    # host (tofu/modules/team-server); a team cloud box is one instance, its
    # firewall group and its block volume (tofu/modules/team-cloud), so the
    # apply user also has the firewall ACL. The stack reads the key as a variable, so a plan
    # with no team server runs with no key placed.
    customers-read = {
      purpose  = "tofu/customers plan: read the team server hosts"
      acl      = ["subscriptions_view"]
      env_file = "plan/customers.env"
      env_name = "TF_VAR_vultr_api_key"
    }
    customers = {
      purpose  = "tofu/customers apply: team server bare metal hosts and team cloud instances"
      acl      = ["provisioning", "subscriptions", "subscriptions_view", "firewall"]
      env_file = "apply/customers.env"
      env_name = "TF_VAR_vultr_api_key"
    }
    # tofu/ci-runner: the own CI runner box ci-runner-1 and
    # its firewall group.
    ci-runner-read = {
      purpose  = "tofu/ci-runner plan: read ci-runner-1"
      acl      = ["subscriptions_view"]
      env_file = "plan/ci-runner.env"
      env_name = "VULTR_API_KEY"
    }
    ci-runner = {
      purpose  = "tofu/ci-runner apply: ci-runner-1 and its firewall"
      acl      = ["provisioning", "subscriptions", "subscriptions_view", "firewall"]
      env_file = "apply/ci-runner.env"
      env_name = "VULTR_API_KEY"
    }
    # tofu/chatwoot-host: the Chatwoot support desk box chatwoot-1 and its
    # firewall group (Citadel step 5).
    chatwoot-host-read = {
      purpose  = "tofu/chatwoot-host plan: read chatwoot-1"
      acl      = ["subscriptions_view"]
      env_file = "plan/chatwoot-host.env"
      env_name = "VULTR_API_KEY"
    }
    chatwoot-host = {
      purpose  = "tofu/chatwoot-host apply: chatwoot-1 and its firewall"
      acl      = ["provisioning", "subscriptions", "subscriptions_view", "firewall"]
      env_file = "apply/chatwoot-host.env"
      env_name = "VULTR_API_KEY"
    }
    sure-host-read = {
      purpose  = "tofu/sure-host plan: read sure-1"
      acl      = ["subscriptions_view"]
      env_file = "plan/sure-host.env"
      env_name = "VULTR_API_KEY"
    }
    sure-host = {
      purpose  = "tofu/sure-host apply: sure-1 and its firewall"
      acl      = ["provisioning", "subscriptions", "subscriptions_view", "firewall"]
      env_file = "apply/sure-host.env"
      env_name = "VULTR_API_KEY"
    }
  }

  validation {
    condition     = alltrue([for k in keys(var.identities) : can(regex("^[a-z][a-z0-9-]{1,30}$", k))])
    error_message = "An identity name is lower-case letters, digits and dashes."
  }

  # Never: manage_users (a key that can make users can make itself an
  # owner), billing, support, abuse, upgrade, dns. Add a new ACL here only
  # with Samuel's yes in the pull request.
  validation {
    condition = alltrue([for i in values(var.identities) : length(setsubtract(i.acl, [
      "subscriptions_view", "subscriptions", "provisioning", "firewall", "objstore", "loadbalancer",
    ])) == 0])
    error_message = "An identity may hold only subscriptions_view, subscriptions, provisioning, firewall, objstore or loadbalancer. Never manage_users, billing, support, abuse, upgrade or dns."
  }

  validation {
    condition     = alltrue([for i in values(var.identities) : length(i.acl) > 0])
    error_message = "An identity needs at least one ACL; an empty list is not \"read only\"."
  }

  validation {
    condition     = alltrue([for i in values(var.identities) : can(regex("^(plan|apply)/[a-z0-9][a-z0-9-]*\\.env$", i.env_file))])
    error_message = "env_file is plan/<stack>.env or apply/<stack>.env, under the gateway's secrets folder."
  }

  # A plan key only reads.
  validation {
    condition     = alltrue([for i in values(var.identities) : !startswith(i.env_file, "plan/") || i.acl == toset(["subscriptions_view"])])
    error_message = "A key in plan/ may hold subscriptions_view only."
  }

  validation {
    condition     = alltrue([for i in values(var.identities) : contains(["VULTR_API_KEY", "TF_VAR_vultr_api_key"], i.env_name)])
    error_message = "env_name is VULTR_API_KEY or TF_VAR_vultr_api_key."
  }

  validation {
    condition     = length(distinct([for i in values(var.identities) : i.env_file])) == length(var.identities)
    error_message = "Each identity has its own env file: one key per stack."
  }
}
