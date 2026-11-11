# Self sign-up (account model Part 1, design review 11 Nov 2026). Off until
# its own Deploy record turns it on, after tofu/edge-rules puts the managed
# challenge on the sign-up pages.
#
# On: the sign-in page shows "Create an account". Keycloak's stock
# registration asks for email and name, then a password, then the email
# check (verify_email is on), and only then returns the person to the app.
# Email is the username, so the form has no username box. No account
# (Organization) is made here: the console makes it on the first visit.
variable "self_registration_enabled" {
  type        = bool
  default     = false
  description = "Let a person register on the sign-in page. Turn on only by Deploy record, after tofu/edge-rules is applied."
}
