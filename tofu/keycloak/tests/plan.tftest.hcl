# Plans the stack against fake providers: no credential, no network. Run
# from tofu/keycloak:
#   tofu init -backend=false && tofu test
# It proves what the stack asks for, not that Keycloak accepts it.

mock_provider "cloudflare" {}

mock_provider "keycloak" {
  mock_resource "keycloak_realm" {
    defaults = { id = "arcforge" }
  }
  mock_resource "keycloak_openid_client" {
    defaults = { id = "00000000-0000-0000-0000-000000000003", client_secret = "fake-secret" }
  }
}

# Verbatim keycloak-default-user-profile.json from pinned Keycloak 26.8.1
# services JAR; synthetic offline test baseline only, never a live adoption.
variables {
  application_user_profile_json = file("tests/fixtures/keycloak-26.8.1-user-profile.json")
  state_passphrase              = "test-passphrase-that-is-long-enough-000"
  mail_token                    = "fake-email-sending-token"
}

run "one_realm_with_organizations_and_self_sign_up" {
  command = plan

  assert {
    condition     = keycloak_realm.arcforge.realm == "arcforge" && keycloak_realm.arcforge.organizations_enabled
    error_message = "One realm; each customer is an organisation in it, so there is one issuer."
  }

  assert {
    condition     = keycloak_realm.arcforge.registration_allowed && keycloak_realm.arcforge.registration_email_as_username && keycloak_realm.arcforge.verify_email && !keycloak_realm.arcforge.duplicate_emails_allowed
    error_message = "Self sign-up is on (Samuel, 16 Nov 2026), with a verified email and no duplicate email."
  }

  assert {
    condition     = keycloak_required_action.configure_totp.enabled && !keycloak_required_action.configure_totp.default_action
    error_message = "Two-step sign-in is offered, not forced (Samuel, 11 Nov 2026)."
  }

  assert {
    condition     = keycloak_realm.arcforge.security_defenses[0].brute_force_detection[0].max_login_failures == 5 && strcontains(keycloak_realm.arcforge.password_policy, "length(12)")
    error_message = "Lockout after 5 tries, and passwords of 12 characters or more."
  }

  assert {
    condition     = keycloak_realm.arcforge.smtp_server[0].host == "smtp.mx.cloudflare.net" && keycloak_realm.arcforge.smtp_server[0].port == "465" && keycloak_realm.arcforge.smtp_server[0].ssl && keycloak_realm.arcforge.smtp_server[0].auth[0].username == "api_token"
    error_message = "Mail goes through Cloudflare Email Service: port 465 with implicit TLS, signed in with the Email Sending token."
  }

  assert {
    condition     = keycloak_realm.arcforge.smtp_server[0].from == "noreply@accounts.arcforge.au" && cloudflare_email_sending_subdomain.signin.name == "accounts.arcforge.au"
    error_message = "Mail comes from the sign-in host, and that host is the onboarded sending subdomain."
  }
}

run "self_sign_up_when_turned_off" {
  command = plan

  variables {
    self_registration_enabled = false
  }

  assert {
    condition     = !keycloak_realm.arcforge.registration_allowed && !keycloak_realm.arcforge.registration_email_as_username
    error_message = "The undo: with the switch off, no person can register."
  }

  assert {
    condition     = keycloak_realm.arcforge.verify_email && !keycloak_realm.arcforge.duplicate_emails_allowed && !keycloak_realm.arcforge.edit_username_allowed
    error_message = "The email check and one person per email stay on."
  }
}

run "sign_in_pages_use_the_arc_forge_theme" {
  command = plan

  assert {
    condition     = keycloak_realm.arcforge.login_theme == "arcforge" && keycloak_realm.arcforge.account_theme == null
    error_message = "Sign-in pages use the arcforge login theme; the account console keeps Keycloak's own."
  }
}

run "passkeys_are_discoverable" {
  command = plan

  assert {
    condition     = keycloak_realm.arcforge.web_authn_passwordless_policy[0].discoverable_credential == "required" && keycloak_realm.arcforge.web_authn_passwordless_policy[0].passwordless_passkeys_enabled
    error_message = "A passkey is stored on the device, so it can sign in with no user name."
  }

  assert {
    condition     = keycloak_authentication_execution.browser_second_step_not_passkey.authenticator == "conditional-credential" && keycloak_authentication_execution_config.browser_second_step_not_passkey.config["credentials"] == "webauthn-passwordless" && keycloak_authentication_execution_config.browser_second_step_not_passkey.config["included"] == "false"
    error_message = "A passkey sign-in skips the one-time code; a password sign-in still needs it."
  }
}

run "recovery_codes_are_offered_not_forced" {
  command = plan

  assert {
    condition     = keycloak_required_action.recovery_codes.enabled && !keycloak_required_action.recovery_codes.default_action
    error_message = "People may set up recovery codes; nobody is made to."
  }

  assert {
    condition     = keycloak_authentication_execution.browser_second_step["recovery_code"].authenticator == "auth-recovery-authn-code-form" && keycloak_authentication_execution.browser_second_step["recovery_code"].requirement == "ALTERNATIVE"
    error_message = "Sign-in offers a recovery code as a second step, so a code can be used."
  }

  assert {
    condition     = keycloak_authentication_execution.browser_second_step["otp"].requirement == "ALTERNATIVE" && keycloak_authentication_execution.browser_password.requirement == "REQUIRED" && keycloak_authentication_subflow.browser_second_step.requirement == "CONDITIONAL"
    error_message = "Password first, then a second step for every account that has one."
  }

  assert {
    condition     = keycloak_authentication_bindings.arcforge.browser_flow == "arcforge browser"
    error_message = "The realm signs people in with the arcforge browser flow."
  }
}

run "self_service_reset_keeps_the_second_step" {
  command = plan

  assert {
    condition     = keycloak_required_action.update_password.enabled && keycloak_required_action.delete_credential.enabled && !keycloak_required_action.update_password.default_action && !keycloak_required_action.delete_credential.default_action
    error_message = "The account page can change the password and remove a credential; neither is forced."
  }

  assert {
    condition     = keycloak_authentication_bindings.arcforge.reset_credentials_flow == "arcforge reset credentials"
    error_message = "A forgotten password goes through the arcforge reset flow, not the built-in one that replaces the one-time code."
  }

  assert {
    condition     = keycloak_authentication_execution.reset_email.priority < keycloak_authentication_subflow.reset_second_step.priority && keycloak_authentication_subflow.reset_second_step.priority < keycloak_authentication_execution.reset_password.priority
    error_message = "Email link, then the second step, then the new password."
  }

  assert {
    condition     = alltrue([for e in keycloak_authentication_execution.reset_second_step : e.requirement == "ALTERNATIVE" && e.authenticator != "reset-otp"]) && keycloak_authentication_execution.reset_second_step["otp"].authenticator == "auth-otp-form" && keycloak_authentication_execution.reset_second_step["recovery_code"].authenticator == "auth-recovery-authn-code-form"
    error_message = "The reset asks for the person's own code, passkey or recovery code; it never resets the code app."
  }
}

run "recovery_codes_can_be_turned_off" {
  command = plan

  variables {
    recovery_codes_enabled = false
  }

  assert {
    condition     = !keycloak_required_action.recovery_codes.enabled
    error_message = "recovery_codes_enabled = false turns the option off."
  }

  assert {
    condition     = !contains(keys(keycloak_authentication_execution.browser_second_step), "recovery_code")
    error_message = "With codes off, sign-in does not offer a recovery code."
  }

  assert {
    condition     = !contains(keys(keycloak_authentication_execution.reset_second_step), "recovery_code")
    error_message = "With codes off, a password reset does not offer a recovery code."
  }
}

run "events_are_logged_for_monitoring" {
  command = plan

  assert {
    condition     = alltrue([for e in keycloak_realm_events.application : e.events_enabled && e.admin_events_enabled && e.admin_events_details_enabled && e.events_listeners == toset(["jboss-logging"]) && e.events_expiration == 7776000])
    error_message = "Sign-in and admin events, with details, go to jboss-logging for 90 days."
  }

  assert {
    condition     = length(keycloak_realm_events.application) == 1 && contains(keys(keycloak_realm_events.application), "arcforge")
    error_message = "The application stack must not require master access; the private master-events step owns retained audit settings."
  }

  assert {
    condition     = length(keycloak_realm.arcforge.security_defenses[0].brute_force_detection) == 1
    error_message = "Brute force protection is on (it is off by default)."
  }
}

run "access_signs_in_through_keycloak" {
  command = plan

  assert {
    condition     = keycloak_openid_client.cloudflare_access.valid_redirect_uris == toset(["https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/callback"]) && keycloak_openid_client.cloudflare_access.access_type == "CONFIDENTIAL"
    error_message = "The Access client returns only to our Zero Trust team's callback."
  }

  assert {
    condition     = keycloak_openid_client.cloudflare_access_step_up.valid_redirect_uris == toset(["https://arcforgelabs.cloudflareaccess.com/cdn-cgi/access/callback"])
    error_message = "The staff step-up client returns only to the same Zero Trust callback."
  }

  assert {
    condition     = !keycloak_openid_client.cloudflare_access.direct_access_grants_enabled && !keycloak_openid_client.cloudflare_access.implicit_flow_enabled && keycloak_openid_client.cloudflare_access.pkce_code_challenge_method == "S256"
    error_message = "Code flow with PKCE only: no password grant, no implicit flow."
  }

  assert {
    condition     = cloudflare_zero_trust_access_identity_provider.arcforge.name == "Arc Forge sign-in" && cloudflare_zero_trust_access_identity_provider.arcforge.config.auth_url == "https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth" && cloudflare_zero_trust_access_identity_provider.arcforge.config.pkce_enabled
    error_message = "Access uses the realm's own OpenID endpoints with PKCE."
  }

  assert {
    condition     = contains(cloudflare_zero_trust_access_identity_provider.arcforge.config.claims, "groups") && keycloak_openid_group_membership_protocol_mapper.groups.claim_name == "groups" && !keycloak_openid_group_membership_protocol_mapper.groups.full_path && keycloak_openid_group_membership_protocol_mapper.groups.add_to_id_token
    error_message = "Access gets a flat groups claim in the ID token."
  }

  assert {
    condition     = contains(keycloak_openid_client_default_scopes.cloudflare_access.default_scopes, "groups") && contains(keycloak_openid_client_default_scopes.cloudflare_access.default_scopes, "organization")
    error_message = "The Access client gets the groups and organisation claims by default."
  }

  assert {
    condition     = length(keycloak_openid_client.console) == 0
    error_message = "No console client until the console has an address."
  }
}

run "console_client_when_it_has_an_address" {
  command = plan

  variables {
    console_hostname = "platform.arcforge.au"
  }

  assert {
    condition     = keycloak_openid_client.console[0].valid_redirect_uris == toset(["https://platform.arcforge.au/auth/callback"])
    error_message = "The console client returns only to the console's callback."
  }
}

run "console_account_page_acts_as_the_person" {
  command = plan

  # The default: no console_hostname is given, as on the live realm.
  assert {
    condition     = length(keycloak_openid_client.console) == 0
    error_message = "The account page needs no confidential console client."
  }

  assert {
    condition     = keycloak_openid_client.me_account[0].access_type == "PUBLIC" && keycloak_openid_client.me_account[0].pkce_code_challenge_method == "S256" && !keycloak_openid_client.me_account[0].full_scope_allowed && !keycloak_openid_client.me_account[0].direct_access_grants_enabled && !keycloak_openid_client.me_account[0].implicit_flow_enabled
    error_message = "The account page client has no secret, needs PKCE, and gets only the roles mapped to it."
  }

  assert {
    condition     = keycloak_openid_client.me_account[0].valid_redirect_uris == toset(["https://platform.arcforge.au/api/me/account/done"])
    error_message = "The account page client returns only to the console's account route."
  }

  assert {
    condition     = keycloak_openid_client.me_account[0].valid_post_logout_redirect_uris == toset(["https://platform.arcforge.au/auth/signed-out"])
    error_message = "After sign-out, Keycloak returns only to the console's sign-out route."
  }

  assert {
    condition     = toset(keys(keycloak_generic_role_mapper.me_account)) == toset(["view-profile", "manage-account", "manage-account-links"])
    error_message = "The token holds only the stock account page roles: no admin role."
  }
}

# platform#1927: the console signs people in itself, with no Access seat.
run "console_signin_client" {
  command = plan

  assert {
    condition     = keycloak_openid_client.console_signin[0].client_id == "console-signin" && keycloak_openid_client.console_signin[0].access_type == "PUBLIC" && keycloak_openid_client.console_signin[0].pkce_code_challenge_method == "S256" && !keycloak_openid_client.console_signin[0].full_scope_allowed && !keycloak_openid_client.console_signin[0].direct_access_grants_enabled && !keycloak_openid_client.console_signin[0].implicit_flow_enabled
    error_message = "The console sign-in client has no secret, needs PKCE, and has no password or implicit grant."
  }

  assert {
    condition     = keycloak_openid_client.console_signin[0].valid_redirect_uris == toset(["https://platform.arcforge.au/auth/callback"]) && length(keycloak_openid_client.console_signin[0].valid_post_logout_redirect_uris) == 0 && length(keycloak_openid_client.console_signin[0].web_origins) == 0
    error_message = "The console sign-in client returns only to the console's callback."
  }

  assert {
    condition     = keycloak_openid_client_default_scopes.console_signin[0].default_scopes == toset(["basic", "profile", "email", "organization"]) && keycloak_generic_protocol_mapper.console_signin_amr[0].protocol_mapper == "oidc-amr-mapper"
    error_message = "The ID token carries the accounts and the sign-in methods, and no groups."
  }
}

run "no_account_page_client_without_a_console" {
  command = plan

  variables {
    account_page_hostname = ""
  }

  assert {
    condition     = length(keycloak_openid_client.me_account) == 0 && length(keycloak_generic_role_mapper.me_account) == 0 && length(keycloak_openid_client.console_signin) == 0
    error_message = "No console address, no account page client."
  }
}

run "issuer_is_a_host_name" {
  command = plan

  variables {
    issuer_host = "https://accounts.arcforge.au/"
  }

  expect_failures = [var.issuer_host]
}

run "console_accounts_key_is_narrow" {
  command = plan

  assert {
    condition     = keycloak_openid_client.console_accounts.service_accounts_enabled && !keycloak_openid_client.console_accounts.standard_flow_enabled && !keycloak_openid_client.console_accounts.direct_access_grants_enabled && !keycloak_openid_client.console_accounts.implicit_flow_enabled
    error_message = "The console's machine key is a service account only: no sign-in, no password grant."
  }

  assert {
    condition     = keycloak_openid_client_service_account_role.console_accounts.role == "manage-organizations"
    error_message = "Its one realm role is manage-organizations, never manage-users."
  }

  assert {
    condition     = keycloak_realm.arcforge.admin_permissions_enabled && keycloak_users_admin_permissions.console_accounts.scopes == toset(["view", "manage-group-membership", "map-roles"])
    error_message = "Fine-grained permissions give it only view, manage-group-membership and map-roles on people: no manage, reset-password or impersonate."
  }

  assert {
    condition     = keycloak_role_admin_permissions.console_accounts_rules.scopes == toset(["map-role"]) && keycloak_role_admin_permissions.console_accounts_rules.role_ids == toset([keycloak_role.second_step.id, keycloak_role.security_key.id])
    error_message = "map-roles reaches only the two sign-in rule roles: never all roles (an empty list means all)."
  }
}

run "access_gets_every_account_and_the_user_id" {
  command = plan

  assert {
    condition     = contains(cloudflare_zero_trust_access_identity_provider.arcforge.config.scopes, "organization:*") && contains(cloudflare_zero_trust_access_identity_provider.arcforge.config.claims, "organization")
    error_message = "Access asks for organization:*, so a person in two accounts gets both in one flat claim."
  }

  assert {
    condition     = contains(cloudflare_zero_trust_access_identity_provider.arcforge.config.claims, "uid") && keycloak_openid_user_property_protocol_mapper.access_uid.user_property == "id" && keycloak_openid_user_property_protocol_mapper.access_uid.claim_name == "uid"
    error_message = "Access passes the Keycloak user ID as uid."
  }
}

run "no_provider_button_until_its_client_is_set" {
  command = plan

  assert {
    condition     = length(keycloak_oidc_google_identity_provider.google) == 0 && length(keycloak_oidc_microsoft_identity_provider.microsoft) == 0 && length(keycloak_oidc_github_identity_provider.github) == 0
    error_message = "With no client ID, the realm has no provider and the page shows no button."
  }
}

run "providers_are_extras_that_keep_the_rules" {
  command = plan

  variables {
    self_registration_enabled = false
    google_client_id          = "123456789012-abcdefghijklmnop.apps.googleusercontent.com"
    google_client_secret      = "GOCSPX-fake-google-secret-0000"
    microsoft_client_id       = "00000000-0000-0000-0000-00000000000a"
    microsoft_client_secret   = "fake~microsoft.secret-000000000000"
    github_client_id          = "Ov23liAAAAAAAAAAAAAA"
    github_client_secret      = "0000000000000000000000000000000000000000"
  }

  assert {
    condition     = keycloak_oidc_google_identity_provider.google[0].gui_order == "1" && keycloak_oidc_microsoft_identity_provider.microsoft[0].gui_order == "2" && keycloak_oidc_github_identity_provider.github[0].gui_order == "3"
    error_message = "Three buttons, in the order Google, Microsoft, GitHub."
  }

  assert {
    condition     = keycloak_oidc_google_identity_provider.google[0].trust_email && !keycloak_oidc_microsoft_identity_provider.microsoft[0].trust_email && !keycloak_oidc_github_identity_provider.github[0].trust_email
    error_message = "Only Google's address is taken as checked; Keycloak checks Microsoft and GitHub addresses itself."
  }

  assert {
    condition     = alltrue([for f in [keycloak_oidc_google_identity_provider.google[0].first_broker_login_flow_alias, keycloak_oidc_microsoft_identity_provider.microsoft[0].first_broker_login_flow_alias, keycloak_oidc_github_identity_provider.github[0].first_broker_login_flow_alias] : f == "arcforge first provider sign-in"])
    error_message = "While self sign-up is off, a provider only joins an account that exists."
  }

  assert {
    condition     = keycloak_authentication_execution.first_provider_existing.authenticator == "idp-detect-existing-broker-user" && keycloak_authentication_execution.first_provider_existing.requirement == "REQUIRED" && keycloak_authentication_subflow.first_provider_prove.requirement == "REQUIRED"
    error_message = "First sign-in: the account must exist, and the person proves it is theirs."
  }

  assert {
    condition     = keycloak_authentication_execution.first_provider_prove["email"].authenticator == "idp-email-verification" && keycloak_authentication_execution.first_provider_prove["password"].authenticator == "idp-username-password-form"
    error_message = "The proof is the email link or the account's password."
  }

  assert {
    condition     = alltrue([for f in [keycloak_oidc_google_identity_provider.google[0].post_broker_login_flow_alias, keycloak_oidc_microsoft_identity_provider.microsoft[0].post_broker_login_flow_alias, keycloak_oidc_github_identity_provider.github[0].post_broker_login_flow_alias] : f == "arcforge after provider"])
    error_message = "Every provider sign-in runs the second step and the sign-in rules after it."
  }

  assert {
    condition     = keycloak_authentication_execution.after_provider_key.authenticator == "webauthn-authenticator" && keycloak_authentication_execution_config.after_provider_key_condition.config["condUserRole"] == "signin-security-key" && keycloak_authentication_execution_config.after_provider_rule_condition["role"].config["condUserRole"] == "signin-second-step"
    error_message = "The security key rule and the second step rule apply after a provider too."
  }

  assert {
    condition     = keycloak_authentication_execution.after_provider_allow.authenticator == "allow-access-authenticator" && keycloak_authentication_execution.after_provider_allow.requirement == "REQUIRED"
    error_message = "A person with no second step and no rule still gets through: Keycloak fails a flow in which no step ran."
  }

  assert {
    condition     = keycloak_authentication_execution_config.after_provider_amr["key"].config["default.reference.value"] == "hwk"
    error_message = "A security key after a provider is named hwk in amr, as after the password."
  }
}

run "providers_make_accounts_only_with_self_sign_up" {
  command = plan

  variables {
    self_registration_enabled = true
    google_client_id          = "123456789012-abcdefghijklmnop.apps.googleusercontent.com"
    google_client_secret      = "GOCSPX-fake-google-secret-0000"
  }

  assert {
    condition     = keycloak_oidc_google_identity_provider.google[0].first_broker_login_flow_alias == "first broker login"
    error_message = "With self sign-up on, a provider may make an account, as the sign-up form does."
  }
}

run "a_provider_needs_its_secret" {
  command = plan

  variables {
    github_client_id = "Ov23liAAAAAAAAAAAAAA"
  }

  expect_failures = [check.identity_provider_secrets]
}

# Keycloak refuses a comma in a flow alias (HTTP 400, Deploy #1301), and a
# plan cannot see it: only the apply fails, part way.
run "sign_in_rule_flow_names_have_no_comma" {
  command = plan

  assert {
    condition = alltrue([for a in [
      keycloak_authentication_subflow.browser_rule.alias,
      keycloak_authentication_subflow.browser_rule_set_up.alias,
      keycloak_authentication_subflow.browser_rule_none_yet.alias,
      keycloak_authentication_subflow.browser_key.alias,
      keycloak_authentication_subflow.first_provider_prove.alias,
      keycloak_authentication_subflow.after_provider_rule_set_up.alias,
      keycloak_authentication_subflow.after_provider_rule_none_yet.alias,
    ] : !strcontains(a, ",")])
    error_message = "A flow alias has a comma; Keycloak refuses it."
  }
}

# A synthetic SMTP key, in the form scripts/aws/ses-mail smtp-key places.
run "mail_stays_on_cloudflare_until_the_ses_key_is_placed" {
  command = plan

  assert {
    condition     = keycloak_realm.arcforge.smtp_server[0].host == "smtp.mx.cloudflare.net" && keycloak_realm.arcforge.smtp_server[0].port == "465"
    error_message = "With no SES SMTP key, mail stays on Cloudflare."
  }
}

run "cloudflare_relay_keeps_cloudflare_with_a_key" {
  command = plan

  variables {
    mail_relay        = "cloudflare"
    ses_smtp_username = "AKIASYNTHETIC0000000"
    ses_smtp_password = "BAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
  }

  assert {
    condition     = keycloak_realm.arcforge.smtp_server[0].host == "smtp.mx.cloudflare.net"
    error_message = "mail_relay = cloudflare moves mail back."
  }
}

run "ses_relay_sends_on_port_2587" {
  command = plan

  variables {
    ses_smtp_username = "AKIASYNTHETIC0000000"
    ses_smtp_password = "BAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
  }

  assert {
    condition     = keycloak_realm.arcforge.smtp_server[0].host == "email-smtp.ap-southeast-2.amazonaws.com" && keycloak_realm.arcforge.smtp_server[0].port == "2587" && keycloak_realm.arcforge.smtp_server[0].starttls && !keycloak_realm.arcforge.smtp_server[0].ssl
    error_message = "SES mail goes to Sydney on port 2587 with STARTTLS."
  }

  assert {
    condition     = keycloak_realm.arcforge.smtp_server[0].from == "noreply@accounts.arcforge.au"
    error_message = "The sender stays the same."
  }
}

run "half_an_smtp_key_is_refused" {
  command = plan

  variables {
    ses_smtp_username = "AKIASYNTHETIC0000000"
  }

  expect_failures = [terraform_data.mail_relay_guard]
}
run "sure_finance_uses_a_dedicated_confidential_client" {
  command = plan

  variables {
    sure_owner_email = "sure-owner@example.invalid"
  }

  override_data {
    target = data.keycloak_user.sure_owner[0]
    values = {
      id             = "12345678-1234-1234-1234-123456789012"
      email          = "sure-owner@example.invalid"
      enabled        = true
      email_verified = true
    }
  }

  assert {
    condition = (
      keycloak_openid_client.sure_finance.client_id == "sure-finance" &&
      keycloak_openid_client.sure_finance.access_type == "CONFIDENTIAL" &&
      keycloak_openid_client.sure_finance.pkce_code_challenge_method == "S256" &&
      keycloak_openid_client.sure_finance.standard_flow_enabled &&
      !keycloak_openid_client.sure_finance.implicit_flow_enabled &&
      !keycloak_openid_client.sure_finance.direct_access_grants_enabled &&
      !keycloak_openid_client.sure_finance.service_accounts_enabled &&
      !keycloak_openid_client.sure_finance.full_scope_allowed &&
      one(keycloak_openid_client.sure_finance.valid_redirect_uris) == "https://money.arcforge.au/auth/openid_connect/callback"
    )
    error_message = "Sure must use its own authorization-code client and exact callback."
  }

  assert {
    condition = (
      toset(keycloak_openid_client_default_scopes.sure_finance.default_scopes) == toset(["basic", "profile", "email"]) &&
      length(keycloak_openid_client_optional_scopes.sure_finance.optional_scopes) == 0
    )
    error_message = "Sure only needs identity scopes."
  }
}
