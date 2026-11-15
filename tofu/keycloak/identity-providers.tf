# Sign-in with Google, Microsoft or GitHub (Samuel, 15 Nov 2026). Each one is
# an extra button on the sign-in page, never a requirement: email, password
# and passkey stay first, because many people have none of these accounts.
#
# The provider signs the person in to Keycloak; Keycloak then signs them in
# to the door (Cloudflare Access, the console) as for any other sign-in. So
# a claw sees one OpenID Connect issuer, accounts.arcforge.au, whatever
# button the person used.
#
# A provider is made only when its client ID is set. The client is an OAuth
# app that a person makes in the vendor's console; its ID and secret go to
# plan/ and apply/keycloak.env with place-key (docs/secrets/register.toml,
# keycloak-idp-*). The redirect address to give the vendor is
#   https://accounts.arcforge.au/realms/arcforge/broker/<alias>/endpoint
#
# Two rules keep a provider from being a way around the realm's own rules:
#
# - First sign-in (identity-providers first flow): while self sign-up is
#   off, a provider only joins an account that exists, and the person proves
#   it is theirs first (the email link, or their password). Nobody gets a
#   new account from a button. With self sign-up on, Keycloak's own first
#   sign-in flow makes the account as the sign-up form does.
# - Every sign-in (after-provider flow): the person's own second step and the
#   account's sign-in rules (signin-rules.tf) run after the provider, as they
#   do after the password. A provider sign-in does not skip them.

variable "google_client_id" {
  type        = string
  default     = ""
  description = "Google OAuth client ID (Google Cloud console, a web application client). Empty: no Google button."

  validation {
    condition     = var.google_client_id == "" || can(regex("^[0-9]+-[a-z0-9]+\\.apps\\.googleusercontent\\.com$", var.google_client_id))
    error_message = "Give the full Google client ID (<number>-<id>.apps.googleusercontent.com)."
  }
}

variable "google_client_secret" {
  type        = string
  default     = ""
  sensitive   = true
  description = "The Google OAuth client secret, by place-key (register: keycloak-idp-google)."
}

variable "microsoft_client_id" {
  type        = string
  default     = ""
  description = "Microsoft Entra app (client) ID, an app for any work, school or personal Microsoft account. Empty: no Microsoft button."

  validation {
    condition     = var.microsoft_client_id == "" || can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", var.microsoft_client_id))
    error_message = "Give the Entra application (client) ID, a lower-case GUID."
  }
}

variable "microsoft_client_secret" {
  type        = string
  default     = ""
  sensitive   = true
  description = "The Microsoft Entra client secret value, by place-key (register: keycloak-idp-microsoft)."
}

variable "github_client_id" {
  type        = string
  default     = ""
  description = "GitHub OAuth app client ID (organisation arcforgelabs). Empty: no GitHub button."

  validation {
    condition     = var.github_client_id == "" || can(regex("^(Ov23li[A-Za-z0-9]{14}|[0-9a-f]{20})$", var.github_client_id))
    error_message = "Give the GitHub OAuth app client ID."
  }
}

variable "github_client_secret" {
  type        = string
  default     = ""
  sensitive   = true
  description = "The GitHub OAuth app client secret, by place-key (register: keycloak-idp-github)."
}

locals {
  # The providers that have a client ID.
  identity_providers = {
    for alias, p in {
      google    = { id = var.google_client_id, secret = var.google_client_secret }
      microsoft = { id = var.microsoft_client_id, secret = var.microsoft_client_secret }
      github    = { id = var.github_client_id, secret = var.github_client_secret }
    } : alias => p if p.id != ""
  }
}

check "identity_provider_secrets" {
  assert {
    condition     = alltrue([for p in local.identity_providers : length(p.secret) >= 16])
    error_message = "Each provider with a client ID needs its client secret too (place-key, both keycloak.env files)."
  }
}

resource "keycloak_oidc_google_identity_provider" "google" {
  count = contains(keys(local.identity_providers), "google") ? 1 : 0

  realm         = keycloak_realm.arcforge.id
  alias         = "google"
  display_name  = "Google"
  gui_order     = "1"
  client_id     = var.google_client_id
  client_secret = var.google_client_secret
  # Google gives only verified addresses.
  trust_email    = true
  sync_mode      = "IMPORT"
  store_token    = false
  default_scopes = "openid profile email"

  first_broker_login_flow_alias = local.first_provider_flow
  post_broker_login_flow_alias  = keycloak_authentication_flow.after_provider.alias
}

resource "keycloak_oidc_microsoft_identity_provider" "microsoft" {
  count = contains(keys(local.identity_providers), "microsoft") ? 1 : 0

  realm         = keycloak_realm.arcforge.id
  alias         = "microsoft"
  display_name  = "Microsoft"
  gui_order     = "2"
  client_id     = var.microsoft_client_id
  client_secret = var.microsoft_client_secret
  # Any work, school or personal account.
  tenant_id = "common"
  # An Entra tenant admin can set any address on a user, unverified (the
  # "nOAuth" pattern), so Keycloak checks the address itself.
  trust_email    = false
  sync_mode      = "IMPORT"
  store_token    = false
  default_scopes = "openid profile email"

  first_broker_login_flow_alias = local.first_provider_flow
  post_broker_login_flow_alias  = keycloak_authentication_flow.after_provider.alias
}

resource "keycloak_oidc_github_identity_provider" "github" {
  count = contains(keys(local.identity_providers), "github") ? 1 : 0

  realm         = keycloak_realm.arcforge.id
  alias         = "github"
  display_name  = "GitHub"
  gui_order     = "3"
  client_id     = var.github_client_id
  client_secret = var.github_client_secret
  # Keycloak takes the primary address from GitHub; it checks it itself.
  trust_email    = false
  sync_mode      = "IMPORT"
  store_token    = false
  default_scopes = "read:user user:email"

  first_broker_login_flow_alias = local.first_provider_flow
  post_broker_login_flow_alias  = keycloak_authentication_flow.after_provider.alias
}

# ---- First sign-in with a provider, while self sign-up is off. ----
locals {
  # Keycloak's built-in flow makes a new account. Use it only when the
  # sign-up form is on too.
  first_provider_flow = var.self_registration_enabled ? "first broker login" : keycloak_authentication_flow.first_provider.alias
}

resource "keycloak_authentication_flow" "first_provider" {
  realm_id    = keycloak_realm.arcforge.id
  alias       = "arcforge first provider sign-in"
  description = "Join a provider to an account that exists, after the person proves it is theirs. Never makes an account."
}

# Stops with "no account" when no account has the provider's address.
resource "keycloak_authentication_execution" "first_provider_existing" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.first_provider.alias
  authenticator     = "idp-detect-existing-broker-user"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_subflow" "first_provider_prove" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.first_provider.alias
  alias             = "arcforge first provider sign-in, prove"
  requirement       = "REQUIRED"
  priority          = 20
}

# Either the link in an email to the account's address, or the account's
# password. The second step comes after, in the after-provider flow.
resource "keycloak_authentication_execution" "first_provider_prove" {
  for_each = {
    email    = { authenticator = "idp-email-verification", priority = 10 }
    password = { authenticator = "idp-username-password-form", priority = 20 }
  }

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.first_provider_prove.alias
  authenticator     = each.value.authenticator
  requirement       = "ALTERNATIVE"
  priority          = each.value.priority
}

# ---- After every provider sign-in: the same second step and rules as after
# the password (main.tf "arcforge browser forms", signin-rules.tf). ----
resource "keycloak_authentication_flow" "after_provider" {
  realm_id    = keycloak_realm.arcforge.id
  alias       = "arcforge after provider"
  description = "The person's own second step and the account's sign-in rules, after Google, Microsoft or GitHub."
}

# Keycloak fails a flow in which no step ran (26.8.1, proved by
# ui/e2e/identity-providers.spec.ts), so a person with no second step and
# no rule needs one step that always passes.
resource "keycloak_authentication_execution" "after_provider_allow" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.after_provider.alias
  authenticator     = "allow-access-authenticator"
  requirement       = "REQUIRED"
  priority          = 5
}

# The person's own second step, when they have one and no rule covers them.
resource "keycloak_authentication_subflow" "after_provider_second_step" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.after_provider.alias
  alias             = "arcforge after provider second step"
  requirement       = "CONDITIONAL"
  priority          = 10
}

resource "keycloak_authentication_execution" "after_provider_second_step_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_second_step.alias
  authenticator     = "conditional-user-configured"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution" "after_provider_second_step_not_rule" {
  for_each = { rule = 16, key = 17 }

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_second_step.alias
  authenticator     = "conditional-user-role"
  requirement       = "REQUIRED"
  priority          = each.value
}

resource "keycloak_authentication_execution_config" "after_provider_second_step_not_rule" {
  for_each = keycloak_authentication_execution.after_provider_second_step_not_rule

  realm_id     = keycloak_realm.arcforge.id
  execution_id = each.value.id
  alias        = "arcforge-provider-optional-not-${each.key}"
  config = {
    condUserRole = each.key == "rule" ? local.second_step_role : local.security_key_role
    negate       = "true"
  }
}

resource "keycloak_authentication_execution" "after_provider_second_step" {
  for_each = local.second_step

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_second_step.alias
  authenticator     = each.value.authenticator
  requirement       = "ALTERNATIVE"
  priority          = each.value.priority
}

# Rule: second step required (no passkey skip: a provider sign-in is one
# factor, whatever the provider did).
resource "keycloak_authentication_subflow" "after_provider_rule" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.after_provider.alias
  alias             = "arcforge after provider second step rule"
  requirement       = "CONDITIONAL"
  priority          = 20
}

resource "keycloak_authentication_execution" "after_provider_rule_condition" {
  for_each = { role = 10, not_key = 11 }

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_rule.alias
  authenticator     = "conditional-user-role"
  requirement       = "REQUIRED"
  priority          = each.value
}

resource "keycloak_authentication_execution_config" "after_provider_rule_condition" {
  for_each = keycloak_authentication_execution.after_provider_rule_condition

  realm_id     = keycloak_realm.arcforge.id
  execution_id = each.value.id
  alias        = "arcforge-provider-rule-${replace(each.key, "_", "-")}"
  config = {
    role    = { condUserRole = local.second_step_role, negate = "false" }
    not_key = { condUserRole = local.security_key_role, negate = "true" }
  }[each.key]
}

resource "keycloak_authentication_subflow" "after_provider_rule_set_up" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_rule.alias
  alias             = "arcforge after provider second step rule, set up"
  requirement       = "CONDITIONAL"
  priority          = 20
}

resource "keycloak_authentication_execution" "after_provider_rule_set_up_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_rule_set_up.alias
  authenticator     = "conditional-user-configured"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution" "after_provider_rule_set_up" {
  for_each = local.second_step

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_rule_set_up.alias
  authenticator     = each.value.authenticator
  requirement       = "ALTERNATIVE"
  priority          = each.value.priority
}

resource "keycloak_authentication_subflow" "after_provider_rule_none_yet" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_rule.alias
  alias             = "arcforge after provider second step rule, none yet"
  requirement       = "CONDITIONAL"
  priority          = 30
}

resource "keycloak_authentication_execution" "after_provider_rule_none_yet_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_rule_none_yet.alias
  authenticator     = "conditional-credential"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution_config" "after_provider_rule_none_yet_condition" {
  realm_id     = keycloak_realm.arcforge.id
  execution_id = keycloak_authentication_execution.after_provider_rule_none_yet_condition.id
  alias        = "arcforge-provider-rule-none-yet"
  config = {
    credentials = "otp##webauthn##recovery-authn-codes"
    included    = "false"
  }
}

resource "keycloak_authentication_execution" "after_provider_rule_none_yet" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_rule_none_yet.alias
  authenticator     = "auth-otp-form"
  requirement       = "REQUIRED"
  priority          = 20
}

# Rule: security key required.
resource "keycloak_authentication_subflow" "after_provider_key" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.after_provider.alias
  alias             = "arcforge after provider security key rule"
  requirement       = "CONDITIONAL"
  priority          = 30
}

resource "keycloak_authentication_execution" "after_provider_key_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_key.alias
  authenticator     = "conditional-user-role"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution_config" "after_provider_key_condition" {
  realm_id     = keycloak_realm.arcforge.id
  execution_id = keycloak_authentication_execution.after_provider_key_condition.id
  alias        = "arcforge-provider-rule-security-key"
  config = {
    condUserRole = local.security_key_role
    negate       = "false"
  }
}

resource "keycloak_authentication_execution" "after_provider_key" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.after_provider_key.alias
  authenticator     = "webauthn-authenticator"
  requirement       = "REQUIRED"
  priority          = 20
}

# amr names, as on the browser steps, so a door that asks for "hwk" or "otp"
# sees the step done after a provider too.
locals {
  after_provider_amr = merge(
    { for k, e in keycloak_authentication_execution.after_provider_second_step : "optional-${k}" => { id = e.id, ref = k == "otp" ? "otp" : "hwk" } if k != "recovery_code" },
    { for k, e in keycloak_authentication_execution.after_provider_rule_set_up : "rule-${k}" => { id = e.id, ref = k == "otp" ? "otp" : "hwk" } if k != "recovery_code" },
    {
      rule-new-otp = { id = keycloak_authentication_execution.after_provider_rule_none_yet.id, ref = "otp" }
      key          = { id = keycloak_authentication_execution.after_provider_key.id, ref = "hwk" }
    },
  )
}

resource "keycloak_authentication_execution_config" "after_provider_amr" {
  for_each = local.after_provider_amr

  realm_id     = keycloak_realm.arcforge.id
  execution_id = each.value.id
  alias        = "arcforge-provider-amr-${replace(each.key, "_", "-")}"
  config = {
    "default.reference.value"  = each.value.ref
    "default.reference.maxAge" = local.amr_max_age
  }
}
