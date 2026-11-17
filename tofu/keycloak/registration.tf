# Self sign-up (account model Part 1, design review 11 Nov 2026). On
# (Samuel, 16 Nov 2026). Its Deploy record applies tofu/edge-rules (the
# managed challenge on the sign-up pages) before the realm apply.
#
# On: the sign-in page shows "Don't have an account? Sign up". Keycloak's
# stock registration asks for the email only (first and last name are
# optional, profile.tf), then a password, then the email check (verify_email is on), and only then returns the person to the app.
# Email is the username, so the form has no username box. This makes a
# sign-in only. No account (Organization) is made here: an account is made
# on purchase of its first box, never on its own (Samuel, 11 Nov 2026).
variable "self_registration_enabled" {
  type        = bool
  default     = true
  description = "Let a person register on the sign-in page. Change only by Deploy record; tofu/edge-rules is applied first."
}
