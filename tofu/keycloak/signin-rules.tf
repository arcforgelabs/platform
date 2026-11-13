# Account sign-in rules (Samuel, 13 Nov 2026): the second step stays each
# person's choice, unless a rule covers them. A rule is a realm role, and the
# "arcforge browser" flow (main.tf) enforces it:
#
# - signin-second-step: a second step at every sign-in. A person with none
#   is made to set up a code app first. A passkey sign-in counts.
# - signin-security-key: a security key at every sign-in, also after a
#   passkey. A code app is not enough.
#
# A person gets a rule from a group: Arc Forge staff (the floor, below),
# ClawRouter admins (below), or an account whose Owner picks a rule in the
# console (a console change: the Worker gives the account's members the role).
# Not every staff member needs a security key; all staff need a second step.
#
# Each sign-in step names its method in the token's amr claim ("pwd", "otp",
# "hwk"), so a Cloudflare Access door can ask for a security key: the
# cloudflare-access client carries the amr mapper and Access gets the claim.
# Proof: ui/e2e/signin-rules.spec.ts on the real Keycloak 26.8.1.

locals {
  second_step_role  = "signin-second-step"
  security_key_role = "signin-security-key"

  # How long a step counts in amr: the realm's longest session (sso_session_max_lifespan,
  # 10 hours). With no age, Keycloak 26.8.1 drops a step done more than a moment
  # before the token is made (proved), and the claim comes out empty.
  amr_max_age = "36000"
}

resource "keycloak_role" "second_step" {
  realm_id    = keycloak_realm.arcforge.id
  name        = local.second_step_role
  description = "Sign-in rule: a second step at every sign-in."
}

resource "keycloak_role" "security_key" {
  realm_id    = keycloak_realm.arcforge.id
  name        = local.security_key_role
  description = "Sign-in rule: a security key at every sign-in."
}

# ---- The floor for Arc Forge staff: a second step, of any kind. ----
resource "keycloak_group" "staff_signin" {
  realm_id = keycloak_realm.arcforge.id
  name     = "arcforge-staff-signin"
}

resource "keycloak_group_roles" "staff_signin" {
  realm_id = keycloak_realm.arcforge.id
  group_id = keycloak_group.staff_signin.id
  role_ids = [keycloak_role.second_step.id]
}

# Authoritative, like the Arc Forge account: every enabled roster person.
resource "keycloak_group_memberships" "staff_signin" {
  realm_id = keycloak_realm.arcforge.id
  group_id = keycloak_group.staff_signin.id
  members  = [for email in local.internal_staff : keycloak_user.application_staff[email].username]
}

# ---- ClawRouter administrators: a security key every time. ----
variable "clawrouter_admins" {
  type        = list(string)
  default     = []
  description = "Application staff emails (keys of application_staff) who administer ClawRouter. They must sign in with a security key. A protected operator input, like the roster."

  validation {
    condition     = alltrue([for email in var.clawrouter_admins : contains(keys(var.application_staff), email)])
    error_message = "A ClawRouter administrator must be a person in application_staff."
  }
}

resource "keycloak_group" "clawrouter_admins" {
  realm_id = keycloak_realm.arcforge.id
  name     = "clawrouter-admins"
}

resource "keycloak_group_roles" "clawrouter_admins" {
  realm_id = keycloak_realm.arcforge.id
  group_id = keycloak_group.clawrouter_admins.id
  role_ids = [keycloak_role.security_key.id]
}

resource "keycloak_group_memberships" "clawrouter_admins" {
  realm_id = keycloak_realm.arcforge.id
  group_id = keycloak_group.clawrouter_admins.id
  members  = [for email in sort(var.clawrouter_admins) : keycloak_user.application_staff[email].username if var.application_staff[email].enabled]
}

# ---- The amr claim for Cloudflare Access. ----
resource "keycloak_generic_protocol_mapper" "cloudflare_access_amr" {
  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.cloudflare_access.id
  name            = "amr"
  protocol        = "openid-connect"
  protocol_mapper = "oidc-amr-mapper"
  config = {
    "id.token.claim"       = "true"
    "access.token.claim"   = "true"
    "userinfo.token.claim" = "true"
  }
}

# ---- The flow steps (in "arcforge browser forms", after the password). ----

# The person's own second step (main.tf) is not for people a rule covers,
# so no one is asked twice.
resource "keycloak_authentication_execution" "browser_second_step_not_rule" {
  for_each = { rule = local.second_step_role, key = local.security_key_role }

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_second_step.alias
  authenticator     = "conditional-user-role"
  requirement       = "REQUIRED"
  priority          = each.key == "rule" ? 16 : 17
}

resource "keycloak_authentication_execution_config" "browser_second_step_not_rule" {
  for_each = keycloak_authentication_execution.browser_second_step_not_rule

  realm_id     = keycloak_realm.arcforge.id
  execution_id = each.value.id
  alias        = "arcforge-optional-not-${each.key}"
  config = {
    condUserRole = each.key == "rule" ? local.second_step_role : local.security_key_role
    negate       = "true"
  }
}

# Second step required.
resource "keycloak_authentication_subflow" "browser_rule" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_forms.alias
  alias             = "arcforge browser second step rule"
  requirement       = "CONDITIONAL"
  priority          = 30
}

resource "keycloak_authentication_execution" "browser_rule_condition" {
  for_each = { role = 10, not_key = 11, not_passkey = 12 }

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_rule.alias
  authenticator     = each.key == "not_passkey" ? "conditional-credential" : "conditional-user-role"
  requirement       = "REQUIRED"
  priority          = each.value
}

resource "keycloak_authentication_execution_config" "browser_rule_condition" {
  for_each = keycloak_authentication_execution.browser_rule_condition

  realm_id     = keycloak_realm.arcforge.id
  execution_id = each.value.id
  alias        = "arcforge-rule-${replace(each.key, "_", "-")}"
  config = {
    role        = { condUserRole = local.second_step_role, negate = "false" }
    not_key     = { condUserRole = local.security_key_role, negate = "true" }
    not_passkey = { credentials = "webauthn-passwordless", included = "false" }
  }[each.key]
}

# A person who has a second step uses it.
resource "keycloak_authentication_subflow" "browser_rule_set_up" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_rule.alias
  alias             = "arcforge browser second step rule, set up"
  requirement       = "CONDITIONAL"
  priority          = 20
}

resource "keycloak_authentication_execution" "browser_rule_set_up_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_rule_set_up.alias
  authenticator     = "conditional-user-configured"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution" "browser_rule_set_up" {
  for_each = local.second_step

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_rule_set_up.alias
  authenticator     = each.value.authenticator
  requirement       = "ALTERNATIVE"
  priority          = each.value.priority
}

# A person with none must set up a code app: a REQUIRED code form that is not
# set up adds the CONFIGURE_TOTP action. It runs only when no second step was
# used. (Keycloak's sub-flow-executed condition also works, but with it the
# amr claim comes out empty: 26.8.1, proved.)
resource "keycloak_authentication_subflow" "browser_rule_none_yet" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_rule.alias
  alias             = "arcforge browser second step rule, none yet"
  requirement       = "CONDITIONAL"
  priority          = 30
}

resource "keycloak_authentication_execution" "browser_rule_none_yet_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_rule_none_yet.alias
  authenticator     = "conditional-credential"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution_config" "browser_rule_none_yet_condition" {
  realm_id     = keycloak_realm.arcforge.id
  execution_id = keycloak_authentication_execution.browser_rule_none_yet_condition.id
  alias        = "arcforge-rule-none-yet"
  config = {
    credentials = "otp##webauthn##recovery-authn-codes"
    included    = "false"
  }
}

resource "keycloak_authentication_execution" "browser_rule_none_yet" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_rule_none_yet.alias
  authenticator     = "auth-otp-form"
  requirement       = "REQUIRED"
  priority          = 20
}

# Security key required.
resource "keycloak_authentication_subflow" "browser_key" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_forms.alias
  alias             = "arcforge browser security key rule"
  requirement       = "CONDITIONAL"
  priority          = 40
}

resource "keycloak_authentication_execution" "browser_key_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_key.alias
  authenticator     = "conditional-user-role"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution_config" "browser_key_condition" {
  realm_id     = keycloak_realm.arcforge.id
  execution_id = keycloak_authentication_execution.browser_key_condition.id
  alias        = "arcforge-rule-security-key"
  config = {
    condUserRole = local.security_key_role
    negate       = "false"
  }
}

resource "keycloak_authentication_execution" "browser_key" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_key.alias
  authenticator     = "webauthn-authenticator"
  requirement       = "REQUIRED"
  priority          = 20
}

# ---- amr names on each step. ----
locals {
  amr_steps = merge(
    { password = { id = keycloak_authentication_execution.browser_password.id, ref = "pwd" } },
    { for k, e in keycloak_authentication_execution.browser_second_step : "optional-${k}" => { id = e.id, ref = k == "otp" ? "otp" : "hwk" } if k != "recovery_code" },
    { for k, e in keycloak_authentication_execution.browser_rule_set_up : "rule-${k}" => { id = e.id, ref = k == "otp" ? "otp" : "hwk" } if k != "recovery_code" },
    {
      rule-new-otp = { id = keycloak_authentication_execution.browser_rule_none_yet.id, ref = "otp" }
      key          = { id = keycloak_authentication_execution.browser_key.id, ref = "hwk" }
    },
  )
}

resource "keycloak_authentication_execution_config" "amr" {
  for_each = local.amr_steps

  realm_id     = keycloak_realm.arcforge.id
  execution_id = each.value.id
  alias        = "arcforge-amr-${replace(each.key, "_", "-")}"
  config = {
    "default.reference.value"  = each.value.ref
    "default.reference.maxAge" = local.amr_max_age
  }
}
