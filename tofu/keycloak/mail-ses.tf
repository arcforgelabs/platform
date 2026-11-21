# Sign-in mail through Amazon SES in Sydney (Samuel chose SES, 16 Nov 2026).
#
# Why: Keycloak can send mail only by SMTP. Cloudflare Email Service accepts
# SMTP on port 465 only, and Linode closes 25, 465 and 587 on new accounts,
# so the first set-up email timed out. SES also listens on 2587 (STARTTLS),
# which host mail blocks do not cover. So a Keycloak on any host can send
# with no port request.
#
# Who builds what: scripts/aws/ses-mail builds the SES side once, in
# Samuel's own aws login session (identity, configuration set, alerts and
# the send-only IAM user), as scripts/aws/bedrock-au-account does for
# Bedrock. So this stack has no AWS provider, no AWS key and no AWS call.
# tofu/keycloak-host (mail-dns.tf) holds the DNS records SES asks for, next
# to the sign-in host's own record and with the stack's DNS Write key. Here
# is only the Keycloak switch.
#
# mail_relay is ses, but Keycloak moves to SES only once the SMTP key is in
# plan/ and apply/keycloak.env. ses-mail smtp-key places it only after
# `ses-mail check` says SES read the DKIM and bounce records back, because
# the DMARC record on the sign-in host is p=reject. Until then mail stays on
# Cloudflare. mail_relay = "cloudflare" moves it back.

locals {
  ses_region = "ap-southeast-2"
  ses_key    = var.ses_smtp_username != "" && var.ses_smtp_password != ""
  smtp = var.mail_relay == "ses" && local.ses_key ? {
    host     = "email-smtp.${local.ses_region}.amazonaws.com"
    port     = "2587"
    ssl      = false
    starttls = true
    username = var.ses_smtp_username
    password = var.ses_smtp_password
    } : {
    host     = "smtp.mx.cloudflare.net"
    port     = "465"
    ssl      = true
    starttls = false
    username = "api_token"
    password = var.mail_token
  }
}

# Plan-time guard: the SMTP user name and password come together.
resource "terraform_data" "mail_relay_guard" {
  input = var.mail_relay

  lifecycle {
    precondition {
      condition     = (var.ses_smtp_username == "") == (var.ses_smtp_password == "")
      error_message = "Place both SES SMTP values (scripts/aws/ses-mail smtp-key), or neither."
    }
  }
}
