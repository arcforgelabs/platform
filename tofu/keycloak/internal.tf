# The Arc Forge account: Arc Forge's own account in the Platform console
# (staff sign-in, thread "Use Platform console for our own boxes"). It is an
# ordinary account, the same Keycloak Organization a customer gets (accounts.tf),
# so staff use the console exactly as a customer does. Two things differ, and
# both are code:
#
# - It is made here, not by a purchase, so it has no price and no checkout.
# - Its members are the enabled application staff roster (staff.tf). Staff
#   join and leave by the roster, never by a console invite: this stack owns
#   the member list and puts it back at each apply.
#
# The console Worker reads the account like any other. Its Owner is the
# roster person in internal_account_owner: the Worker's own first-call heal
# (ui/worker/keycloak.ts) makes the created_by member the Owner of an account
# with no Owner. Unset owner: no account.

locals {
  # The account ID is a client ID like any other (customers/README.md, Names),
  # made with scripts/customers/client-id new. Never change it.
  internal_account_id = "c235hc"

  internal_staff = sort([for email, person in var.application_staff : email if person.enabled])
}

variable "internal_account_owner" {
  type        = string
  default     = ""
  description = "The application staff email (a key of application_staff) who owns the Arc Forge account. Empty: the account is not made. A protected operator input, like the roster."

  validation {
    condition     = var.internal_account_owner == "" || contains(keys(var.application_staff), var.internal_account_owner)
    error_message = "The Arc Forge account owner must be a person in application_staff."
  }
}

resource "keycloak_organization" "arcforge" {
  count = var.internal_account_owner == "" ? 0 : 1

  realm        = keycloak_realm.arcforge.realm
  name         = "Arc Forge (${local.internal_account_id})"
  alias        = local.internal_account_id
  enabled      = true
  redirect_url = local.console_url == "" ? null : local.console_url

  # created_by is the Worker's owner rule. internal is a label for people
  # only: console-accounts can write Organization attributes, so no code may
  # trust it. The authority is the fixed ID (STAFF_ACCOUNT_ID).
  attributes = {
    created_by = keycloak_user.application_staff[var.internal_account_owner].id
    internal   = "true"
  }

  lifecycle {
    # The sign-in rule is the account Owner's choice in the console, as for
    # any customer account (keycloak.ts in ui/worker): an apply keeps it.
    ignore_changes = [attributes["signin_rule"]]

    precondition {
      condition     = var.application_staff[var.internal_account_owner].enabled
      error_message = "The Arc Forge account owner must be an enabled staff member."
    }
  }
}

# Authoritative: a person added by hand or by a console invite is removed at
# the next apply, and a revoked staff member (enabled = false) leaves.
resource "keycloak_organization_memberships" "arcforge" {
  count = var.internal_account_owner == "" ? 0 : 1

  realm_id        = keycloak_realm.arcforge.id
  organization_id = keycloak_organization.arcforge[0].id
  members         = [for email in local.internal_staff : keycloak_user.application_staff[email].username]
}

output "internal_account_id" {
  description = "The Arc Forge account ID, once internal_account_owner is set. The console's STAFF_ACCOUNT_ID. Not secret."
  value       = var.internal_account_owner == "" ? null : local.internal_account_id
}

# The Golden Test account: Organization c0test for Arc Forge's test box c0test
# (customers/c0test.yaml, login: arcforge; Deploy #1439). A purchase makes a
# new account ID, and the box is fixed to c0test, so this stack makes it, as
# it makes the Arc Forge account. Same owner, same created_by rule: the
# Worker makes that person Owner at their first console call. The owner is
# the first and only member this stack sets. After that the account is
# ordinary: the Owner invites people and picks each box's users in the
# console (/boxes/c0test/operate and /administer), and an apply keeps them.
locals {
  # The box's client ID (customers/c0test.yaml). Never change it.
  test_account_id = "c0test"
}

resource "keycloak_organization" "golden_test" {
  count = var.internal_account_owner == "" ? 0 : 1

  realm        = keycloak_realm.arcforge.realm
  name         = "Golden Test (${local.test_account_id})"
  alias        = local.test_account_id
  enabled      = true
  redirect_url = local.console_url == "" ? null : local.console_url

  attributes = {
    created_by = keycloak_user.application_staff[var.internal_account_owner].id
    internal   = "true"
  }

  lifecycle {
    ignore_changes = [attributes["signin_rule"]]

    precondition {
      condition     = var.application_staff[var.internal_account_owner].enabled
      error_message = "The Golden Test account owner must be an enabled staff member."
    }
  }
}

# Not authoritative after it is made: console invites stay.
resource "keycloak_organization_memberships" "golden_test" {
  count = var.internal_account_owner == "" ? 0 : 1

  realm_id        = keycloak_realm.arcforge.id
  organization_id = keycloak_organization.golden_test[0].id
  members         = [keycloak_user.application_staff[var.internal_account_owner].username]

  lifecycle {
    ignore_changes = [members]
  }
}
