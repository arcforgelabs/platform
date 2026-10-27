# keycloak: the Arc Forge sign-in (platform#170; Keycloak, self-hosted, by
# Samuel's decision on platform#175). One realm for staff and every customer.
# Each customer is a Keycloak Organization inside it, so there is one OpenID
# issuer: OpenClaw Enterprise takes one issuer per install, and the claw gates
# and the console all trust the same one.
#
#   person -> accounts.arcforge.au/realms/arcforge (passkey, or password plus
#             one-time code)
#          -> Cloudflare Access "Arc Forge sign-in" -> each claw, the console
#
# Accounts start from zero: nobody can register themselves. Arc Forge makes
# each customer's organisation and first admin.

locals {
  issuer      = "https://${var.issuer_host}/realms/${keycloak_realm.arcforge.realm}"
  access_back = "https://${var.team_name}.cloudflareaccess.com/cdn-cgi/access/callback"
  console_url = var.console_hostname == "" ? "" : "https://${var.console_hostname}"
}

resource "keycloak_realm" "arcforge" {
  realm        = "arcforge"
  display_name = "Arc Forge"
  enabled      = true

  organizations_enabled = true

  # The Arc Forge sign-in pages (console release JAR, installed by
  # ansible/roles/keycloak). The account console and mail keep Keycloak's own.
  login_theme = "arcforge"

  registration_allowed     = false
  login_with_email_allowed = true
  duplicate_emails_allowed = false
  edit_username_allowed    = false
  verify_email             = true
  reset_password_allowed   = true
  remember_me              = false

  # TLS ends at Cloudflare and at tailscale serve; both send the proxy
  # headers, so Keycloak sees https on every outside request.
  ssl_required = "external"

  password_policy = "length(12) and notUsername and notEmail and passwordHistory(3)"

  # The claw gate session is set in Access; this caps the sign-in itself.
  sso_session_idle_timeout = "1h"
  sso_session_max_lifespan = "10h"
  access_token_lifespan    = "5m"

  security_defenses {
    brute_force_detection {
      max_login_failures         = 5
      permanent_lockout          = false
      wait_increment_seconds     = 60
      max_failure_wait_seconds   = 900
      failure_reset_time_seconds = 43200
    }
  }

  # The Google Workspace SMTP relay, locked to the box's IP in the Google
  # Admin console, so no password is stored here.
  smtp_server {
    host              = "smtp-relay.gmail.com"
    port              = "587"
    starttls          = true
    from              = var.mail_from
    from_display_name = "Arc Forge"
  }

  web_authn_passwordless_policy {
    relying_party_entity_name     = "Arc Forge"
    relying_party_id              = var.issuer_host
    user_verification_requirement = "required"
    passwordless_passkeys_enabled = true
  }
}

# Sign-in and admin events, with details, kept 90 days and written to the
# journal by jboss-logging, where Wazuh reads them (platform#185). The master
# realm too: an admin console sign-in there must page.
resource "keycloak_realm_events" "realm" {
  for_each = toset([keycloak_realm.arcforge.id, "master"])

  realm_id                     = each.key
  events_enabled               = true
  events_expiration            = 7776000
  admin_events_enabled         = true
  admin_events_details_enabled = true
  events_listeners             = ["jboss-logging"]
}

# Every account sets up a one-time code at first sign-in, and the default
# browser flow then asks for it every time. A passkey can be added too.
resource "keycloak_required_action" "configure_totp" {
  realm_id       = keycloak_realm.arcforge.id
  alias          = "CONFIGURE_TOTP"
  enabled        = true
  default_action = true
}

resource "keycloak_required_action" "register_passkey" {
  realm_id       = keycloak_realm.arcforge.id
  alias          = "webauthn-register-passwordless"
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

# A flat "groups" claim: the name of every group the person is in, for
# example claw:acme. Each claw's Access policy is then one static rule
# (groups contains claw:<name>), so the console never needs a Cloudflare key
# (platform#172). tofu/customers makes one group per claw, inside the
# customer's organisation.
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
  default_scopes = ["basic", "profile", "email", keycloak_openid_client_scope.groups.name, "organization"]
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

resource "keycloak_openid_client_default_scopes" "cloudflare_access" {
  realm_id       = keycloak_realm.arcforge.id
  client_id      = keycloak_openid_client.cloudflare_access.id
  default_scopes = local.default_scopes
}

resource "cloudflare_zero_trust_access_identity_provider" "arcforge" {
  account_id = var.account_id
  name       = "Arc Forge sign-in"
  type       = "oidc"

  config = {
    client_id        = keycloak_openid_client.cloudflare_access.client_id
    client_secret    = keycloak_openid_client.cloudflare_access.client_secret
    auth_url         = "${local.issuer}/protocol/openid-connect/auth"
    token_url        = "${local.issuer}/protocol/openid-connect/token"
    certs_url        = "${local.issuer}/protocol/openid-connect/certs"
    scopes           = ["openid", "email", "profile"]
    email_claim_name = "email"
    claims           = ["groups", "organization"]
    pkce_enabled     = true
  }
}

# The console's own client, once the console needs to call Keycloak itself
# (the seats step). Its secret goes to the console Worker as a secret, never
# into the public console repo.
resource "keycloak_openid_client" "console" {
  count = var.console_hostname == "" ? 0 : 1

  realm_id  = keycloak_realm.arcforge.id
  client_id = "console"
  name      = "Customer console"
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

resource "keycloak_openid_client_default_scopes" "console" {
  count = var.console_hostname == "" ? 0 : 1

  realm_id       = keycloak_realm.arcforge.id
  client_id      = keycloak_openid_client.console[0].id
  default_scopes = local.default_scopes
}
