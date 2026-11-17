mock_provider "cloudflare" {}
mock_provider "keycloak" {
  mock_resource "keycloak_realm" { defaults = { id = "arcforge" } }
}
variables {
  application_user_profile_json = file("tests/fixtures/keycloak-26.8.1-user-profile.json")
  state_passphrase              = "synthetic-state-passphrase-0000000000000000"
  mail_token                    = "synthetic-mail-token"
  console_hostname              = "platform.arcforge.au"
  application_staff = {
    "owner@arcforge.au"   = { first_name = "Synthetic", last_name = "Owner", enabled = true }
    "staff@arcforge.au"   = { first_name = "Synthetic", last_name = "Staff", enabled = true }
    "revoked@arcforge.au" = { first_name = "Synthetic", last_name = "Revoked", enabled = false }
  }
}

run "no_owner_no_account" {
  command = plan
  assert {
    condition = (length(keycloak_organization.arcforge) == 0 && length(keycloak_organization_memberships.arcforge) == 0 &&
    length(keycloak_organization.golden_test) == 0 && length(keycloak_organization_memberships.golden_test) == 0)
    error_message = "Without an owner neither the Arc Forge account nor the Golden Test account is made."
  }
}

run "staff_are_the_members" {
  command = plan
  variables { internal_account_owner = "owner@arcforge.au" }
  assert {
    condition = (keycloak_organization.arcforge[0].alias == "c235hc" &&
      can(regex("^c[0-9a-hjkmnp-tv-z]{5}$", keycloak_organization.arcforge[0].alias)) &&
      keycloak_organization.arcforge[0].attributes.internal == "true" &&
    keycloak_organization.arcforge[0].redirect_url == "https://platform.arcforge.au")
    error_message = "The Arc Forge account is an ordinary account ID, marked internal, landing on the console."
  }
  assert {
    condition     = toset(keycloak_organization_memberships.arcforge[0].members) == toset(["owner@arcforge.au", "staff@arcforge.au"])
    error_message = "Enabled staff, and only enabled staff, are members."
  }
}

run "golden_test_is_c0test_with_the_owner" {
  command = plan
  variables { internal_account_owner = "owner@arcforge.au" }
  assert {
    condition = (keycloak_organization.golden_test[0].alias == "c0test" &&
      keycloak_organization.golden_test[0].attributes.internal == "true" &&
    keycloak_organization.golden_test[0].redirect_url == "https://platform.arcforge.au")
    error_message = "The Golden Test account is c0test, the test box's own ID, landing on the console."
  }
  assert {
    condition     = keycloak_organization_memberships.golden_test[0].members == toset(["owner@arcforge.au"])
    error_message = "The owner is the only member this stack sets on the Golden Test account."
  }
}

run "owner_must_be_staff" {
  command = plan
  variables { internal_account_owner = "person@example.com" }
  expect_failures = [var.internal_account_owner]
}

run "owner_must_be_enabled" {
  command = plan
  variables { internal_account_owner = "revoked@arcforge.au" }
  expect_failures = [keycloak_organization.arcforge, keycloak_organization.golden_test]
}
