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
# Here are only the name records SES asks for and the Keycloak switch.
#
# The DMARC record on the sign-in host is p=reject, so mail_relay moves to
# ses only after `ses-mail check` says SES read the records back.

locals {
  ses_region  = "ap-southeast-2"
  ses_records = length(var.ses_dkim_tokens) == 3
  smtp = var.mail_relay == "ses" ? {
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
  mail_from_domain = "bounce.${var.issuer_host}"
}

# Plan-time guard: the switch needs the records and the SMTP key.
resource "terraform_data" "mail_relay_guard" {
  input = var.mail_relay

  lifecycle {
    precondition {
      condition     = var.mail_relay == "cloudflare" || (local.ses_records && var.ses_smtp_username != "" && var.ses_smtp_password != "")
      error_message = "mail_relay = ses needs ses_dkim_tokens (applied and read back first) and the SMTP key from scripts/aws/ses-mail smtp-key."
    }
  }
}

# Easy DKIM: three CNAMEs on child names of the sign-in host, so its tunnel
# record stays. Amazon turns the keys over by itself.
resource "cloudflare_dns_record" "ses_dkim" {
  count   = local.ses_records ? 3 : 0
  zone_id = data.cloudflare_zone.site.zone_id
  name    = "${var.ses_dkim_tokens[count.index]}._domainkey.${var.issuer_host}"
  type    = "CNAME"
  content = "${var.ses_dkim_tokens[count.index]}.dkim.amazonses.com"
  ttl     = 300
  proxied = false
  comment = "Amazon SES seal key for sign-in mail (tofu/keycloak mail-ses.tf)"
}

# Bounces return to bounce.<sign-in host>, so the sender record (SPF) is
# checked on our own subdomain and lines up with the From address (DMARC).
resource "cloudflare_dns_record" "ses_bounce_mx" {
  count    = local.ses_records ? 1 : 0
  zone_id  = data.cloudflare_zone.site.zone_id
  name     = local.mail_from_domain
  type     = "MX"
  content  = "feedback-smtp.${local.ses_region}.amazonses.com"
  priority = 10
  ttl      = 300
  proxied  = false
  comment  = "Amazon SES bounce return for sign-in mail (tofu/keycloak mail-ses.tf)"
}

resource "cloudflare_dns_record" "ses_bounce_spf" {
  count   = local.ses_records ? 1 : 0
  zone_id = data.cloudflare_zone.site.zone_id
  name    = local.mail_from_domain
  type    = "TXT"
  content = "\"v=spf1 include:amazonses.com -all\""
  ttl     = 300
  proxied = false
  comment = "Amazon SES sender record for sign-in mail (tofu/keycloak mail-ses.tf)"
}
