# keycloak: the Arc Forge sign-in (Keycloak, self-hosted, by
# Samuel's decision). One realm for staff and every customer.
# Each customer is a Keycloak Organization inside it, so there is one OpenID
# issuer: OpenClaw Enterprise takes one issuer per install, and the claw gates
# and the console all trust the same one.
#
#   person -> accounts.arcforge.au/realms/arcforge (passkey, or password plus
#             one-time code)
#          -> Cloudflare Access "Arc Forge sign-in" -> each claw, the console
#
# Self sign-up is off until a Deploy record turns it on (registration.tf). With
# it on, a person registers here and the console makes their account (a
# Keycloak Organization) on the first visit.

locals {
  issuer      = "https://${var.issuer_host}/realms/${keycloak_realm.arcforge.realm}"
  access_back = "https://${var.team_name}.cloudflareaccess.com/cdn-cgi/access/callback"
  console_url = var.console_hostname == "" ? "" : "https://${var.console_hostname}"
}

data "cloudflare_zone" "site" {
  filter = {
    name = var.zone_name
  }
}

# The sign-in host is the sending subdomain: mail comes from
# noreply@accounts.arcforge.au. Cloudflare keeps its mail records on child
# names (DKIM selector, cf-bounce, _dmarc), so the host's tunnel CNAME stays.
resource "cloudflare_email_sending_subdomain" "signin" {
  zone_id = data.cloudflare_zone.site.zone_id
  name    = var.issuer_host
}

resource "keycloak_realm" "arcforge" {
  realm        = "arcforge"
  display_name = "Arc Forge"
  enabled      = true

  organizations_enabled = true
  # Keycloak's fine-grained admin permissions, version 2: the console's
  # machine key gets only the scopes in accounts.tf, not realm-wide
  # manage-users.
  admin_permissions_enabled = true

  # The Arc Forge sign-in pages and sign-in emails (console release JAR,
  # installed by ansible/roles/keycloak). The
  # account console keeps Keycloak's own.
  login_theme = "arcforge"
  email_theme = "arcforge"

  registration_allowed           = var.self_registration_enabled
  registration_email_as_username = var.self_registration_enabled
  login_with_email_allowed       = true
  duplicate_emails_allowed       = false
  edit_username_allowed          = false
  verify_email                   = true
  reset_password_allowed         = true
  remember_me                    = false

  # TLS ends at Cloudflare and at tailscale serve; both send the proxy
  # headers, so Keycloak sees https on every outside request.
  ssl_required = "external"

  password_policy = "length(12) and notUsername and notEmail and passwordHistory(3)"

  # The claw gate session is set in Access; this caps the sign-in itself.
  # Idle 8h matches the console's Access session: the console signs out
  # after 1 hour with no use itself (ui/worker/session.ts), so Settings
  # never asks for a new sign-in in the middle of use (Samuel, 24 Nov 2026).
  sso_session_idle_timeout = "8h"
  sso_session_max_lifespan = "10h"
  access_token_lifespan    = "5m"
  # Links in emails an admin sends (account invite, security key, set-up)
  # last 24 hours: an account invite (Keycloak uses this value for it) must
  # outlast a teammate's day (design review Q4; was 15 minutes,
  # #575). Staff invites pass their own 1 hour (gateway-deploy.sh).
  action_token_generated_by_admin_lifespan = "24h"
  # Forgot-password and confirm links a person asks for: 1 hour, not the
  # 5-minute default.
  action_token_generated_by_user_lifespan = "1h"
  # Time on one sign-in step (set a password, scan the code-app QR code)
  # before Keycloak says "Action expired": 30 minutes, not the 5-minute
  # default, so a person does not lose a password typed mid-set-up
  # (Samuel, 16 Nov 2026).
  access_code_lifespan_user_action = "30m"

  security_defenses {
    brute_force_detection {
      max_login_failures         = 5
      permanent_lockout          = false
      wait_increment_seconds     = 60
      max_failure_wait_seconds   = 900
      failure_reset_time_seconds = 43200
    }
  }

  # Sign-in mail, by SMTP (Keycloak has no other way to send). Two relays:
  #   cloudflare  Cloudflare Email Service, port 465 with implicit TLS, the
  #               only port it offers (Samuel 2 Nov 2026).
  #               Linode closes 465 on new accounts.
  #   ses         Amazon SES in Sydney, port 2587 with STARTTLS: an extra
  #               port that host mail blocks do not cover (mail-ses.tf;
  #               Samuel chose SES 16 Nov 2026).
  smtp_server {
    host              = local.smtp.host
    port              = local.smtp.port
    ssl               = local.smtp.ssl
    starttls          = local.smtp.starttls
    from              = var.mail_from
    from_display_name = "Arc Forge"

    auth {
      username = local.smtp.username
      password = local.smtp.password
    }
  }

  web_authn_passwordless_policy {
    relying_party_entity_name     = "Arc Forge"
    relying_party_id              = var.issuer_host
    user_verification_requirement = "required"
    passwordless_passkeys_enabled = true
    # A passkey must live on the device (discoverable), or "Sign in with
    # Passkey" cannot find it without a user name first. Keycloak's default
    # is "not specified", and a sign-in with such a key failed in the local
    # browser test (27 Oct 2026).
    discoverable_credential           = "required"
    avoid_same_authenticator_register = true
  }
}

# Application audit events. Master events remain enabled, but the private
# bootstrap/recovery operation now owns them, not this realm-scoped client.
moved {
  from = keycloak_realm_events.realm["arcforge"]
  to   = keycloak_realm_events.application["arcforge"]
}
removed {
  from = keycloak_realm_events.realm
  lifecycle {
    destroy = false
  }
}
resource "keycloak_realm_events" "application" {
  for_each = toset(["arcforge"])

  realm_id                     = keycloak_realm.arcforge.id
  events_enabled               = true
  events_expiration            = 7776000
  admin_events_enabled         = true
  admin_events_details_enabled = true
  events_listeners             = ["jboss-logging"]
}

# Two-step sign-in is the person's choice (Samuel, 11 Nov 2026): offered,
# never forced, and a person may remove it on the account page. The console
# suggests it after first sign-in, with Skip. Once a person has a code app or
# passkey, the browser flow asks for it every time. An admin can still set
# CONFIGURE_TOTP on one account (staff accounts do, in staff.tf).
resource "keycloak_required_action" "configure_totp" {
  realm_id       = keycloak_realm.arcforge.id
  alias          = "CONFIGURE_TOTP"
  enabled        = true
  default_action = false
}

resource "keycloak_required_action" "register_passkey" {
  realm_id       = keycloak_realm.arcforge.id
  alias          = "webauthn-register-passwordless"
  enabled        = true
  default_action = false
}

# Self-service on Keycloak's account page (Account, Signing in): change the
# password and remove a code app, passkey or recovery sheet. Both are on in a
# new realm; they are written here so the console's Security page cannot lose
# them without a review.
resource "keycloak_required_action" "update_password" {
  realm_id       = keycloak_realm.arcforge.id
  alias          = "UPDATE_PASSWORD"
  enabled        = true
  default_action = false
}

resource "keycloak_required_action" "delete_credential" {
  realm_id       = keycloak_realm.arcforge.id
  alias          = "delete_credential"
  enabled        = true
  default_action = false
}

# Recovery codes: a person may set up a sheet of one-time codes, and make a
# new sheet at any time (the old one stops working). Offered, not forced, and
# off with recovery_codes_enabled = false (Samuel, 26 Oct 2026). Arc Forge
# never sees or keeps a customer's codes; see README, Recovery.
resource "keycloak_required_action" "recovery_codes" {
  realm_id       = keycloak_realm.arcforge.id
  alias          = "CONFIGURE_RECOVERY_AUTHN_CODES"
  enabled        = var.recovery_codes_enabled
  default_action = false
}

# The browser sign-in flow, written out in full. Keycloak's built-in
# "browser" flow leaves the recovery code form DISABLED, so codes could be
# made but never used (found by the console sign-in test, 27 Oct 2026). The
# second step accepts a one-time code, a security key or a recovery code;
# The second step runs for every account that has a second factor. A sign-in
# rule (signin-rules.tf) replaces it for the people the rule covers.
resource "keycloak_authentication_flow" "browser" {
  realm_id    = keycloak_realm.arcforge.id
  alias       = "arcforge browser"
  description = "Password, then one-time code, security key or recovery code."
}

resource "keycloak_authentication_execution" "browser_cookie" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.browser.alias
  authenticator     = "auth-cookie"
  requirement       = "ALTERNATIVE"
  priority          = 10
}

resource "keycloak_authentication_execution" "browser_idp_redirector" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.browser.alias
  authenticator     = "identity-provider-redirector"
  requirement       = "ALTERNATIVE"
  priority          = 20
}

# No organization step. Keycloak's built-in flow has one, for sign-in by an
# account's own identity provider, found by email domain. We link no
# identity provider to an account, and with the step, sign-in turns into two
# pages (name first) as soon as one account exists (Keycloak 26.8.1, proved
# 11 Nov 2026). The organization claim does not need the step.
resource "keycloak_authentication_subflow" "browser_forms" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.browser.alias
  alias             = "arcforge browser forms"
  requirement       = "ALTERNATIVE"
  priority          = 40
}

resource "keycloak_authentication_execution" "browser_password" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_forms.alias
  authenticator     = "auth-username-password-form"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_subflow" "browser_second_step" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_forms.alias
  alias             = "arcforge browser second step"
  requirement       = "CONDITIONAL"
  priority          = 20
}

resource "keycloak_authentication_execution" "browser_second_step_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_second_step.alias
  authenticator     = "conditional-user-configured"
  requirement       = "REQUIRED"
  priority          = 10
}

# Skip the second step when the person signed in with a passkey: a passkey
# is already two factors (the device and its PIN or fingerprint). Same as
# Keycloak's built-in flow; without it a passkey sign-in also asked for the
# one-time code (local browser test, 27 Oct 2026).
resource "keycloak_authentication_execution" "browser_second_step_not_passkey" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_second_step.alias
  authenticator     = "conditional-credential"
  requirement       = "REQUIRED"
  priority          = 15
}

resource "keycloak_authentication_execution_config" "browser_second_step_not_passkey" {
  realm_id     = keycloak_realm.arcforge.id
  execution_id = keycloak_authentication_execution.browser_second_step_not_passkey.id
  alias        = "arcforge-not-passkey"
  config = {
    credentials = "webauthn-passwordless"
    included    = "false"
  }
}

locals {
  # The second-step forms. The recovery code form is on only while people
  # may set up codes.
  second_step = merge(
    {
      otp      = { authenticator = "auth-otp-form", priority = 20 }
      webauthn = { authenticator = "webauthn-authenticator", priority = 30 }
    },
    var.recovery_codes_enabled ? {
      recovery_code = { authenticator = "auth-recovery-authn-code-form", priority = 40 }
    } : {},
  )
}

resource "keycloak_authentication_execution" "browser_second_step" {
  for_each = local.second_step

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.browser_second_step.alias
  authenticator     = each.value.authenticator
  requirement       = "ALTERNATIVE"
  priority          = each.value.priority
}

# The forgotten-password flow. Keycloak's built-in "reset credentials" flow
# ends with "Reset OTP": it removes the person's one-time code and asks for a
# new one, so the email link alone replaces both the password and the second
# factor (found by the console sign-in test, 11 Nov 2026). Here the email link
# is followed by the person's own second step, then the new password. A person
# who lost the second factor too uses a recovery code; with no codes, the
# admin reset in README, Recovery.
resource "keycloak_authentication_flow" "reset_credentials" {
  realm_id    = keycloak_realm.arcforge.id
  alias       = "arcforge reset credentials"
  description = "Email link, then the second step, then a new password."
}

resource "keycloak_authentication_execution" "reset_choose_user" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.reset_credentials.alias
  authenticator     = "reset-credentials-choose-user"
  requirement       = "REQUIRED"
  priority          = 10
}

resource "keycloak_authentication_execution" "reset_email" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.reset_credentials.alias
  authenticator     = "reset-credential-email"
  requirement       = "REQUIRED"
  priority          = 20
}

# Conditional on "user configured", unlike the sign-in second step: a person
# invited but not yet signed in has no second factor, and sets one up at the
# first sign-in (CONFIGURE_TOTP).
resource "keycloak_authentication_subflow" "reset_second_step" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.reset_credentials.alias
  alias             = "arcforge reset credentials second step"
  requirement       = "CONDITIONAL"
  priority          = 30
}

resource "keycloak_authentication_execution" "reset_second_step_condition" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.reset_second_step.alias
  authenticator     = "conditional-user-configured"
  requirement       = "REQUIRED"
  priority          = 10
}

locals {
  # The reset second step: the sign-in forms, with a passkey in place of the
  # security key form, because a passkey does not sign in by itself here.
  reset_second_step = merge(
    {
      otp     = { authenticator = "auth-otp-form", priority = 20 }
      passkey = { authenticator = "webauthn-authenticator-passwordless", priority = 30 }
    },
    var.recovery_codes_enabled ? {
      recovery_code = { authenticator = "auth-recovery-authn-code-form", priority = 40 }
    } : {},
  )
}

resource "keycloak_authentication_execution" "reset_second_step" {
  for_each = local.reset_second_step

  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_subflow.reset_second_step.alias
  authenticator     = each.value.authenticator
  requirement       = "ALTERNATIVE"
  priority          = each.value.priority
}

resource "keycloak_authentication_execution" "reset_password" {
  realm_id          = keycloak_realm.arcforge.id
  parent_flow_alias = keycloak_authentication_flow.reset_credentials.alias
  authenticator     = "reset-password"
  requirement       = "REQUIRED"
  priority          = 40
}

resource "keycloak_authentication_bindings" "arcforge" {
  realm_id               = keycloak_realm.arcforge.id
  browser_flow           = keycloak_authentication_flow.browser.alias
  reset_credentials_flow = keycloak_authentication_flow.reset_credentials.alias

  depends_on = [
    keycloak_authentication_execution.browser_cookie,
    keycloak_authentication_execution.browser_idp_redirector,
    keycloak_authentication_execution.browser_password,
    keycloak_authentication_execution_config.browser_second_step_not_passkey,
    keycloak_authentication_execution.browser_second_step_condition,
    keycloak_authentication_execution.browser_second_step,
    keycloak_authentication_execution.reset_choose_user,
    keycloak_authentication_execution.reset_email,
    keycloak_authentication_execution.reset_second_step_condition,
    keycloak_authentication_execution.reset_second_step,
    keycloak_authentication_execution.reset_password,
  ]
}

locals {
  roles = {
    "claw.admin" = "Claw admin: manages the organisation's claws and people"
    "claw.user"  = "Claw user: opens and uses the organisation's claws"
    "support"    = "Arc Forge support"
  }
}

resource "keycloak_role" "role" {
  for_each = local.roles

  realm_id    = keycloak_realm.arcforge.id
  name        = each.key
  description = each.value
}

# Legacy flat "groups" compatibility claim; never use it for a new grant.
# New authorization consumers must match complete group_paths instead.
# Current Gateway Access and console list admission are email-based. The old
# group-gate proposal is not the deployed source contract.
resource "keycloak_openid_client_scope" "groups" {
  realm_id               = keycloak_realm.arcforge.id
  name                   = "groups"
  description            = "Group names as a flat groups claim"
  include_in_token_scope = true
}

resource "keycloak_openid_group_membership_protocol_mapper" "groups" {
  realm_id            = keycloak_realm.arcforge.id
  client_scope_id     = keycloak_openid_client_scope.groups.id
  name                = "groups"
  claim_name          = "groups"
  full_path           = false
  add_to_id_token     = true
  add_to_access_token = true
  add_to_userinfo     = true
}

locals {
  # "organization" is Keycloak's own scope once organizations are on: it
  # names the person's organisation in the token.
  default_scopes = ["basic", "profile", "email", keycloak_openid_client_scope.groups.name, keycloak_openid_client_scope.group_paths.name, "organization"]
}

# The client Cloudflare Access signs in through.
resource "keycloak_openid_client" "cloudflare_access" {
  realm_id  = keycloak_realm.arcforge.id
  client_id = "cloudflare-access"
  name      = "Cloudflare Access"
  enabled   = true

  access_type                  = "CONFIDENTIAL"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  service_accounts_enabled     = false
  pkce_code_challenge_method   = "S256"
  full_scope_allowed           = false

  valid_redirect_uris = [local.access_back]
}

# A new client gets Keycloak's optional scopes, "organization" among them, and
# a scope cannot be both default and optional. No optional scope is needed:
# no offline tokens, no address or phone.
resource "keycloak_openid_client_optional_scopes" "cloudflare_access" {
  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.cloudflare_access.id
  optional_scopes = []
}

resource "keycloak_openid_client_default_scopes" "cloudflare_access" {
  realm_id       = keycloak_realm.arcforge.id
  client_id      = keycloak_openid_client.cloudflare_access.id
  default_scopes = local.default_scopes

  depends_on = [keycloak_openid_client_optional_scopes.cloudflare_access]
}

resource "cloudflare_zero_trust_access_identity_provider" "arcforge" {
  account_id = var.account_id
  name       = "Arc Forge sign-in"
  type       = "oidc"

  config = {
    client_id     = keycloak_openid_client.cloudflare_access.client_id
    client_secret = keycloak_openid_client.cloudflare_access.client_secret
    auth_url      = "${local.issuer}/protocol/openid-connect/auth"
    token_url     = "${local.issuer}/protocol/openid-connect/token"
    certs_url     = "${local.issuer}/protocol/openid-connect/certs"
    # organization:* puts every account the person is in into one flat
    # organization claim. With the plain organization scope, a person in
    # two accounts gets no claim at all (Keycloak 26.8.1, proved 11 Nov 2026).
    scopes           = ["openid", "email", "profile", "organization:*"]
    email_claim_name = "email"
    # amr: the sign-in methods, so a door can ask for a security key
    # ("hwk"; signin-rules.tf).
    claims       = ["groups", "group_paths", "organization", "uid", "amr"]
    pkce_enabled = true
  }
}

# The console's own client, once the console needs to call Keycloak itself
# (the seats step). Its secret goes to the console Worker as a secret, never
# into the public console repo.
resource "keycloak_openid_client" "console" {
  count = var.console_hostname == "" ? 0 : 1

  realm_id  = keycloak_realm.arcforge.id
  client_id = "console"
  name      = "Platform console"
  enabled   = true

  access_type                  = "CONFIDENTIAL"
  standard_flow_enabled        = true
  implicit_flow_enabled        = false
  direct_access_grants_enabled = false
  pkce_code_challenge_method   = "S256"
  full_scope_allowed           = false

  valid_redirect_uris             = ["${local.console_url}/auth/callback"]
  valid_post_logout_redirect_uris = ["${local.console_url}/"]
  web_origins                     = [local.console_url]
}

resource "keycloak_openid_client_optional_scopes" "console" {
  count = var.console_hostname == "" ? 0 : 1

  realm_id        = keycloak_realm.arcforge.id
  client_id       = keycloak_openid_client.console[0].id
  optional_scopes = []
}

resource "keycloak_openid_client_default_scopes" "console" {
  count = var.console_hostname == "" ? 0 : 1

  realm_id       = keycloak_realm.arcforge.id
  client_id      = keycloak_openid_client.console[0].id
  default_scopes = local.default_scopes

  depends_on = [keycloak_openid_client_optional_scopes.console]
}
